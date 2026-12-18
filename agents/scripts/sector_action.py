#!/usr/bin/env python3
"""板块层技术分析：用逐日 RS（rs/）+ 日线 K 线回答板块级背景问题。

只算事实，不做判断。与 price_action.py 同构：
- 核心公式复用 L2 indicators（return_over_n / distance_from_high），不重写；
- 取数走 l2_in 总口；RS/宽度快照读 l1_out 路径（只有它拼 l1-base/data/）；
- 板块的聚合/离散度/延续性/横盘统计在本脚本内算，不新建 L2 模块；
- 不碰 decide.py / 额度 / 账本 / 页面。

四类产出（--out 落盘）：
  A 状态与位置    组 RS 均值/sd/stage 分布/距 250 日高/20-60 日涨跌/涨跌家数
  B 组内相对位置  组内按 RS 排序的领头与掉队
  C 动态与演化    RS 5/20 日变化、组排名变化、组内 RS 同向家数
  D 统计倾向      日间涨跌延续性、横盘后走向（按距 250 日高分层）

口径（写进产物表头）：
  - 等权平均 = 手选组的平均，不是板块指数（beta/市值都没剥离）；
  - RS 快照比 K 线晚一个交易日（取各自最新日期，不强行对齐）；
  - 某些天 RS universe 口径不同（如 2026-10-29 = 8568），跨日比较 RS 要留意。

用法：
  python3 agents/scripts/sector_action.py
  python3 agents/scripts/sector_action.py --out output/sector/analysis.txt
"""
import argparse
import contextlib
import io
import json
import math
import os
import statistics
import sys
from datetime import date as _date, timedelta as _timedelta

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, "..", ".."))
_L2 = os.path.join(_ROOT, "l2-compute")
_L1 = os.path.join(_ROOT, "l1-base")
for _p in (_L2, _L1):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import indicators  # noqa: E402  复用 L2 公式
import l1_out       # noqa: E402  L1 总输出口（路径）
import l2_in        # noqa: E402  L2 总输入口
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import price_action as pa  # noqa: E402  复用摆动/背驰/量比（同一套口径）

WATCHLIST = os.path.join(_ROOT, "l3-analysis", "trading_system",
                         "config", "watchlist.json")
LOOKBACK = 20          # 动态变化的窗口（交易日）
CONTINUITY_DAYS = 60   # 延续性统计的回看窗口


# --------------------------------------------------------------------------- 取数
def watchlist():
    with open(WATCHLIST, encoding="utf-8") as f:
        return json.load(f)


def concepts(cfg):
    return [k for k, v in cfg.items()
            if not k.startswith("_") and isinstance(v, dict)]


def members_of(cfg, group):
    node = cfg.get(group)
    if not node:
        return []
    out = []
    for ms in (node.get("subs") or {}).values():
        if isinstance(ms, list):
            out.extend(ms)
    return sorted(set(out))


def load_rs_all():
    """全部 RS 快照 → {date: doc}，按日期升序。

    读 rs/（{date, universe, bySymbol}）：adapter.py 写每日最新，
    download_rs_history.py 补历史，两者同格式同路径。
    """
    d = l1_out.rs_dir()
    out = {}
    if not os.path.isdir(d):
        return out
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".json") or fn.startswith("_"):
            continue
        try:
            with open(os.path.join(d, fn), encoding="utf-8") as f:
                doc = json.load(f)
        except (OSError, json.JSONDecodeError):
            continue
        date = doc.get("date") or fn[:-5]
        out[date] = doc
    return out


# --------------------------------------------------------------------------- 计算
def rs_coverage(cfg, rs_all):
    """清单成员在 RS 快照里的覆盖自检。

    返回 {"members": N, "days": M, "full": 完整覆盖只数,
          "missing_all": [整天都缺的代码...],
          "partial": [(代码, 有值天数, [缺失日期...])...]}
    """
    member_list = sorted({s for g in concepts(cfg) for s in members_of(cfg, g)})
    dates = sorted(rs_all.keys())
    days = len(dates)
    full = 0
    missing_all = []
    partial = []
    for s in member_list:
        missing = [d for d in dates
                   if s not in (rs_all[d].get("bySymbol") or {})]
        if not missing:
            full += 1
        elif len(missing) == days:
            missing_all.append(s)
        else:
            partial.append((s, days - len(missing), missing))
    return {"members": len(member_list), "days": days, "full": full,
            "missing_all": missing_all, "partial": partial}


def _mean(vals):
    return statistics.mean(vals) if vals else None


def _sd(vals):
    return statistics.pstdev(vals) if len(vals) > 1 else 0.0


def group_rs_series(cfg, group, rs_all):
    """该组每个快照日的 RS 均值/中位数/离散度/覆盖数。"""
    members = set(members_of(cfg, group))
    out = {}
    for date, doc in rs_all.items():
        by = doc.get("bySymbol") or {}
        vals = [by[s]["rs"] for s in members
                if s in by and isinstance(by[s].get("rs"), (int, float))]
        if not vals:
            continue
        out[date] = {
            "mean": _mean(vals),
            "median": statistics.median(vals),
            "sd": _sd(vals),
            "n": len(vals),
        }
    return out


def rs_change(series, dates, n):
    """最近一个 vs n 个交易日前的 RS 均值变化。"""
    if len(dates) <= n:
        return None
    a, b = dates[-1], dates[-1 - n]
    if a not in series or b not in series:
        return None
    return series[a]["mean"] - series[b]["mean"]


def intra_consistency(cfg, group, date, rs_all, bars_by_symbol):
    """某日组内一致性：涨跌家数、stage 分布、RS 离散度。"""
    members = members_of(cfg, group)
    up = dn = flat = 0
    for s in members:
        bars = bars_by_symbol.get(s)
        if not bars:
            continue
        ch = bars[-1].get("change_rate")
        if ch is None:
            continue
        if ch > 0:
            up += 1
        elif ch < 0:
            dn += 1
        else:
            flat += 1
    stage = {}
    doc = rs_all.get(date) or {}
    by = doc.get("bySymbol") or {}
    valid = 0
    for s in members:
        row = by.get(s)
        if not row:
            continue
        valid += 1
        st = row.get("stage")
        stage[st] = stage.get(st, 0) + 1
    return {"up": up, "dn": dn, "flat": flat, "stage": stage,
            "valid": valid, "total": len(members)}


