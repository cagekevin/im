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

    返回 (buckets, overlap_days)。buckets[档位] = {
      days, up_cont:(num,total), dn_cont:(num,total), lag1_mean }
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
                                      "dn_dn": 0, "dn_up": 0, "corrs": []})
        st["days"] += 1
        xs, ys = [], []
        for s, rm in ret_map.items():
            a, b = rm.get(d), rm.get(nd)
            if a is None or b is None:
                continue
            xs.append(a)
            ys.append(b)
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
    """按概念组统计组等权日收益的「涨→续涨 / 跌→续跌」与 lag1 自相关。

    阈值 = 组自身日收益绝对值中位数（下限 0.5%）——组被平滑，固定 1% 会太少。
    返回 [(组, days, uu, u, dd, dn, lag1)]，按 lag1 降序。
    只出数字，不贴「趋势/反转」标签——那是读数据的人按 SOP 做的判断。
    """
    ret_map = {s: {_norm_date(x["date"]): x.get("change_rate") for x in b}
               for s, b in valid_bars.items()}
    mh = load_market_health()
    alldates = sorted({d for rm in ret_map.values() for d in rm})
    if mh:
        alldates = [d for d in alldates if d in mh]
    out = []
    for g in groups:
        ms = members_of(cfg, g)
        gr = []
        for d in alldates:
            vals = [ret_map[s].get(d) for s in ms
                    if s in ret_map and ret_map[s].get(d) is not None]
            gr.append(statistics.mean(vals) if vals else None)
        vv = [x for x in gr if x is not None]
        if len(vv) < 20:
            continue
        th = max(statistics.median([abs(x) for x in vv]), 0.5)
        uu = ud = dd = du = 0
        for i in range(len(gr) - 1):
            a, b = gr[i], gr[i + 1]
            if a is None or b is None:
                continue
            if a > th:
                if b > 0:
                    uu += 1
                else:
                    ud += 1
            elif a < -th:
                if b < 0:
                    dd += 1
                else:
                    du += 1
        pairs = [(gr[i], gr[i + 1]) for i in range(len(gr) - 1)
                 if gr[i] is not None and gr[i + 1] is not None]
        c = _corr([p[0] for p in pairs], [p[1] for p in pairs]) if len(pairs) > 2 else None
        out.append((g, len(vv), uu, uu + ud, dd, dd + du, c))
    out.sort(key=lambda r: -(r[6] or 0))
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


def continuity(bars_by_symbol, window=CONTINUITY_DAYS):
    """全池日间涨跌延续性：自相关 lag1-5 + 条件概率。"""
    series = []
    for bars in bars_by_symbol.values():
        r = [b.get("change_rate") for b in bars]
        if len(r) >= window + 6 and all(isinstance(x, (int, float)) for x in r[-window - 6:]):
            series.append([float(x) for x in r])
    out = {"n": len(series), "lags": {}, "up_cont": None, "dn_cont": None}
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
    for r in series:
        for i in range(len(r) - window - 1, len(r) - 1):
            t, nx = r[i], r[i + 1]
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
        print("  今日涨>1%% → 明日续涨: %d/%d = %.1f%%" % (n, t, n / t * 100))
    if cont["dn_cont"]:
        n, t = cont["dn_cont"]
        print("  今日跌<-1%% → 明日续跌: %d/%d = %.1f%%" % (n, t, n / t * 100))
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
        print("  重叠交易日=%d  | 档位  天数 | 涨>1%%→续涨 | 跌<-1%%→续跌 | lag1相关" % ndays)
        order = ["<20", "20-40", "40-60", "60-80", ">=80"]
        for bkt in order:
            s = buckets.get(bkt)
            if not s:
                continue
            u = s["up_up"] + s["up_dn"]
            d = s["dn_dn"] + s["dn_up"]
            up_pct = s["up_up"] / u * 100 if u else None
            dn_pct = s["dn_dn"] / d * 100 if d else None
            cc = sum(s["corrs"]) / len(s["corrs"]) if s["corrs"] else None
            print("  %-6s %4d | %5s%% | %5s%% | %s"
                  % (bkt, s["days"],
                     ("%5.1f" % up_pct) if up_pct is not None else "  n/a",
                     ("%5.1f" % dn_pct) if dn_pct is not None else "  n/a",
                     ("%+.3f" % cc) if cc is not None else " n/a "))
    print()
    gc = group_continuity(cfg, groups, valid_bars)
    gc_days = [n for _, n, *_ in gc]
    print("  板块级延续性（组等权日收益；阈值=组自身|日收益|中位数(≥0.5%%)；样本 %d 组、每组 %s 日）"
          % (len(gc), ("%d~%d" % (min(gc_days), max(gc_days))) if gc_days else "0"))
    print("  概念        天 | 组涨→续涨      组跌→续跌      | lag1相关")
    for g, n, uu, u, dd, dn, c in gc:
        up_pct = uu / u * 100 if u else 0
        dn_pct = dd / dn * 100 if dn else 0
        print("  %-11s %3d | %3d/%-3d %5.1f%%  %3d/%-3d %5.1f%% | %s"
              % (g, n, uu, u, up_pct, dd, dn, dn_pct,
                 ("%+.3f" % c) if c is not None else " n/a "))
    print("  (统计含噪声、样本有限；只列事实数字，不做趋势/反转判断)")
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