def sector_equal_weight_bars(members, valid_bars, min_bars=90):
    """组等权归一指数 K 线（板级价格结构，不是板块指数/ETF）。

    口径（定死）：取所有成员共同交易日；每只按首个共同交易日收盘价归一到 1；
    每个交易日 high/low/close = 各成员归一后该值的等权均值。
    返回 (bars, gap)。d 的 high/low 只是归一化后的等权均值，不是真实可成交价。
    """
    maps = {}
    for s in members:
        b = valid_bars.get(s)
        if not b:
            continue
        maps[s] = {x["date"]: x for x in b}
    if not maps:
        return None, "无成员数据"
    common = set.intersection(*[set(m.keys()) for m in maps.values()])
    dates = sorted(common)
    if len(dates) < min_bars:
        return None, "共同交易日仅%d根(<%d)" % (len(dates), min_bars)
    base = {s: maps[s][dates[0]]["close"] for s in maps}
    out = []
    for d in dates:
        hs, ls, cs = [], [], []
        for s, m in maps.items():
            row = m[d]
            b0 = base[s]
            if not b0:
                continue
            hs.append(row["high"] / b0)
            ls.append(row["low"] / b0)
            cs.append(row["close"] / b0)
        if not cs:
            continue
        out.append({"date": d, "high": sum(hs) / len(hs),
                    "low": sum(ls) / len(ls), "close": sum(cs) / len(cs)})
    return out, None


def group_daily_returns(members, ret_map, dates):
    """组等权日涨跌序列：每天 = 有数据成员的 change_rate 均值；无数据留 None。"""
    out = []
    for d in dates:
        vals = [ret_map[s][d] for s in members
                if s in ret_map and isinstance(ret_map[s].get(d), (int, float))]
        out.append(statistics.mean(vals) if vals else None)
    return out


def fetch_earnings(symbols, begin, end, timeout=60):
    """调现成的 calendar.py earnings。返回 {earnings, errors}。

    失败进 errors，不把失败说成"无事件"；没查返回 None（调用方区分）。
    """
    import subprocess
    if not symbols:
        return {"earnings": None, "errors": [{"error": "symbols 为空"}]}
    cmd = [sys.executable, os.path.join(_HERE, "calendar.py"), "earnings",
           "--begin", begin, "--end", end, "--symbols", ",".join(symbols)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except Exception as exc:  # noqa: BLE001
        return {"earnings": None, "errors": [{"error": "calendar.py: %s" % exc}]}
    for line in reversed(proc.stdout.strip().splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                return json.loads(line)
            except json.JSONDecodeError:
                continue
    return {"earnings": None,
            "errors": [{"error": "calendar.py 无 JSON 输出",
                        "stderr": (proc.stderr or "")[:200]}]}


def load_market_health():
    """历史大盘健康 exposure → {date: exposure_score}（l1_out 路径）。

    读最新快照里的 `history` 数组（对方权威历史，实测 125 天），不是每份
    文件的顶层 exposure_score（那只是当天一个值，扫目录也拼不出历史）。
    """
    d = l1_out.market_health_dir()
    if not os.path.isdir(d):
        return {}
    names = [n for n in sorted(os.listdir(d))
             if n.endswith(".json") and not n.startswith("_")]
    if not names:
        return {}
    try:
        with open(os.path.join(d, names[-1]), encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}
    out = {}
    for row in doc.get("history") or []:
        date, e = row.get("date"), row.get("exposure_score")
        if date is not None and e is not None:
            out[date] = e
    if not out and doc.get("exposure_score") is not None:
        # 老快照没有 history 时退回顶层单点，不凭空造历史
        out[doc.get("date") or names[-1][:-5]] = doc["exposure_score"]
    return out


def _norm_date(d):
    s = str(d)
    return "%s-%s-%s" % (s[:4], s[4:6], s[6:]) if len(s) == 8 else s


def _exp_bucket(e):
    if e is None:
        return None
    if e < 20:
        return "<20"
    if e < 40:
        return "20-40"
    if e < 60:
        return "40-60"
    if e < 80:
        return "60-80"
    return ">=80"


def regime_winrates(valid_bars):
    """按 exposure 档位统计均值回归 vs 趋势延续的胜率（重叠交易日）。

    池化跨票样本（同日多只同向、相邻日重叠），观测非独立：只给事件数、其余日基准与差，
    不报显著性 p。
    返回 (buckets, overlap_days)。buckets[档位] = {
      days, up_up, up_dn, dn_dn, dn_up, pairs, up_all, dn_all, corrs }
    """
    mh = load_market_health()
    if not mh:
        return {}, 0
    ret_map = {s: {_norm_date(x["date"]): x.get("change_rate") for x in b}
               for s, b in valid_bars.items()}
    alldates = sorted({d for rm in ret_map.values() for d in rm})
    days = [d for d in alldates if d in mh]
    buckets = {}
    for i in range(len(days) - 1):
        d, nd = days[i], days[i + 1]
        bkt = _exp_bucket(mh.get(d))
        st = buckets.setdefault(bkt, {"days": 0, "up_up": 0, "up_dn": 0,
                                      "dn_dn": 0, "dn_up": 0, "corrs": [],
                                      "pairs": 0, "up_all": 0, "dn_all": 0})
        st["days"] += 1
        xs, ys = [], []
        for s, rm in ret_map.items():
            a, b = rm.get(d), rm.get(nd)
            if a is None or b is None:
                continue
            xs.append(a)
            ys.append(b)
            st["pairs"] += 1
            if b > 0:
                st["up_all"] += 1
            elif b < 0:
                st["dn_all"] += 1
            if a > 1.0:
                if b > 0:
                    st["up_up"] += 1
                else:
                    st["up_dn"] += 1
            elif a < -1.0:
                if b < 0:
                    st["dn_dn"] += 1
                else:
                    st["dn_up"] += 1
        c = _corr(xs, ys)
        if c is not None:
            st["corrs"].append(c)
    return buckets, len(days)


def group_continuity(cfg, groups, valid_bars):
    """按概念组统计组等权日收益的延续性（条件概率 + 基准率 + 95%CI + 循环移位置换检验）。

    样本 = 全部日线共同日期（当日有值成员等权；新上市成员上市后才进入组均值）；
    阈值 = 组自身日收益绝对值中位数（下限 0.5%）。
    另算「组收益 − 大盘组当日收益」的超额版（剔除共同因子；无大盘组时用全组当日等权均值）。
    返回 [dict, ...]，按 lag1 相关降序；只出事实数字，不贴趋势/反转标签。
    """
    ret_map = {s: {_norm_date(x["date"]): x.get("change_rate") for x in b}
               for s, b in valid_bars.items()}
    alldates = sorted({d for rm in ret_map.values() for d in rm})
    series = {}
    for g in groups:
        ms = members_of(cfg, g)
        gr = []
        for d in alldates:
            vals = [ret_map[s].get(d) for s in ms
                    if s in ret_map and ret_map[s].get(d) is not None]
            gr.append(statistics.mean(vals) if vals else None)
        series[g] = gr
    mkt = series.get("大盘")
    if mkt is None:
        mkt = []
        for i in range(len(alldates)):
            vs = [series[g][i] for g in series if series[g][i] is not None]
            mkt.append(statistics.mean(vs) if vs else None)
    out = []
    for g in groups:
        gr = series[g]
        vv = [x for x in gr if x is not None]
        if len(vv) < 20:
            continue
        th = max(statistics.median([abs(x) for x in vv]), 0.5)
        st = _rotation_stats(vv, th)
        if not st:
            continue
        st["group"] = g
        if g != "大盘":
            mv = {d: v for d, v in zip(alldates, mkt) if v is not None}
            ex = [v - mv[d] for d, v in zip(alldates, gr) if v is not None and d in mv]
            if len(ex) >= 20:
                thx = max(statistics.median([abs(x) for x in ex]), 0.5)
                st["excess"] = _rotation_stats(ex, thx)
            else:
                st["excess"] = None
        else:
            st["excess"] = None
        out.append(st)
    out.sort(key=lambda r: -((r["lag1"].get("r") if r["lag1"] else None) or -9))
    return out


def _corr(a, b):
    n = len(a)
    if n < 2:
        return None
    ma, mb = sum(a) / n, sum(b) / n
    va = sum((x - ma) ** 2 for x in a)
    vb = sum((y - mb) ** 2 for y in b)
    if not va or not vb:
        return None
    return sum((a[i] - ma) * (b[i] - mb) for i in range(n)) / (va * vb) ** 0.5


Z95 = 1.959963984540054


def _wilson(k, n, z=Z95):
    """二项比例 Wilson 95%CI（0..1）；n=0 返回 None。"""
    if not n:
        return None
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / den
    return (max(0.0, c - h), min(1.0, c + h))


def _corr_ci(r, n, z=Z95):
    """Pearson r 的 Fisher-z 95%CI（n=样本对数）；n<=3 或 |r|>=1 返回 None。"""
    if r is None or n <= 3 or abs(r) >= 1:
        return None
    zr = 0.5 * math.log((1 + r) / (1 - r))
    se = 1 / math.sqrt(n - 3)
    return (math.tanh(zr - z * se), math.tanh(zr + z * se))


def _bh_q(pvals):
    """Benjamini-Hochberg FDR q 值（与输入同序）；None 位置保留 None。"""
    idx = [i for i, p in enumerate(pvals) if p is not None]
    qs = [None] * len(pvals)
    m = len(idx)
    if not m:
        return qs
    order = sorted(idx, key=lambda i: pvals[i])
    prev = 1.0
    for rank in range(m, 0, -1):
        i = order[rank - 1]
        prev = min(prev, pvals[i] * m / rank)
        qs[i] = prev
    return qs


def _rotation_stats(vals, th, fwd=5):
    """单序列延续性统计 + 循环移位置换检验（保留序列自相关、排除同期、双侧）。

    - 条件概率：组涨(>th)→续涨 / 组跌(<-th)→续跌；基准 = 其余日同向占比；
      差 = 事件率 − 其余日率（置换统计量相同定义，避免把 50% 当基准）。
    - 置换：结果序列相对条件日循环移位 k=1..n-fwd-1；双侧 p = (1+超限次数)/(1+有效移位数)，
      最小可达 p≈1/(n-fwd)。
    - lag1 相关：Pearson r + Fisher-z 95%CI + 同一置换分布 p。
    - 条件均值：事件后次日收益 / 后 fwd 日累计收益（%）的事件均值 − 其余日均值 + 置换 p。
    - 分段：前/后半段（同一阈值）条件概率，不给 p。
    序列 <20 或移位不足 5 个返回 None。
    """
    n = len(vals)
    if n < 20:
        return None
    n_shift = n - fwd
    if n_shift < 5:
        return None
    doubled = list(vals) * 2
    pref = [0.0]
    for x in doubled:
        pref.append(pref[-1] + x)
    idx = list(range(n - 1))
    up_idx = [i for i in idx if vals[i] > th]
    dn_idx = [i for i in idx if vals[i] < -th]
    rest_up = [i for i in idx if not (vals[i] > th)]
    rest_dn = [i for i in idx if not (vals[i] < -th)]
    fidx = list(range(n - fwd))
    fup = [i for i in fidx if vals[i] > th]
    frest = [i for i in fidx if not (vals[i] > th)]

    def _m(xs):
        return sum(xs) / len(xs) if xs else None

    def _one(k):
        nxt = [doubled[i + 1 + k] for i in idx]
        res = {}
        for key, ev, rst, positive in (("up", up_idx, rest_up, True),
                                       ("dn", dn_idx, rest_dn, False)):
            if not ev or not rst:
                res[key] = None
                continue
            if positive:
                ke = sum(1 for i in ev if nxt[i] > 0)
                kr = sum(1 for i in rst if nxt[i] > 0)
            else:
                ke = sum(1 for i in ev if nxt[i] < 0)
                kr = sum(1 for i in rst if nxt[i] < 0)
            rate, base = ke / len(ev), kr / len(rst)
            res[key] = {"k": ke, "n": len(ev), "rate": rate,
                        "base_k": kr, "base_n": len(rst), "base": base,
                        "diff": rate - base}
        res["lag1"] = _corr(vals[:n - 1], nxt)
        m_ev = _m([nxt[i] for i in up_idx])
        m_rest = _m([nxt[i] for i in rest_up])
        res["day_ev"], res["day_base"] = m_ev, m_rest
        res["day"] = (m_ev - m_rest) if (m_ev is not None and m_rest is not None) else None
        fsum = [pref[i + 1 + k + fwd] - pref[i + 1 + k] for i in fidx]
        f_ev = _m([fsum[i] for i in fup])
        f_rest = _m([fsum[i] for i in frest])
        res["fwd_ev"], res["fwd_base"] = f_ev, f_rest
        res["fwd"] = (f_ev - f_rest) if (f_ev is not None and f_rest is not None) else None
        return res

    obs = _one(0)
    perms = [_one(k) for k in range(1, n_shift)]

    def _p(ob, perm):
        vp = [x for x in perm if x is not None]
        if ob is None or not vp:
            return None
        ex = sum(1 for x in vp if abs(x) >= abs(ob) - 1e-12)
        return (1 + ex) / (1 + len(vp))

    out = {"n": n, "th": th, "shifts": len(perms)}
    for key in ("up", "dn"):
        o = obs[key]
        if not o:
            out[key] = None
            continue
        out[key] = {
            "k": o["k"], "n": o["n"], "rate": o["rate"],
            "ci": _wilson(o["k"], o["n"]),
            "base": o["base"], "base_k": o["base_k"], "base_n": o["base_n"],
            "diff_pp": o["diff"] * 100,
            "p_perm": _p(o["diff"], [p[key]["diff"] if p[key] else None for p in perms]),
        }
    r = obs["lag1"]
    out["lag1"] = {"r": r, "ci": _corr_ci(r, n - 1),
                   "p_perm": _p(r, [p["lag1"] for p in perms])}
    out["day"] = {"ev": obs["day_ev"], "base": obs["day_base"], "diff": obs["day"],
                  "p_perm": _p(obs["day"], [p["day"] for p in perms])}
    out["fwd"] = {"ev": obs["fwd_ev"], "base": obs["fwd_base"], "diff": obs["fwd"],
                  "p_perm": _p(obs["fwd"], [p["fwd"] for p in perms])}
    half = n // 2
    halves = []
    for a, b in ((0, half), (half, n)):
        seg = vals[a:b]
        h = {"n": len(seg), "up": None, "dn": None}
        if len(seg) >= 5:
            up_i = [i for i in range(len(seg) - 1) if seg[i] > th]
            dn_i = [i for i in range(len(seg) - 1) if seg[i] < -th]
            if up_i:
                h["up"] = (sum(1 for i in up_i if seg[i + 1] > 0), len(up_i))
            if dn_i:
                h["dn"] = (sum(1 for i in dn_i if seg[i + 1] < 0), len(dn_i))
        halves.append(h)
    out["halves"] = halves
    return out


def continuity(bars_by_symbol, window=CONTINUITY_DAYS):
    """全池日间涨跌延续性：自相关 lag1-5 + 条件概率（附其余日基准）。

    池化样本跨票同向、相邻日重叠，观测非独立——只给基准与差值，不报显著性 p。
    """
    series = []
    for bars in bars_by_symbol.values():
        r = [b.get("change_rate") for b in bars]
        if len(r) >= window + 6 and all(isinstance(x, (int, float)) for x in r[-window - 6:]):
            series.append([float(x) for x in r])
    out = {"n": len(series), "lags": {}, "up_cont": None, "dn_cont": None,
           "base_up": None, "base_dn": None}
    for lag in range(1, 6):
        cs = []
        for r in series:
            x, y = r[-window - lag:-lag], r[-window:]
            c = _corr(x, y)
            if c is not None:
                cs.append(c)
        out["lags"][lag] = {
            "mean": _mean(cs),
            "median": statistics.median(cs) if cs else None,
            "pos_pct": (sum(1 for c in cs if c > 0) / len(cs)) if cs else None,
        }
    # 条件概率：今日涨>1% 明日续涨；今日跌<-1% 明日续跌
    up_up = up_dn = dn_dn = dn_up = 0
    pairs = up_all = dn_all = 0
    for r in series:
        for i in range(len(r) - window - 1, len(r) - 1):
            t, nx = r[i], r[i + 1]
            pairs += 1
            if nx > 0:
                up_all += 1
            elif nx < 0:
                dn_all += 1
            if t > 1.0:
                if nx > 0:
                    up_up += 1
                else:
                    up_dn += 1
            elif t < -1.0:
                if nx < 0:
                    dn_dn += 1
                else:
                    dn_up += 1
    if up_up + up_dn:
        out["up_cont"] = (up_up, up_up + up_dn)
    if dn_dn + dn_up:
        out["dn_cont"] = (dn_dn, dn_dn + dn_up)
    out["base_up"] = (up_all, pairs)
    out["base_dn"] = (dn_all, pairs)
    return out


def flat_outcome(bars_by_symbol):
    """历史横盘（5 日累计与单日 |变动| 均 <3%）按距 250 日高分层后的后续走向。"""
    layers = {"< -50%": [], "-50~-25%": [], "-25~-10%": [], "> -10%": []}
    for bars in bars_by_symbol.values():
        if len(bars) < 270:
            continue
        closes = [b["close"] for b in bars]
        rates = [b.get("change_rate") for b in bars]
        if any(not isinstance(x, (int, float)) for x in rates):
            continue
        for i in range(255, len(rates) - 10):
            win = rates[i - 5:i]
            if not all(abs(x) < 3 for x in win):
                continue
            if abs((closes[i - 1] / closes[i - 6] - 1) * 100) >= 3:
                continue
            hi = max(closes[i - 250:i])
            dh = (closes[i - 1] / hi - 1) * 100 if hi else 0
            g = pa.high_bucket(dh)
            layers[g].append(((closes[i + 5] / closes[i] - 1) * 100,
                              (closes[i + 10] / closes[i] - 1) * 100))
    out = {}
    for g, v in layers.items():
        if not v:
            continue
        f5 = [x[0] for x in v]
        f10 = [x[1] for x in v]
        out[g] = {
            "n": len(v),
            "f5": _mean(f5), "f5_up": sum(1 for x in f5 if x > 0) / len(f5),
            "f10": _mean(f10), "f10_up": sum(1 for x in f10 if x > 0) / len(f10),
        }
    return out


# --------------------------------------------------------------------------- 输出
def _fmt(v, suffix="%", digits=1):
    if v is None:
        return "n/a"
    return ("%+." + str(digits) + "f") % v + suffix


def _fmt_cond(x):
    if not x:
        return "n/a"
    ci = x.get("ci")
    ci_txt = "[%4.1f,%4.1f]" % (ci[0] * 100, ci[1] * 100) if ci else "[ n/a, n/a]"
    p = x.get("p_perm")
    return "%d/%d %5.1f%% %s 其余日%5.1f%% %+6.1fpp p=%.3f" % (
        x["k"], x["n"], x["rate"] * 100, ci_txt, x["base"] * 100, x["diff_pp"],
        p if p is not None else float("nan"))


def _fmt_lag1(x):
    if not x or x.get("r") is None:
        return "n/a"
    ci = x.get("ci")
    ci_txt = "[%+.3f,%+.3f]" % (ci[0], ci[1]) if ci else "[ n/a , n/a ]"
    p = x.get("p_perm")
    return "%+.3f %s p=%.3f" % (x["r"], ci_txt, p if p is not None else float("nan"))


def _fmt_mean_cond(d):
    if not d or d.get("ev") is None or d.get("base") is None:
        return "n/a"
    p = d.get("p_perm")
    return "事件%+6.2f%% 其余%+6.2f%% 差%+6.2fpp p=%.3f" % (
        d["ev"], d["base"], d["diff"], p if p is not None else float("nan"))


def _fmt_half(halves, idx):
    h = halves[idx] if halves and len(halves) > idx else None
    if not h:
        return "n/a"
    parts = []
    for key in ("up", "dn"):
        v = h.get(key)
        if v and v[1]:
            parts.append("%.1f%%(%d/%d)" % (v[0] / v[1] * 100, v[0], v[1]))
        else:
            parts.append("n/a")
    return "涨后%s 跌后%s" % (parts[0], parts[1])


def cmd_all(events=False):
    cfg = watchlist()
    groups = concepts(cfg)
    rs_all = load_rs_all()
    dates = sorted(rs_all.keys())
    if not dates:
        print("=== 板块层技术分析：无 RS 快照（l1-base/data/rs 为空）===")
        return
    latest_rs_date = dates[-1]

    bars_by_symbol = {}
    names = {}
    for g in groups:
        for s in members_of(cfg, g):
            if s not in bars_by_symbol:
                doc = l2_in.kline_doc(s, "daily")
                bars_by_symbol[s] = (doc.get("bars") or None) if doc else None
                names[s] = (doc.get("name") or "") if doc else ""
    valid_bars = {s: b for s, b in bars_by_symbol.items() if b}
    latest_k_date = max((b[-1].get("date") for b in valid_bars.values()), default=None)

    # 全部组的 RS 系列 + 每日均值（算排名用）
    series_by_group = {}
    mean_by_group = {}
    for g in groups:
        series_by_group[g] = group_rs_series(cfg, g, rs_all)
        mean_by_group[g] = {d: v["mean"] for d, v in series_by_group[g].items()}

    # 口径警告
    uni_anom = [d for d in dates if (rs_all[d].get("universe") or 0) > 6000]

    print("=== 板块层技术分析 (sector_action) ===")
    print("数据: RS 快照 %d 天 (%s ~ %s) | 日线K线截至 %s | 宽度快照目录 %s"
          % (len(dates), dates[0], latest_rs_date, latest_k_date,
             "有" if os.path.isdir(l1_out.market_health_dir()) else "无"))
    print("口径: 等权平均 = 手选组的平均，不是板块指数（beta/市值未剥离）；"
          "RS 比 K 线晚一个交易日；")
    print("      RS universe 异常日（>6000，基准池口径不同，跨日比较 RS 要留意）: %s"
          % (", ".join(uni_anom) if uni_anom else "无"))
    print("      组内成员的价位类字段（斐波那契/梯子/CD 日期）不平均——不是同一尺度；只计数。")
    print()

    # ---------- 0. RS 覆盖自检 ----------
    cov = rs_coverage(cfg, rs_all)
    print("=== 0. RS 覆盖自检（清单 %d 只 × %d 天快照）==="
          % (cov["members"], cov["days"]))
    if cov["missing_all"] or cov["partial"]:
        print("完整覆盖 %d/%d；整只缺 %d 只：%s"
              % (cov["full"], cov["members"], len(cov["missing_all"]),
                 ", ".join(cov["missing_all"]) or "无"))
        if cov["partial"]:
            print("部分日期缺 %d 只：" % len(cov["partial"]))
            for s, got, missing in cov["partial"]:
                if len(missing) <= 3:
                    miss_txt = ", ".join(missing)
                else:
                    miss_txt = "%s 等%d天" % (", ".join(missing[:3]), len(missing))
                print("  %-8s %d/%d 缺 %s"
                      % (s, got, cov["days"], miss_txt))
        print("有缺口先本地重投影（0 流量，读 rs-history/ 原始）: "
              "python3 agents/scripts/download_rs_history.py --rebuild")
        print("rs-history/ 缺这些日期原始时才下载一次 --days 30；"
              "rebuild 后仍缺 = 源端无 RS（ETF 不在排名池 / 新股不足 12 个月 "
              "rs_rating=None / 源无此票），照实写缺、不填 0。")
    else:
        print("清单成员在全部快照日均有 RS：%d/%d"
              % (cov["full"], cov["members"]))
    print()

    # ---------- A. 状态与位置 ----------
    print("=== A. 状态与位置（RS %s + K线 %s）===" % (latest_rs_date, latest_k_date))
    print("概念         n  RS均值  RS_sd  stage分布            距250高   20日     60日    K线末根涨跌家数  放量(量比≥1.5)  ATR%")
    print("-" * 118)
    rows_a = []
    for g in groups:
        members = members_of(cfg, g)
        ser = series_by_group[g]
        rsd = ser.get(latest_rs_date) or {}
        adv = []
        dhigh = []
        r20 = []
        r60 = []
        volburst = 0
        vr_n = 0
        atrp = []
        for s in members:
            b = valid_bars.get(s)
            if not b:
                continue
            cl = [x["close"] for x in b]
            v = indicators.return_over_n(cl, 20)
            if v is not None:
                r20.append(v)
            v = indicators.return_over_n(cl, 60)
            if v is not None:
                r60.append(v)
            v = indicators.distance_from_high(cl, 250)
            if v is not None:
                dhigh.append(v)
            vr = pa.vol_ratio(b)
            if vr is not None:
                vr_n += 1
                if vr >= 1.5:
                    volburst += 1
            av = indicators.atr([x["high"] for x in b],
                                [x["low"] for x in b], cl)
            if av and av[-1] is not None and cl[-1]:
                atrp.append(av[-1] / cl[-1] * 100.0)
        cons = intra_consistency(cfg, g, latest_rs_date, rs_all, valid_bars)
        st = " ".join("%s:%d" % (("S%s" % k if k is not None else "S?"), v)
                      for k, v in sorted(cons["stage"].items(),
                                         key=lambda kv: str(kv[0])))
        rows_a.append((g, len(members), rsd.get("mean"), rsd.get("sd"),
                       st, _mean(dhigh), _mean(r20), _mean(r60),
                       "%d涨/%d跌" % (cons["up"], cons["dn"]),
                       (rsd.get("n") or 0),
                       "%d/%d" % (volburst, vr_n) if vr_n else "n/a",
                       _mean(atrp)))
    rows_a.sort(key=lambda x: (x[2] if x[2] is not None else -1), reverse=True)
    for g, n, rs, sd, st, dh, a20, a60, br, cov, vb, atr_avg in rows_a:
        print("%-11s%3d %6s %6s  %-18s %7s %7s %7s  %-12s  %-10s   %s"
              % (g, n,
                 "%.1f" % rs if rs is not None else "n/a",
                 "%.1f" % sd if sd is not None else "n/a",
                 st or "-",
                 _fmt(dh), _fmt(a20), _fmt(a60), br, vb,
                 "%.2f%%" % atr_avg if atr_avg is not None else "n/a"))
    print("  (放量=组内当日 vol_ratio>=1.5 家数/有量比家数；ATR%=Wilder ATR14/收盘，组内均值)")
    print()

    # ---------- B. 组内相对位置（全部成员逐个列出） ----------
    print("=== B. 组内相对位置（按最新 RS %s 降序；全部成员）===" % latest_rs_date)
    print("概念 / 代码        名称                 RS   S   距250高   20日     60日    末根涨跌")
    print("-" * 92)
    for g in groups:
        by = (rs_all.get(latest_rs_date) or {}).get("bySymbol") or {}
        rows = []
        for s in members_of(cfg, g):
            v = by.get(s) or {}
            rs = v.get("rs")
            b = valid_bars.get(s)
            dh = a20 = a60 = chg = None
            if b:
                cl = [x["close"] for x in b]
                dh = indicators.distance_from_high(cl, 250)
                a20 = indicators.return_over_n(cl, 20)
                a60 = indicators.return_over_n(cl, 60)
                chg = b[-1].get("change_rate")
            rows.append((s, rs if isinstance(rs, (int, float)) else -1,
                         v.get("stage"), dh, a20, a60, chg))
        rows.sort(key=lambda x: x[1], reverse=True)
        print("--- %s (%d只) ---" % (g, len(rows)))
        for s, rs, st, dh, a20, a60, chg in rows:
            rs_txt = ("%3d" % rs) if rs >= 0 else " n/a"
            st_txt = ("S%s" % st) if st is not None else "-"
            print("  %-8s %-18s %s  %-2s  %7s %7s %7s  %7s"
                  % (s[3:], (names.get(s) or "")[:18], rs_txt, st_txt,
                     _fmt(dh), _fmt(a20), _fmt(a60),
                     ("%+.2f%%" % chg) if isinstance(chg, (int, float)) else "n/a"))
    print()

    # ---------- C. 动态与演化 ----------
    print("=== C. 动态与演化（%d 天 RS 历史；排名为组间 RS 均值排名，1=最强）==="
          % len(dates))
    print("概念        RS最新  5日Δ   20日Δ  排名最新  排名%d日前  排名变化  组内RS同向(最近一日)"
          % LOOKBACK)
    print("-" * 100)
    prev_date = dates[-2] if len(dates) >= 2 else None
    rows_c = []
    for g in groups:
        ser = series_by_group[g]
        rs_now = ser.get(latest_rs_date, {}).get("mean")
        ch5 = rs_change(ser, dates, 5)
        ch20 = rs_change(ser, dates, LOOKBACK)

        def rank_at(date):
            vals = sorted(((gg, mean_by_group[gg].get(date)) for gg in groups
                           if mean_by_group[gg].get(date) is not None),
                          key=lambda x: x[1], reverse=True)
            for i, (gg, _) in enumerate(vals, 1):
                if gg == g:
                    return i
            return None

        rn = rank_at(latest_rs_date)
        rp = rank_at(dates[-1 - LOOKBACK]) if len(dates) > LOOKBACK else None
        rchg = (rp - rn) if (rn is not None and rp is not None) else None
        # 组内 RS 同向：relative latest vs prev
        up = dn = same = 0
        if prev_date:
            a = (rs_all.get(latest_rs_date) or {}).get("bySymbol") or {}
            b = (rs_all.get(prev_date) or {}).get("bySymbol") or {}
            for s in members_of(cfg, g):
                va, vb = a.get(s), b.get(s)
                if not va or not vb:
                    continue
                ra, rb = va.get("rs"), vb.get("rs")
                if not isinstance(ra, (int, float)) or not isinstance(rb, (int, float)):
                    continue
                if ra > rb:
                    up += 1
                elif ra < rb:
                    dn += 1
                else:
                    same += 1
        rows_c.append((g, rs_now, ch5, ch20, rn, rp, rchg, up, dn))
    rows_c.sort(key=lambda x: (x[2] if x[2] is not None else -999), reverse=True)
    for g, rs, ch5, ch20, rn, rp, rchg, up, dn in rows_c:
        print("%-11s %5s %7s %7s   %5s    %5s      %5s    %d涨/%d跌"
              % (g,
                 "%.1f" % rs if rs is not None else "n/a",
                 ("%+.1f" % ch5) if ch5 is not None else "n/a",
                 ("%+.1f" % ch20) if ch20 is not None else "n/a",
                 rn if rn else "-", rp if rp else "-",
                 ("%+d" % rchg) if rchg is not None else "-",
                 up, dn))
    print()

    # ---------- D. 统计倾向 ----------
    print("=== D. 统计倾向（全池 %d 只，日线 K 线）===" % len(valid_bars))
    cont = continuity(valid_bars)
    print("延续性（最近 %d 个交易日，%d 只）:" % (CONTINUITY_DAYS, cont["n"]))
    for lag in range(1, 6):
        v = cont["lags"][lag]
        print("  lag%d: 均值 %+.4f  中位 %+.4f  正相关比例 %.1f%%"
              % (lag, v["mean"], v["median"], (v["pos_pct"] or 0) * 100))
    if cont["up_cont"]:
        n, t = cont["up_cont"]
        bu, bt = cont["base_up"]
        rk, rn = bu - n, bt - t
        rp = rk / rn * 100 if rn else float("nan")
        print("  今日涨>1%% → 明日续涨: %d/%d = %.1f%% | 其余日基准(次日>0): %d/%d = %.1f%% 差 %+.1fpp"
              % (n, t, n / t * 100, rk, rn, rp, n / t * 100 - rp))
    if cont["dn_cont"]:
        n, t = cont["dn_cont"]
        bd, bt = cont["base_dn"]
        rk, rn = bd - n, bt - t
        rp = rk / rn * 100 if rn else float("nan")
        print("  今日跌<-1%% → 明日续跌: %d/%d = %.1f%% | 其余日基准(次日<0): %d/%d = %.1f%% 差 %+.1fpp"
              % (n, t, n / t * 100, rk, rn, rp, n / t * 100 - rp))
    print("  (池化样本：同日多只同向、相邻日重叠，观测非独立；只报基准与差值，不报显著性 p)")
    print()
    print("横盘后走向（5日累计与单日|变动|<3% 算横盘；按横盘时距 250 日高分；全历史统计，非预测）:")
    fo = flat_outcome(valid_bars)
    print("  距250日高     样本数   后5日    5日上涨比例   后10日   10日上涨比例")
    print("  " + "-" * 68)
    for g in ["< -50%", "-50~-25%", "-25~-10%", "> -10%"]:
        v = fo.get(g)
        if not v:
            print("  %-12s 无样本" % g)
            continue
        print("  %-12s %6d  %+7.2f%%   %5.1f%%      %+7.2f%%   %5.1f%%"
              % (g, v["n"], v["f5"], v["f5_up"] * 100, v["f10"], v["f10_up"] * 100))
    print()

    # ---------- E. 板块等权指数（梯子/摆动/背驰） ----------
    print("=== E. 板块等权归一指数（非 ETF；成员按首个共同交易日收盘归一后等权，High/Low 同样取归一后均值）===")
    print("概念        净值   蓝梯[上/下]         黄梯[上/下]         位置      距蓝上沿")
    print("-" * 100)
    for g in groups:
        members = members_of(cfg, g)
        idxbars, gap = sector_equal_weight_bars(members, valid_bars)
        if gap:
            print("%-11s 无效: %s" % (g, gap))
            continue
        highs = [x["high"] for x in idxbars]
        lows = [x["low"] for x in idxbars]
        closes = [x["close"] for x in idxbars]
        ld = indicators.ladder(highs, lows)
        bu, bl = ld["blue_upper"][-1], ld["blue_lower"][-1]
        yu, yl = ld["yellow_upper"][-1], ld["yellow_lower"][-1]
        c = closes[-1]
        pos = "站上蓝上沿" if c > bu else ("跌破蓝下沿" if c < bl else "蓝梯内")
        dist = (c / bu - 1) * 100 if bu else None
        dif = pa.dif_series(idxbars)
        sw = pa.swings(idxbars, pa.SWING_K)
        print("%-11s %.3f  [%.3f/%.3f]   [%.3f/%.3f]   %-7s  %s"
              % (g, c, bu, bl, yu, yl, pos, _fmt(dist)))
        print("    主摆动高: %s" % pa.summarize(sw, dif, "高"))
        print("    主摆动低: %s" % pa.summarize(sw, dif, "低"))
    print()

    # ---------- F. 板块间 20 日收益相关性 ----------
    print("=== F. 板块间 %d 日收益相关性（组等权日涨跌序列，Pearson；数据截至 %s）==="
          % (LOOKBACK, latest_k_date))
    ret_map = {s: {x["date"]: x.get("change_rate") for x in b}
               for s, b in valid_bars.items()}
    all_dates = sorted({d for rm in ret_map.values() for d in rm})
    dates_n = all_dates[-LOOKBACK:]
    group_rets = {g: group_daily_returns(members_of(cfg, g), ret_map, dates_n)
                  for g in groups}
    pairs = []
    for i in range(len(groups)):
        for j in range(i + 1, len(groups)):
            a, b = group_rets[groups[i]], group_rets[groups[j]]
            xs, ys = [], []
            for k in range(len(dates_n)):
                if a[k] is not None and b[k] is not None:
                    xs.append(a[k])
                    ys.append(b[k])
            if len(xs) >= 12:
                c = _corr(xs, ys)
                if c is not None:
                    pairs.append((c, groups[i], groups[j], len(xs)))
    pairs.sort(reverse=True)
    hi_pairs = [p for p in pairs if p[0] >= 0.8]
    print("  可算对数=%d  相关系数≥0.8 的对数=%d" % (len(pairs), len(hi_pairs)))
    print("  高相关 TOP15: 概念A ~ 概念B    corr(n)")
    for c, g1, g2, n in pairs[:15]:
        print("    %-10s ~ %-10s  %+.2f (n=%d)" % (g1, g2, c, n))
    print()

    # ---------- G. 未来 5 个交易日财报（可选 --events） ----------
    if events:
        today = _date.today()
        begin = today.isoformat()
        end = (today + _timedelta(days=6)).isoformat()
        all_syms = sorted({s for g in groups for s in members_of(cfg, g)})
        res = fetch_earnings(all_syms, begin, end)
        print("=== G. 未来 5 个交易日财报（calendar.py earnings；%s ~ %s）===" % (begin, end))
        errs = res.get("errors") or []
        earn = res.get("earnings")
        if errs:
            print("  查询有错误（不能当作无事件）: %s"
                  % json.dumps(errs, ensure_ascii=False)[:300])
        if earn is None:
            print("  未取得 earnings 数据（errors 非空或没查）——不写成'无重要事件'")
        else:
            print("  查得事件条数: %d（空数组=查了没数据）" % len(earn))
            by_sym = {}
            for r in earn:
                by_sym.setdefault(r.get("security"), []).append(r)
            any_ev = False
            for g in groups:
                evs = []
                for s in members_of(cfg, g):
                    for r in by_sym.get(s, []):
                        evs.append("%s %s %s" % (
                            s[3:], r.get("earnings_date"), r.get("period_text") or ""))
                if evs:
                    any_ev = True
                    print("  %-11s %s" % (g, " | ".join(evs)))
            if not any_ev:
                print("  本窗口内所有概念成员均无财报记录")
        print()

    # ---------- H. 均值回归 vs 趋势跟随（按大盘环境分层） ----------
    print("=== H. 均值回归 vs 趋势跟随（按 exposure 档位分层；重叠交易日）===")
    buckets, ndays = regime_winrates(valid_bars)
    if not buckets:
        print("  无 market-health 历史（l1-base/data/market-health 为空）——算不了")
    else:
        mh_now = load_market_health()
        cur_date = max(mh_now) if mh_now else None
        cur_e = mh_now.get(cur_date) if cur_date else None
        cur_bkt = _exp_bucket(cur_e)
        print("  当前 exposure=%s (%s) -> 档位 %s" % (cur_e, cur_date, cur_bkt))
        print("  重叠交易日=%d  | 档位  天数 | 涨>1%%→续涨 (事件n) 其余日基准 差pp | 跌<-1%%→续跌 (事件n) 其余日基准 差pp | lag1相关" % ndays)
        order = ["<20", "20-40", "40-60", "60-80", ">=80"]
        for bkt in order:
            s = buckets.get(bkt)
            if not s:
                continue
            u = s["up_up"] + s["up_dn"]
            d = s["dn_dn"] + s["dn_up"]
            up_pct = s["up_up"] / u * 100 if u else None
            dn_pct = s["dn_dn"] / d * 100 if d else None
            ru = s["pairs"] - u
            up_base = (s["up_all"] - s["up_up"]) / ru * 100 if ru else None
            rd = s["pairs"] - d
            dn_base = (s["dn_all"] - s["dn_dn"]) / rd * 100 if rd else None
            up_diff = ("%+5.1f" % (up_pct - up_base)) if (up_pct is not None and up_base is not None) else "  n/a"
            dn_diff = ("%+5.1f" % (dn_pct - dn_base)) if (dn_pct is not None and dn_base is not None) else "  n/a"
            cc = sum(s["corrs"]) / len(s["corrs"]) if s["corrs"] else None
            print("  %-6s %4d | %5s%% (n=%-4d) 基%5s%% %spp | %5s%% (n=%-4d) 基%5s%% %spp | %s"
                  % (bkt, s["days"],
                     ("%5.1f" % up_pct) if up_pct is not None else "  n/a", u,
                     ("%5.1f" % up_base) if up_base is not None else " n/a", up_diff,
                     ("%5.1f" % dn_pct) if dn_pct is not None else "  n/a", d,
                     ("%5.1f" % dn_base) if dn_base is not None else " n/a", dn_diff,
                     ("%+.3f" % cc) if cc is not None else " n/a "))
        print("  (档位内为跨票池化样本，非独立；只报其余日基准与差值，不报显著性 p)")
    print()
    gc = group_continuity(cfg, groups, valid_bars)
    gc_days = [s["n"] for s in gc]
    if gc_days and min(gc_days) == max(gc_days):
        day_txt = "%d 日" % gc_days[0]
    elif gc_days:
        day_txt = "%d~%d 日" % (min(gc_days), max(gc_days))
    else:
        day_txt = "0 日"
    print("  板块级延续性（组等权日收益；全部日线共同日期；阈值=组自身|日收益|中位数(≥0.5%%)；样本 %d 组、每组 %s）"
          % (len(gc), day_txt))
    print("  口径：率=事件次日同向占比；[..]=Wilson 95%CI（未校正相邻对重叠，仅供量级）；基准=其余日同向占比；")
    print("        p=循环移位置换检验（保留序列自相关、排除同期、双侧；最小可达 1/(N-5)）；lag1 相关 95%CI 用 Fisher-z；")
    print("        分段=前/后半段（同一阈值）；幅度=事件后条件均值差（收益率百分点）；汇总按 BH-FDR；")
    print("        窗口=各成员全部日线共同日期（有值成员等权；新上市成员上市后才进入组均值；单窗口非样本外）。")
    print("  概念        天 | 组涨→续涨（事件 k/n）                                      | 组跌→续跌（事件 k/n）")
    for s in gc:
        print("  %-11s %3d | %-58s | %-58s"
              % (s["group"], s["n"], _fmt_cond(s["up"]), _fmt_cond(s["dn"])))
    print("  概念        lag1 相关                      | 涨后次日均值                           | 涨后5日均值                            | 前半段 | 后半段")
    for s in gc:
        print("  %-11s %-30s | %-38s | %-38s | %s | %s"
              % (s["group"], _fmt_lag1(s["lag1"]),
                 _fmt_mean_cond(s["day"]), _fmt_mean_cond(s["fwd"]),
                 _fmt_half(s["halves"], 0), _fmt_half(s["halves"], 1)))
    print("  --- 剔除共同因子：组日收益 − 大盘组日收益（各自阈值=超额收益|日收益|中位数(≥0.5%)）---")
    print("  概念        天 | 超额涨后（事件 k/n）                                      | 超额跌后（事件 k/n）                                      | 超额 lag1 相关")
    for s in gc:
        ex = s.get("excess")
        if not ex:
            print("  %-11s %3d | （大盘基准本身）" % (s["group"], s["n"]))
            continue
        print("  %-11s %3d | %-56s | %-56s | %s"
              % (s["group"], ex["n"], _fmt_cond(ex["up"]), _fmt_cond(ex["dn"]),
                 _fmt_lag1(ex["lag1"])))

    def _pvals(key, excess=False):
        ps = []
        for s in gc:
            d = s.get("excess") if excess else s
            if not d:
                continue
            if key == "lag1":
                ps.append(d["lag1"]["p_perm"])
            else:
                ps.append(d[key]["p_perm"] if d.get(key) else None)
        return ps

    def _sig_count(ps):
        valid = [p for p in ps if p is not None]
        if not valid:
            return (0, 0, 0)
        qs = _bh_q(ps)
        return (len(valid), sum(1 for p in valid if p < 0.05),
                sum(1 for q in qs if q is not None and q < 0.05))

    print("  多重检验汇总（BH-FDR，逐组独立检验；随机期望假阳性≈0.05×m）：")
    for scope, ex_flag in (("原始", False), ("剔除大盘", True)):
        parts = []
        for title, key in (("组涨→续涨", "up"), ("组跌→续跌", "dn"), ("lag1相关", "lag1")):
            m, k1, k2 = _sig_count(_pvals(key, excess=ex_flag))
            parts.append("%s p<0.05 %d/%d 组(q<0.05 %d)" % (title, k1, m, k2))
        print("    %s：%s" % (scope, "；".join(parts)))
    print("  (描述性统计、单窗口非样本外；p/q 不显著只能写「未见显著差异」，不得贴均值回归/趋势延续标签)")
    print()

    print("注：等权平均不是板块指数；RS 快照晚于 K 线；历史概率非预测、未按当前大盘环境分层。"
          "板块等权指数是归一净值，不是可交易指数。")


def main():
    ap = argparse.ArgumentParser(
        description="板块层技术分析（只算事实，不做判断；RS 历史 + K 线 + 统计倾向）")
    ap.add_argument("--out", help="把完整结果写入文件，屏幕只回显一行路径；长输出用它避免截断；相对路径锚定仓库根")
    ap.add_argument("--events", action="store_true",
                    help="附带查询未来 5 个交易日财报日历（调 calendar.py earnings；失败进 errors 不冒充空）")
    args = ap.parse_args()

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        cmd_all(events=args.events)
    text = buf.getvalue()
    if args.out:
        path = os.path.abspath(os.path.join(_ROOT, args.out))
        parent = os.path.dirname(path)
        if parent and not os.path.isdir(parent):
            os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        print("完整结果已写入 %s (%d 字节)" % (path, len(text)))
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
