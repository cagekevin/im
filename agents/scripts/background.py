#!/usr/bin/env python3
"""大盘背景分析材料：读所有已落盘数据，出一个给 AI 读的 txt。

只读、不联网；唯一写盘是 output/context/background.txt（分析产物，§1.4 允许）。
一个 agent 一个 py：背景分析只读这一个文件出结论，不用翻 7 个 JSON、不用自己算三口径。

输入（全部已落盘，缺哪个就标缺口、不补数据）：
  l1-base/data/market-health/<date>.json      大盘健康
  l1-base/data/market-breadth/<date>.json     宽度
  l1-base/data/context/breadth_contrib/*.json  宽度贡献明细（三口径原料）
  l1-base/data/context/groups.json             组排名
  l1-base/data/context/rrg.json                组轮动
  l1-base/data/context/scoreboard.json         前向收益
  l1-base/data/context/factor.json             因子归因
  l1-base/data/context/cot/                    COT 逐品种
  l1-base/data/context/options.json            期权

输出：output/context/background.txt —— 中文、带数字、带数据日期与缺口、带使用红线。
（数据在 l1-base/data/ 大本营，output/ 只放分析产物。）
不下买卖结论：那是 L3 模型按 agents/技术分析师.md §3.4 做的事。

用法：
  python3 agents/scripts/background.py
  python3 agents/scripts/background.py --for-prompt   # 剥掉 §9 溯源表，只喂给网页端模型
"""
import argparse
import datetime
import glob
import json
import os
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CONTRIB_DIR = os.path.join(ROOT, "l1-base", "data", "context", "breadth_contrib")
EXT = os.path.join(ROOT, "l1-base", "data", "context")
OUT = os.path.join(ROOT, "output", "context", "background.txt")
ENTER_STREAK = 3  # 连正进榜门槛（连正热度，非「持续」）
BOARD_LBL_ENTER = f"连正{ENTER_STREAK}天"
BOARD_LBL_MORE = f"连正≥{ENTER_STREAK + 1}天"
COT_FOCUS = ("sp-500", "nasdaq-100", "russell-2000", "vix", "ust-10y",
             "gold", "bitcoin", "wti-crude", "usd-index", "japanese-yen")
STRONG_RS_MIN = 70
STRONG_N_MIN = 8
# 「持续」唯一判据：每段合计净>0 且 净正天数占比≥PERSIST_NUM/PERSIST_DEN。
PERSIST_NUM, PERSIST_DEN = 3, 5
PERSIST_FRAC = PERSIST_NUM / PERSIST_DEN
# 非重叠三段累计终点（升序 days，最新在末尾）：W1=近3天、W2=第4~10天、W3=第11~20天。
SEG_BOUNDS = (3, 10, 20)


def _latest(dirpath):
    fs = sorted(glob.glob(os.path.join(dirpath, "*.json")))
    return fs[-1] if fs else None


def _load(path):
    if not path or not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _contribs():
    days = []
    for path in sorted(glob.glob(os.path.join(CONTRIB_DIR, "*.json"))):
        doc = _load(path)
        counts = defaultdict(lambda: [0, 0])
        for c in doc.get("contributors", []):
            g = c.get("ibd_industry_group") or ""
            if not g:
                continue
            s = c.get("signals", {})
            # 与 _theme_daily_stats 口径统一：startswith 命中所有 up_4pct* / down_4pct* 衍生键
            if any(k.startswith("up_4pct") for k in s):
                counts[g][0] += 1
            if any(k.startswith("down_4pct") for k in s):
                counts[g][1] += 1
        days.append((doc.get("date") or os.path.basename(path)[:-5], counts))
    return days


def _segments(days):
    """非重叠三段（days 升序、days[-1] 最新），边界由 SEG_BOUNDS 唯一派生。
    不足 SEG_BOUNDS[-1] 天时按实际长度切，输出里标实际天数。"""
    lo = 0
    out = []
    for i, hi in enumerate(SEG_BOUNDS):
        seg = days[-hi:] if lo == 0 else days[-hi:-lo]
        out.append((f"W{i+1}", hi - lo, seg))
        lo = hi
    return out


def _seg_net(seg, key, kind="group"):
    """某段内 key 的逐日净值序列（缺失日按 0 占天数）。group 的 value 是 [涨,跌]，theme 是净整数。"""
    out = []
    for _, d in seg:
        v = d.get(key)
        if v is None:
            out.append(0)
        elif kind == "group":
            out.append(v[0] - v[1])
        else:
            out.append(v)
    return out


def is_persistent(vals):
    """「持续」唯一判据（全仓共用）：一段逐日净值合计>0 且 净正天数占比≥60%（整数 pos*5>=n*3，
    净值为0的日子不计净正）。三段各自达标才叫真持续，避免单段大脉冲污染长窗口。"""
    n = len(vals)
    if n == 0:
        return False
    pos = sum(1 for v in vals if v > 0)
    return sum(vals) > 0 and pos * PERSIST_DEN >= n * PERSIST_NUM


def _seg_summary(seg, kind="group"):
    """一段的全市场合计净、净正天数、实际天数，以及逐组/逐簇达标(is_persistent)名单。"""
    total_net = sum(sum((v[0] - v[1]) if kind == "group" else v for v in c.values()) for _, c in seg)
    pos_days = sum(1 for _, c in seg if sum((v[0] - v[1]) if kind == "group" else v for v in c.values()) > 0)
    keys = set().union(*(c.keys() for _, c in seg)) if seg else set()
    persistent = sorted(k for k in keys if is_persistent(_seg_net(seg, k, kind)))
    return {"actual": len(seg), "net": total_net, "pos_days": pos_days,
            "persistent": persistent}


def _board(days):
    """连正热度（事实描述，非「持续」）：连正3天进榜、连正≥4天。"""
    tail = days[-SEG_BOUNDS[-1]:]
    groups = set()
    for _, c in tail:
        groups.update(c)
    board = []
    for g in sorted(groups):
        streak = 0
        for _, c in reversed(tail):
            u, d = c.get(g, [0, 0])
            if u > d:
                streak += 1
            else:
                break
        if streak >= ENTER_STREAK:
            board.append((g, streak, BOARD_LBL_ENTER if streak == ENTER_STREAK else BOARD_LBL_MORE))
    board.sort(key=lambda x: (-x[1], x[0]))
    return board


def _fmt(v, suffix="", digits=1):
    if v is None:
        return "N/A（无数据）"
    return f"{v:.{digits}f}{suffix}" if isinstance(v, float) else f"{v}{suffix}"


def _cot_focus():
    """读 fetch_context.py 拉下来的 COT 逐品种，抽取 focal 参与者的净头寸/分位/周变化。"""
    out = []
    for slug in COT_FOCUS:
        doc = _load(os.path.join(EXT, "cot", slug + ".json"))
        if not doc or not doc.get("weeks"):
            out.append(None)
            continue
        weeks = doc["weeks"]
        who = doc.get("focal_participant")

        def pos(w):
            return next((p for p in w.get("positions", []) if p.get("participant") == who), {})

        cur = pos(weeks[-1])
        prev = pos(weeks[-2]) if len(weeks) > 1 else {}
        net = cur.get("net")
        net_prev = prev.get("net")
        delta = net - net_prev if net is not None and net_prev is not None else cur.get("delta_net")
        out.append({
            "name": doc.get("display_name", slug),
            "who": who,
            "price_symbol": doc.get("price_symbol"),
            "mapping": doc.get("price_mapping_kind"),
            "report_date": weeks[-1].get("report_date"),
            "net": net,
            "pct_oi": cur.get("net_pct_open_interest"),
            "pctile_3y": cur.get("percentile_3y"),
            "delta": delta,
        })
    return out


def _strong_groups(groups):
    """真持续强：RS≥70 + n≥8 + 1w/1m/3m/6m 名次全正。只算事实，不判强弱。"""
    if not groups:
        return []
    rk = groups.get("payload", {}).get("rankings", {}).get("rankings", [])
    out = []
    for x in rk:
        rs, n = x.get("avg_rs_rating") or 0, x.get("num_stocks") or 0
        chg = [x.get("rank_change_" + k) or 0 for k in ("1w", "1m", "3m", "6m")]
        if rs >= STRONG_RS_MIN and n >= STRONG_N_MIN and all(c > 0 for c in chg):
            out.append(x)
    return sorted(out, key=lambda x: -(x.get("avg_rs_rating") or 0))


MEMBERS_PATH = os.path.join(ROOT, "agents", "config", "theme_members.json")
TERMS_PATH = os.path.join(ROOT, "agents", "config", "terms_zh.json")
MICRO_ZH_PATH = os.path.join(ROOT, "agents", "config", "micro_zh.json")


def _theme_daily_stats(members, level):
    """把每日宽度明细（原始 JSON）按股票挂到主题某层，聚合 up_4pct/down_4pct 信号。
    返回 [(date, {name: 净信号数})]。一只股票可能属于多个主题，各计一次。"""
    out = []
    for path in sorted(glob.glob(os.path.join(CONTRIB_DIR, "*.json"))):
        doc = _load(path)
        if not doc:
            continue
        date = doc.get("date") or os.path.basename(path)[:-5]
        stat = defaultdict(int)
        for c in doc.get("contributors", []):
            sym = c.get("symbol")
            ms = members.get(sym)
            if not ms:
                continue
            sig = c.get("signals") or {}
            up = any(k.startswith("up_4pct") for k in sig)
            dn = any(k.startswith("down_4pct") for k in sig)
            if not (up or dn):
                continue
            # 该层去重（一只票同层多个 micro 归同一 tag/类时只算一次）
            names = {m[level] for m in ms}
            for name in names:
                stat[name] += (1 if up else 0) - (1 if dn else 0)
        out.append((date, stat))
    return out


def _load_terms():
    return _load(TERMS_PATH) or {}


def _zh(name, terms, kind=None, micro_zh=None):
    """中文展示，括号保留英文原文做溯源；词典里没有的原样返回（不造假翻译）。"""
    if name is None:
        return "—"
    table = None
    if kind == "group":
        table = terms.get("_groups", {})
    elif kind == "tag":
        table = terms.get("_tags", {})
    elif kind == "category":
        table = terms.get("_categories", {})
    elif kind == "micro":
        table = micro_zh or {}
    elif kind in (terms.get("_concepts", {}) or {}):
        table = terms["_concepts"][kind]
    zh = table.get(name) if table else None
    return f"{zh}（{name}）" if zh else str(name)


# ---------- v1.0+v1.1 三层粗筛包专用 helper（PLAN-36 审计定稿） ----------

def _date_key(d):
    """YYYYMMDD 整数或 YYYY-MM-DD 字符串 → YYYY-MM-DD，用于跨表对齐。"""
    s = str(d)
    return s[:4] + "-" + s[4:6] + "-" + s[6:8] if s.isdigit() and len(s) == 8 else s[:10]


def _l2_imports():
    """返回 (l2_in, chanlun, chanlun_screen, cfg)，失败返回 None。
    本脚本直接运行时 sys.path[0]=agents/scripts，其中的 calendar.py 遮蔽标准库，
    故先移开自身目录、加载标准库 calendar，再注入 L2 入口。"""
    here = os.path.dirname(os.path.abspath(__file__))
    saved = sys.path[:]
    sys.path[:] = [p for p in saved if os.path.abspath(p or ".") != here]
    try:
        import calendar  # noqa: F401 确保标准库
        l2 = os.path.join(ROOT, "l2-compute")
        if l2 not in sys.path:
            sys.path.insert(0, l2)
        import l2_in, chanlun, chanlun_screen
        cfg = _load(os.path.join(ROOT, "l3-analysis", "trading_system", "config", "chanlun.json")) or {}
        return l2_in, chanlun, chanlun_screen, cfg
    except Exception:
        return None
    finally:
        sys.path[:] = saved


def _rs_index(rs_rows, rs_columns):
    """RS 快照 rows(list) → {symbol: {列名: 值}}，只建一次。"""
    idx = {c: i for i, c in enumerate(rs_columns)}
    return {r[idx["symbol"]]: {c: r[i] for c, i in idx.items()} for r in rs_rows if r[idx["symbol"]]}


def _theme_map(members):
    """theme_members.members → (sym2themes, tag2syms, micro2syms)。
    sym2themes[sym] = [{tag, micro, category}]；一只票可挂多个 micro。"""
    sym2themes = defaultdict(list)
    tag2syms = defaultdict(set)
    micro2syms = defaultdict(set)
    for sym, items in (members or {}).items():
        for it in items:
            rec = {"tag": it.get("tag"), "micro": it.get("name"), "category": it.get("category"),
                   "weight": it.get("weight")}
            if rec not in sym2themes[sym]:
                sym2themes[sym].append(rec)
            if rec["tag"]:
                tag2syms[rec["tag"]].add(sym)
            if rec["micro"]:
                micro2syms[rec["micro"]].add(sym)
    return sym2themes, tag2syms, micro2syms


def _median(vals):
    import statistics
    v = [x for x in vals if x is not None]
    return statistics.median(v) if v else None


def _daily_sequence(br, days_n=40):
    """模块 A1：近 days_n 个交易日宽基 + 宽度日度原值序列（TSV 行列表）。
    缺数据列（RVOL/RSP/US10Y/完整VIX/事件标记）标 N/A，不填 0、不编。"""
    hist = (br or {}).get("history_90d") or []
    if not hist:
        return []
    by_date = {_date_key(x.get("date")): x for x in hist}
    dates = sorted(by_date)[-days_n:]
    idx = {}
    for sym in ("SPY", "QQQ", "IWM"):
        doc = _load(os.path.join(ROOT, "l1-base", "data", "kline", "daily", "US." + sym + ".json"))
        bars = (doc or {}).get("bars") or []
        idx[sym] = {_date_key(b.get("date")): b for b in bars}
    mh_dir = os.path.join(ROOT, "l1-base", "data", "market-health")
    mh_by_date = {}
    for p in glob.glob(os.path.join(mh_dir, "*.json")):
        d = _load(p)
        if d and d.get("date"):
            mh_by_date[d["date"]] = d
    spy_bars = sorted((idx["SPY"] or {}).values(), key=lambda x: _date_key(x.get("date")))
    spy_closes = [x.get("close") for x in spy_bars]
    spy_ma = {}
    for i, x in enumerate(spy_bars):
        k = _date_key(x.get("date"))
        c = x.get("close")
        ma50 = sum(spy_closes[i-49:i+1]) / 50 if i >= 49 and None not in spy_closes[i-49:i+1] else None
        ma200 = sum(spy_closes[i-199:i+1]) / 200 if i >= 199 and None not in spy_closes[i-199:i+1] else None
        spy_ma[k] = ((c / ma50 - 1) * 100 if ma50 and c else None,
                     (c / ma200 - 1) * 100 if ma200 and c else None)
    hdr = ("date | SPY_c | SPY_pct | SPY_RVOL | SPY距MA50% | SPY距MA200% | QQQ_pct | IWM_pct | "
           "RSP_pct | days_since_ftd | VIX | US10Y_Δbps | A/D净家数 | up4 | dn4 | net4_diff | "
           "r5 | r10 | T2108 | >MA200% | NH | NL | event")
    rows = [hdr]
    for dt in dates:
        b = by_date[dt]
        mh = mh_by_date.get(dt, {})
        spy = idx["SPY"].get(dt, {})
        qqq = idx["QQQ"].get(dt, {})
        iwm = idx["IWM"].get(dt, {})
        ftd_d = mh.get("follow_through_date")
        dist = ""
        if ftd_d and dt >= ftd_d:
            try:
                from datetime import date
                y, m, dd = (int(x) for x in dt.split("-"))
                fy, fm, fd = (int(x) for x in ftd_d[:10].split("-"))
                dist = str((date(y, m, dd) - date(fy, fm, fd)).days)
            except Exception:
                dist = "N/A"
        # 触发当日标 FTD*，FTD 有效期内后续日标 FTD有效（source 没有真实 dist_days/派发日数，不编）
        event = ("FTD*" if dist == "0" else "FTD有效") if mh.get("follow_through_day") else "-"
        u4, d4 = b.get("stocks_up_4pct"), b.get("stocks_down_4pct")
        adv, dec = b.get("advancing_count"), b.get("declining_count")
        ma50d, ma200d = spy_ma.get(dt, (None, None))
        cells = [
            dt, _fmt(spy.get("close")), _fmt(spy.get("change_rate"), "%", 2), "N/A",
            _fmt(ma50d, "%", 2), _fmt(ma200d, "%", 2),
            _fmt(qqq.get("change_rate"), "%", 2), _fmt(iwm.get("change_rate"), "%", 2), "N/A",
            dist or "N/A", _fmt(mh.get("vix")), "N/A",
            _fmt(None if adv is None or dec is None else adv - dec, "", 0),
            _fmt(u4, "", 0), _fmt(d4, "", 0),
            _fmt(None if u4 is None or d4 is None else u4 - d4, "", 0),
            _fmt(b.get("ratio_5day"), "", 2), _fmt(b.get("ratio_10day"), "", 2),
            _fmt(b.get("t2108_pct"), "%"), _fmt(b.get("above_sma200_pct"), "%"),
            _fmt(b.get("new_high_52week_count"), "", 0), _fmt(b.get("new_low_52week_count"), "", 0),
            event,
        ]
        rows.append(" | ".join(cells))
    return rows


def _index_chanlun_cards():
    """模块 A2：SPY/QQQ/IWM 周线+日线+4h 简版缠论结构卡（活跃中枢+笔数+锁死+分位+最近3笔路径）。
    复用 L2 唯一 owner：l2_in.kline_doc + chanlun.compute + chanlun_screen.facts_card。"""
    imp = _l2_imports()
    if imp is None:
        return ["- 缠论卡算不出（L2 入口不可用）"]
    l2_in, chanlun, chanlun_screen, cfg = imp
    out = []
    for sym in ("US.SPY", "US.QQQ", "US.IWM"):
        series = {}
        for lv in ("weekly", "daily", "4h"):
            doc = l2_in.kline_doc(sym, lv)
            bars = (doc or {}).get("bars") or []
            if not bars:
                continue
            norm = [{"ts": b.get("date"), "o": b.get("open"), "h": b.get("high"),
                     "l": b.get("low"), "c": b.get("close")} for b in bars]
            cl = chanlun.compute(norm, cfg)
            series[lv] = {"bars": norm, "asOf": doc.get("last_time"), "indicators": {"chanlun": cl}}
        if not series:
            out.append("- %s：无 K 线" % sym)
            continue
        card = chanlun_screen.facts_card(series, sym, config=cfg)
        levels = card.get("meta", {}).get("levels", {}) or {}
        out.append("- **%s**（close %s）" % (sym, _fmt(levels.get("daily", {}).get("close"))))
        for lv in ("weekly", "daily", "4h"):
            st = (card.get("timeframe_state") or {}).get(lv, {})
            if st.get("status") != "ok":
                out.append("  - %s：%s" % (lv, st.get("status", "无数据")))
                continue
            z = st.get("active_zs") or {}
            cz = st.get("close_zone") or {}
            cnt = st.get("counts") or {}
            zs_txt = "[%s, %s]" % (_fmt(z.get("zd")), _fmt(z.get("zg"))) if z else "无活跃中枢"
            lock = "ZG%s/ZD%s" % ("锁" if z.get("zg_locked") else "未锁", "锁" if z.get("zd_locked") else "未锁") if z else "—"
            pos = "%s 分位%s%% 距ZG%s%%" % (cz.get("enum", "—"), _fmt(cz.get("pos_in_zs_pct")), _fmt(cz.get("dist_to_zg_pct")))
            bis = ((series.get(lv, {}).get("indicators", {}).get("chanlun") or {}).get("bis") or [])
            path = []
            for b in bis[-3:]:
                pts = b.get("points") or []
                if len(pts) >= 2:
                    a, c = pts[0].get("price"), pts[-1].get("price")
                    path.append("%s%s→%s" % ("↑" if c and a and c > a else "↓", _fmt(a), _fmt(c)))
            path_txt = " / ".join(path) if path else "—"
            out.append("  - %s：活跃中枢 %s（%s笔，%s）· %s · 笔%s/段%s · 最近3笔 %s"
                       % (lv, zs_txt, _fmt(z.get("lines"), "", 0), lock, pos,
                          _fmt(cnt.get("bis"), "", 0), _fmt(cnt.get("xds"), "", 0), path_txt))
    return out


def _concept_metrics(syms, rs_idx, spy20):
    """给定一组成分股，从 RS 快照算客观概念指标。
    返回 dict：n / rs_med / rs80 / ma50pct / far40pct / p20_med / p20_ex2 / p20_win / reps / perf20_med。"""
    recs = [rs_idx[s] for s in syms if s in rs_idx and rs_idx[s].get("rs_rating") is not None]
    n = len(recs)
    if n == 0:
        return None
    rs = [r["rs_rating"] for r in recs]
    p20 = [r["perf_month"] for r in recs if r.get("perf_month") is not None]
    e50 = [r["ema_50_distance"] for r in recs if r.get("ema_50_distance") is not None]
    hi = [r["week_52_high_distance"] for r in recs if r.get("week_52_high_distance") is not None]
    adv = [r["adv_usd"] for r in recs if r.get("adv_usd") is not None]
    p20_sorted = sorted(p20, reverse=True)
    ex2 = p20_sorted[2:] if len(p20_sorted) > 2 else []
    reps = sorted([r for r in recs if r.get("adv_usd") is not None and r["adv_usd"] >= 3e7],
                  key=lambda r: -r["adv_usd"])[:2]
    return {
        "n": n,
        "rs_med": _median(rs),
        "rs80": 100 * sum(1 for x in rs if x >= 80) / len(rs),
        "ma50pct": 100 * sum(1 for x in e50 if x > 0) / len(e50) if e50 else None,
        "far40pct": 100 * sum(1 for x in hi if x > 40) / len(hi) if hi else None,
        "p20_med": _median(p20),
        "p20_ex2": sum(ex2) / len(ex2) if ex2 else None,
        "p20_win": 100 * sum(1 for x in p20 if spy20 is not None and x > spy20) / len(p20) if p20 and spy20 is not None else None,
        "reps": ", ".join(r["symbol"] for r in reps) if reps else "—",
        "perf20_by_sym": {r["symbol"]: r.get("perf_month") for r in recs},
    }


def _seg_net_str(seg, names, kind="theme"):
    """给定一段 days，返回 names 的 净贡献(净/正天数) 字符串。"""
    vals = _seg_net(seg, names, kind)
    return "%+d(%d/%d)" % (sum(vals), sum(1 for v in vals if v > 0), len(vals))


def _b3_posrate(daily, name, n_days=15, asof=None, kind="theme"):
    """概念在 B3 近 n_days 个交易日里「净正天数占比」（0~1，无信号日不计入分母）。
    kind=theme（B1，值为净信号数）或 group（B2，值为 [up, down]），与 _seg_net 同口径。
    与执行词 §2「B3 多日净正」同口径，供 _concept_table 排序与 _top_concepts 门禁共用。"""
    vals = []
    for dt, st in (daily or []):
        if asof and dt > asof:
            continue
        if name in st:
            v = st[name]
            net = (v[0] - v[1]) if kind == "group" else v
            vals.append((dt, net))
    vals = sorted(vals)[-n_days:]
    return sum(1 for _, v in vals if v > 0) / len(vals) if vals else None


def _concept_strength(m, posrate):
    """真概念强度分（0~100，与 n 无关）：跑赢SPY占比 + B3 净正天数占比×100 + RS 中位数，三项等权。
    与执行词 §2 判真概念同口径（剔除Top2后20d均涨>0 为前置门槛，另判），
    B1 排序与候选池 B 轨共用这一唯一强度口径，不再用绝对净家数（偏向大组）。"""
    win = m.get("p20_win") or 0
    rs = m.get("rs_med") or 0
    return (win + (posrate or 0) * 100 + rs) / 3


def _concept_table(level, members, days, rs_idx, spy20, rrg, terms, micro_zh,
                   min_n=5, top=22, theme_daily=None, group_contrib=None):
    """模块 B1（level=tag/micro）与 B2（level=group）共用客观列。
    theme_daily：_theme_daily_stats 结果（B1 用）；group_contrib：_contribs 结果（B2 用）。"""
    if level in ("tag", "micro"):
        daily = theme_daily
        segs = _segments(daily)
        sym_map = _theme_map(members)[1 if level == "tag" else 2]
        names = set(sym_map.keys())  # 全量概念，避免近20日无±4%波动的稳健慢牛概念被静默过滤
        rrg_map = {}
    else:
        daily = group_contrib
        segs = _segments(daily)
        sym_map = defaultdict(set)
        for r in rs_idx.values():
            if r.get("ibd_industry_group"):
                sym_map[r["ibd_industry_group"]].add(r["symbol"])
        names = set(sym_map.keys())
        rrg_map = {}
        for x in ((rrg or {}).get("payload", {}).get("groups", {}).get("groups", [])):
            tail = x.get("tail") or []
            direction = "—"
            if len(tail) >= 2:
                a, b = tail[max(0, len(tail) - 4)], tail[-1]
                direction = "右上" if b.get("x", 0) >= a.get("x", 0) and b.get("y", 0) >= a.get("y", 0) else \
                            "右下" if b.get("x", 0) >= a.get("x", 0) else \
                            "左上" if b.get("y", 0) >= a.get("y", 0) else "左下"
            rrg_map[x.get("industry_group")] = (x.get("quadrant"), direction)
    rows = []
    for name in names:
        m = _concept_metrics(sym_map.get(name, set()), rs_idx, spy20)
        if not m or m["n"] < min_n:
            continue
        seg = [_seg_net_str(s, name, "theme" if level in ("tag", "micro") else "group") for _, _, s in segs]
        posrate = _b3_posrate(daily, name, kind="group" if level == "group" else "theme")
        strength = _concept_strength(m, posrate)
        rows.append((strength, name, m, seg))
    # 排序与执行词 §2 判真概念同口径（真概念强度分），不再用绝对净家数（偏向大组）
    rows.sort(key=lambda t: (-t[0], -(t[2]["rs_med"] or 0), t[1]))
    L = []
    L.append("| 层级 | 名称 | n | 净贡献(近3日/第4-10日/第11-20日) | 20d涨幅中位数% | 剔除Top2后20d均涨% | 20d跑赢SPY占比% | >MA50% | 距52w高>40%占比% | RS中位数/RS≥80% | RRG象限&4周方向 | 成交额前2代表股 |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for _, name, m, seg in rows[:top]:
        kind = "tag" if level == "tag" else ("micro" if level == "micro" else "group")
        zh = _zh(name, terms, kind, micro_zh if kind == "micro" else None)
        q, dr = rrg_map.get(name, ("—", "—"))
        L.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s / %s | %s %s | %s |" % (
            level, zh, m["n"], " / ".join(seg),
            _fmt(m["p20_med"], "%"), _fmt(m["p20_ex2"], "%"), _fmt(m["p20_win"], "%"),
            _fmt(m["ma50pct"], "%", 0), _fmt(m["far40pct"], "%", 0),
            _fmt(m["rs_med"]), _fmt(m["rs80"], "%", 0),
            _zh(q, terms, "rrg_quadrant"), dr, m["reps"]))
    return L, [(name, m) for _, name, m, _ in rows[:top]]


def _concept_heatmap(top_names, theme_daily, n_days=15):
    """模块 B3：活跃概念近 n_days 个交易日逐日净贡献热力矩阵（net4_diff，theme 口径）。"""
    by_name = defaultdict(dict)
    for dt, st in (theme_daily or []):
        for k, v in st.items():
            by_name[k][dt] = v
    dates = sorted({dt for dt, _ in (theme_daily or [])})[-n_days:]
    L = ["| 概念 | " + " | ".join(d[5:] for d in dates) + " |"]
    L.append("|---" + "|".join("---" for _ in dates) + "|")
    for name in top_names[:10]:
        cells = [_fmt(by_name[name].get(dt), "", 0) if dt in by_name[name] else "—" for dt in dates]
        L.append("| %s | %s |" % (name, " | ".join(cells)))
    return L


def _chanlun_probe(sym, imp, atr14=None, with_struct=False):
    """联表补极简缠论初筛（复用 L2 facts_card，只用本地已落盘 K 线）。
    返回 (daily中枢[ZD,ZG](笔数,锁死,分位%), 4h中枢分位%, 最新有效买卖点[周期/类型/关联框],
    近10日最高回撤%, 近20日大缺口(上/下), 距最近可接位±ATR倍数, 当前状态, 近10日1B/2B标记)。
    with_struct=True 时额外返回第 2 项：结构化 dict（供 winner_pool.json，第二/三层直接读、不解析 TXT）。
    本地无 K 线则全标 N/A（无本地K线），绝不编。"""
    na = ("N/A(无本地K线)",) * 8
    if imp is None:
        return (("N/A(L2不可用)",) * 8, None) if with_struct else ("N/A(L2不可用)",) * 8
    l2_in, chanlun, chanlun_screen, cfg = imp
    series = {}
    for lv in ("daily", "4h", "60m"):
        doc = l2_in.kline_doc("US." + sym, lv)
        bars = (doc or {}).get("bars") or []
        if not bars:
            continue
        norm = [{"ts": b.get("date"), "o": b.get("open"), "h": b.get("high"),
                 "l": b.get("low"), "c": b.get("close")} for b in bars]
        series[lv] = {"bars": norm, "asOf": doc.get("last_time"),
                      "indicators": {"chanlun": chanlun.compute(norm, cfg)}}
    if "daily" not in series:
        return (na, None) if with_struct else na
    card = chanlun_screen.facts_card(series, "US." + sym, config=cfg)
    tf = card.get("timeframe_state") or {}
    d = tf.get("daily") or {}
    h = tf.get("4h") or {}
    z = d.get("active_zs") or {}
    cz = d.get("close_zone") or {}
    hcz = h.get("close_zone") or {}
    dbars = series["daily"]["bars"]
    atr = None
    # 近10日回吐% 与近20日大缺口（>=0.3×ATR14 或无 atr14 时 >=1%，并区分向上/向下）
    hi10 = max((b["h"] for b in dbars[-10:] if b.get("h") is not None), default=None)
    close = dbars[-1].get("c")
    pull = (hi10 - close) / hi10 * 100 if hi10 and close is not None else None
    up_gaps = dn_gaps = 0
    min_gap_pct = (0.3 * atr14) if atr14 else 1.0
    for i in range(max(1, len(dbars) - 20), len(dbars)):
        prev, cur = dbars[i - 1], dbars[i]
        pc = prev.get("c")
        if not pc or prev.get("h") is None or prev.get("l") is None or cur.get("h") is None or cur.get("l") is None:
            continue
        if cur["l"] > prev["h"] and (cur["l"] - prev["h"]) / pc * 100 >= min_gap_pct:
            up_gaps += 1
        elif cur["h"] < prev["l"] and (prev["l"] - cur["h"]) / pc * 100 >= min_gap_pct:
            dn_gaps += 1
    # 客观位置分类（不属于买卖结论）；延伸用 dist_zg/ATR14>2.0 归一化，不套死阈值
    enum = cz.get("enum") or "—"
    pos = cz.get("pos_in_zs_pct")
    dist_zg = cz.get("dist_to_zg_pct")
    if enum == "above_zg" and dist_zg is not None and atr14 and dist_zg / atr14 > 2.0:
        state = "延伸(远离ZG)"
    elif enum == "above_zg":
        state = "刚脱离ZG"
    elif enum == "inside":
        state = "首次横盘/回踩中枢"
    elif enum == "below_zd":
        state = "跌破中枢转弱"
    else:
        state = enum
    if z:
        lock = "ZG%s/ZD%s" % ("锁" if z.get("zg_locked") else "未锁", "锁" if z.get("zd_locked") else "未锁")
        c1 = "[%s,%s](%s笔,%s,%s%%)" % (_fmt(z.get("zd")), _fmt(z.get("zg")),
                                        _fmt(z.get("lines"), "", 0), lock, _fmt(pos))
    else:
        c1 = "无活跃中枢"
    # 4h 分位：超过 ±300% 改用「距ZG几倍ATR」（窄中枢做分母失去意义）
    hpos = hcz.get("pos_in_zs_pct")
    if h.get("status") == "ok" and hpos is not None:
        if abs(hpos) > 300:
            hz = h.get("active_zs") or {}
            hbars = series.get("4h", {}).get("bars") or []
            hclose = hbars[-1].get("c") if hbars else None
            if hz.get("zg") is not None and hclose and atr14:
                c2 = "距ZG %+.1f×ATR" % ((hclose - hz["zg"]) / hclose * 100 / atr14)
            else:
                c2 = "爆表(>±300%)"
        else:
            c2 = _fmt(hpos, "%")
    else:
        c2 = "N/A"
    # 近有效买卖点（带关联中枢）：daily<=10根、4h 按约2根/交易日折算<=20根，取「最新」一条
    c3 = "无"
    recent = []
    for lv, max_bars, scale in (("daily", 10, 1.0), ("4h", 20, 0.5)):
        items = (tf.get(lv, {}).get("mmds") or {}).get("items") or []
        for m in items:
            ago = m.get("bars_ago")
            if ago is not None and ago <= max_bars:
                recent.append((ago * scale, ago, lv, m))
    recent.sort(key=lambda t: (t[0], 0 if t[2] == "daily" else 1))
    if recent:
        _, ago, lv, m = recent[0]
        tag = m.get("rule_tag", "").split(":")[-1]
        ref = m.get("ref_anchor")
        r0 = ref[0] if isinstance(ref, list) and ref and isinstance(ref[0], dict) else None
        ref_s = ("[%.1f,%.1f]" % (r0["zd"], r0["zg"])) if (r0 and r0.get("zd") is not None and r0.get("zg") is not None) else "—"
        c3 = "%s/%s/关联框%s/%s根前" % (lv, tag, ref_s, ago)
    c4 = _fmt(pull, "%")
    c5 = "上%d/下%d" % (up_gaps, dn_gaps)
    # 距最近可接位(ATR倍数)：带方向符号（above_zg 现价在 ZG 上方为正；below_zd 在 ZD 下方为负）
    c6 = "N/A"
    if atr14 and z and z.get("zd") is not None and z.get("zg") is not None and close:
        target = z["zg"] if enum == "above_zg" else z["zd"]
        c6 = "%+.1f×" % ((close - target) / close * 100 / atr14)
    c7 = state
    has12 = any(("1B" in str(m.get("rule_tag", "")) or "2B" in str(m.get("rule_tag", "")) or
                 "1buy" in str(m.get("rule_tag", "")) or "2buy" in str(m.get("rule_tag", "")))
                for _, _, _, m in recent)
    c8 = "近10日有1B/2B" if has12 else "无"
    cols8 = (c1, c2, c3, c4, c5, c6, c7, c8)
    if not with_struct:
        return cols8
    # 结构化 dict：第二/三层直接读数值字段，不解析 TXT；只放客观事实
    def _tf_st(lv):
        s = tf.get(lv) or {}
        az = s.get("active_zs") or {}
        cz2 = s.get("close_zone") or {}
        mmds = (s.get("mmds") or {}).get("items") or []
        bcs = (s.get("bcs") or {}).get("items") or []
        return {
            "status": s.get("status"),
            "close": (series.get(lv, {}).get("bars") or [{}])[-1].get("c") if series.get(lv, {}).get("bars") else None,
            "zs": {"zd": az.get("zd"), "zg": az.get("zg"), "zg_locked": az.get("zg_locked"),
                   "zd_locked": az.get("zd_locked"), "done": az.get("done")} if az else None,
            "cz": {"enum": cz2.get("enum"), "pos_in_zs_pct": cz2.get("pos_in_zs_pct"),
                   "dist_to_zg_pct": cz2.get("dist_to_zg_pct")},
            "mmd0": [{"tag": m.get("rule_tag"), "price": m.get("price"), "bars_ago": m.get("bars_ago")}
                     for m in mmds if m.get("bars_ago") == 0],
            "bc0": [{"tag": m.get("rule_tag"), "bars_ago": m.get("bars_ago")}
                    for m in bcs if m.get("bars_ago") == 0],
        }
    struct = {
        "symbol": "US." + sym,
        "has_k": {lv: lv in series for lv in ("daily", "4h", "60m")},
        "state": state,
        "near_atr": (round((close - (z["zg"] if enum == "above_zg" else z["zd"])) / close * 100 / atr14, 2)
                     if atr14 and z and z.get("zd") is not None and z.get("zg") is not None and close else None),
        "gap": {"up": up_gaps, "down": dn_gaps},
        "pull": round(pull, 2) if pull is not None else None,
        "tf": {lv: _tf_st(lv) for lv in ("daily", "4h", "60m")},
    }
    return cols8, struct


def _c_row(sym, rs_idx, sym2themes, imp, terms, micro_zh, perf20_med_by_concept=None, probe=None):
    """模块 C 候选池字段生成，返回字段名→值的 dict，按表头顺序取避免错列。
    probe 可外部传入复用（避免与快照5重复算缠论）。多概念取业务权重最高者为主语。"""
    r = rs_idx.get(sym) or {}
    g = lambda n: r.get(n)
    th = sym2themes.get(sym) or []
    if th:
        primary = max(th, key=lambda x: x.get("weight") or 0)
        tag_zh = _zh(primary.get("tag"), terms, "tag")
        micro_zh_s = _zh(primary.get("micro"), terms, "micro", micro_zh)
        con_key = primary.get("micro") or primary.get("tag")
    else:
        tag_zh, micro_zh_s, con_key = "—", "—", None
    con_med = (perf20_med_by_concept or {}).get(con_key)
    p20 = g("perf_month")
    rel = _fmt(None if p20 is None or con_med is None else p20 - con_med, "%")
    atr = g("se_atr14_pct")
    c1, c2, c3, c4, c5, c6, c7, c8 = probe if probe is not None else _chanlun_probe(sym, imp, atr)
    return {
        "symbol": sym,
        "theme": "%s / %s" % (tag_zh, micro_zh_s),
        "group": _zh(g("ibd_industry_group"), terms, "group"),
        "rs": "%s/%s/%s/%s" % (_fmt(g("rs_rating"), "", 0), _fmt(g("rs_rating_1m"), "", 0),
                               _fmt(g("rs_rating_3m"), "", 0), _fmt(g("rs_rating_12m"), "", 0)),
        "p5_20": "%s / %s" % (_fmt(g("perf_week"), "%"), _fmt(p20, "%")),
        "rel": rel,
        "hi": _fmt(g("week_52_high_distance")),
        "ma": _fmt(g("ema_50_distance")),  # 距MA200% 无数据源，已隐藏整列
        "atr": _fmt(atr),
        "cap_adv": "%s / %s" % (_fmt((g("market_cap_usd") or 0) / 1e8), _fmt((g("adv_usd") or 0) / 1e6)),
        "zs": c1, "h4": c2, "pull": c4, "gap": c5, "mmd": c3,
        "near_atr": c6, "state": c7, "b12": c8,
    }


POOL_FIELDS = ["symbol", "track", "tags", "theme", "group", "rs", "p5_20", "rel", "hi", "ma", "atr",
               "cap_adv", "zs", "h4", "pull", "gap", "mmd", "near_atr", "state", "b12"]
POOL_HDR = ("| symbol | 入池轨道 | 标签 | 所属tag/micro | 行业组 | RS(综/1m/3m/12m) | 5d/20d% | "
            "相对概念中位数差20d% | 距52w高% | 距MA50% | ATR14% | 市值(亿$)/日均额(百万$) | "
            "daily中枢[ZD,ZG](笔数,锁,分位%) | 4h分位%/距ZG倍数 | 近10日最高回撤% | 近20日大缺口(上/下,≥0.3×ATR) | "
            "近有效买卖点[周期/类型/关联框,最新] | 距最近可接位(±ATR倍数) | 当前状态 | 近10日1B/2B |")
POOL_SEP = "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"


def _emit_fields(records, fields, hdr, sep):
    out = [hdr, sep]
    for rec in records:
        out.append("| " + " | ".join(rec[f] for f in fields) + " |")
    return out


AI_EXEC_PROMPT = """## AI 执行词（解读本份粗筛包的固定顺序）

请严格按「① 大盘开关 → ② 真假概念主线 → ③ 大赢家候选池（模块 C + 5 项快照 + 今日进出）」顺序解读本份粗筛包。只用包内客观数字，缺项直接写 N/A，禁止自行补编综合分、历史回测胜率或未下发指标。

1. 【大盘开关判定】（读模块 A1/A2）
   - 先核查宽度与指数是否共振或背驰（对比 SPY/QQQ/IWM 价格高低与 T2108、>MA200%、net4_diff、NH/NL、r5/r10 变化，注意半日市或低 RVOL 噪声）；
   - 简述 SPY/QQQ/IWM 在周线/日线/4h 已锁死 [ZD, ZG] 处的相对位置与笔路径；
   - 按客观规则明确三选一：【休眠档】/【仅开主门（常态）】/【主门 + 副门全开】，写明依据数字。

2. 【主线与真假概念识别】（读模块 B1/B2/B3）
   - 重点基于 tag/micro 概念表并结合 15 日热力表，严格区分三类：
     a) 真概念共振（剔除Top2后20d均涨 > 0、跑赢SPY占比 ≥ 55%、B3 多日净正）；
     b) 假概念/单票拖走（总体看似强但剔除Top2转负，或跑赢占比 < 40%）；
     c) 弱势/减速方向（>MA50% 低；RRG 落在 Lagging/Weakening 左下，此项仅 B2 行业组级有 RRG，B1 概念级无）。
   - 输出 2–4 条真主线及其代表股；传统行业组 B2 仅作交叉印证。

3. 【大赢家候选池与深挖名单】（读模块 C：第一层候选池 + 5 项快照）
   - 模块 C 是三层框架的第一层「不漏赢家」宽池（50–100 只）：判据是有没有可能成为今年的大赢家，不是现在能不能买；四轨 OR 入池 + 进严出宽滞回，每日只报新进/退出。先看顶部 5 项快照（入池轨道人数与重叠、行业与概念集中度含生物医药占比、分布分位、本地 K 线覆盖率、缠论状态分布）判断名单构成是否健康，再看「今日新进/退出」这唯一的增量。
   - 【马上导完整缠论卡 + K线图（Top 3–5 只）】：从候选池里挑，标准是：归属真概念（或注明“孤狼独涨”）、近10日最高回撤 ≤ 10%–15%（或 ≤ 2×ATR14；这是距 10 日最高点的回撤，不是前涨段回吐）或首次横盘/回踩中枢、未出现向下大缺口砸回、非中轴噪点/九笔升级混沌期；其中「前涨笔回吐 ≤ 45%–50%」留到深挖完整缠论卡时再衡量，不在本步套用；并简述 3–5 只典型淘汰股原因（如“看似低乖离实为大阴线刚跌回”、“虽 RS 98 但距 MA50 +35% 延伸”、“事件脉冲票单列”）。
   - 【跟踪与提醒（第二/三层，节奏另定）】：候选池只列客观事实、不下买卖结论；谁开始加速/谁结构走坏、以及二买/三买/突破确认的当天提醒与失效线，按另行确定的每日/每周节奏执行，不写进本包。"""


def _rs_snapshots(n_days=2):
    """读最近 n_days 个 rs-history 快照，返回 [(日期, {symbol: {字段}})]。
    用于候选池「进严出宽」滞回判定（昨日池 vs 今日池，各自用当日快照算顶端概念，不用未来函数），只读已落盘数据、不编。"""
    files = sorted([p for p in glob.glob(os.path.join(ROOT, "l1-base", "data", "rs-history", "*.json"))
                    if not p.endswith(".meta.json")])[-n_days:]
    need = ("rs_rating", "rs_rating_1m", "rs_rating_3m", "rs_rating_12m",
            "market_cap_usd", "adv_usd", "se_atr14_pct",
            "perf_month", "ema_50_distance", "week_52_high_distance")
    out = []
    for p in files:
        d = _load(p)
        if not d:
            continue
        cols = d.get("columns") or []
        idx = {c: i for i, c in enumerate(cols)}
        snap = {}
        for r in d.get("rows") or []:
            sym = r[idx["symbol"]]
            snap[sym] = {"symbol": sym, **{k: r[idx[k]] for k in need}}
        out.append((os.path.basename(p)[:-5], snap))
    return out


def _top_concepts(sym_maps, rs_idx, spy20, theme_daily=None, asof=None, min_n=5):
    """顶端概念门禁 = 执行词 §2 真概念判据（剔除Top2均涨>0、跑赢SPY≥55%、B3 净正天数占比≥0.5）
    + 顶端门槛（>MA50%≥60%、RS中位≥90），按判据取全量概念（不按活跃度 Top-N 截断）。
    与 B1 排序共用 _b3_posrate / _concept_strength 的同一套强度口径；传入当日 rs_idx 与截至 asof 的 B3，
    供今/昨两日各自独立计算，杜绝未来函数。"""
    out = set()
    for sym_map in sym_maps:
        for name, syms in sym_map.items():
            m = _concept_metrics(syms, rs_idx, spy20)
            if not m or m["n"] < min_n or (m["p20_ex2"] or -1) <= 0 or (m["p20_win"] or 0) < 55 \
                    or (m["ma50pct"] or 0) < 60 or (m["rs_med"] or 0) < 90:
                continue
            posrate = _b3_posrate(theme_daily, name, 15, asof)
            if posrate is None or posrate < 0.5:
                continue
            out.add(name)
    return out


def _winner_tracks(idx, sym2themes, top_concepts):
    """第一层大赢家候选池四轨判定（OR 入池，任一命中即进）：返回 {sym: [轨道标签]}。
    A RS加速 / B 概念簇顶端共振 / C 深洗二波 / D 小盘黑马；E 业绩加速暂无数据源。
    流动性底线：市值≥5亿 & 日均额≥$10M（同口径，证伪对比也用这条）。"""
    g = lambda s, k: (idx.get(s) or {}).get(k)
    liq = lambda s: (g(s, "market_cap_usd") or 0) >= 5e8 and (g(s, "adv_usd") or 0) >= 1e7
    big = lambda s: (g(s, "market_cap_usd") or 0) >= 2e9 and (g(s, "adv_usd") or 0) >= 3e7 and (g(s, "se_atr14_pct") or 0) >= 1.5
    syms = [s for s, r in idx.items() if r.get("rs_rating") is not None and liq(s)]
    tracks = defaultdict(list)
    for s in syms:
        rs, rs1, rs3, rs12 = (g(s, "rs_rating"), g(s, "rs_rating_1m"),
                              g(s, "rs_rating_3m"), g(s, "rs_rating_12m"))
        if big(s) and (rs or 0) >= 98:
            tracks[s].append("A")  # 大中盘加速领涨
        if (rs or 0) >= 92 and (rs3 or 0) >= 80:
            th = sym2themes.get(s) or []
            if any((t.get("tag") in top_concepts or t.get("micro") in top_concepts) for t in th):
                tracks[s].append("B")
        if (rs12 or 0) >= 92 and (rs1 or 0) >= 80 and (rs3 or 0) <= 60:
            tracks[s].append("C")
        if not big(s) and (rs or 0) >= 98 and (rs3 or 0) >= 92:
            tracks[s].append("D")  # 小盘黑马，与 A 互斥（A 限 big）
    return tracks


def main(argv=None):
    ap = argparse.ArgumentParser(description="大盘环境三层粗筛包 v1.0+v1.1 → output/context/background.txt")
    ap.add_argument("--for-prompt", action="store_true", help="剥掉末尾溯源说明")
    args = ap.parse_args(argv)
    mh = _load(_latest(os.path.join(ROOT, "l1-base", "data", "market-health")))
    br = _load(_latest(os.path.join(ROOT, "l1-base", "data", "market-breadth")))
    days = _contribs()
    groups = _load(os.path.join(EXT, "groups.json"))
    members_doc = _load(MEMBERS_PATH)
    members = members_doc.get("members", {}) if members_doc else {}
    terms = _load_terms()
    micro_zh = _load(MICRO_ZH_PATH) or {}
    rrg = _load(os.path.join(EXT, "rrg.json"))
    rs_files = [p for p in sorted(glob.glob(os.path.join(ROOT, "l1-base", "data", "rs-history", "*.json")))
                if not p.endswith(".meta.json")]
    rs_doc = _load(rs_files[-1] if rs_files else None)
    rs_asof = (rs_doc or {}).get("as_of_date") or "—"
    rs_rows = (rs_doc or {}).get("rows") or []
    rs_columns = (rs_doc or {}).get("columns") or []
    rs_idx = _rs_index(rs_rows, rs_columns)
    sym2themes, tag2syms, micro2syms = _theme_map(members)
    imp = _l2_imports()

    # 统一股票池：普通股过滤（剔 ETF/ETN/SPAC/权证 — 用可评分池近似，实测标口径）
    # rs_rating 非空即对方 scannable 池；perf_month 为 20d 涨幅
    pool = [r for r in rs_idx.values() if r.get("rs_rating") is not None]
    # SPY 近20日涨幅基准（本地日线）；末日与 rs_asof 不对齐时如实标缺口，不混算
    spy_doc = _load(os.path.join(ROOT, "l1-base", "data", "kline", "daily", "US.SPY.json"))
    spy_bars = [b for b in (spy_doc or {}).get("bars", []) if b.get("close") is not None]
    spy_cl = [b["close"] for b in spy_bars]
    spy20 = (spy_cl[-1] / spy_cl[-21] - 1) * 100 if len(spy_cl) >= 21 else None
    spy_last = _date_key(spy_bars[-1].get("date")) if spy_bars else "—"
    spy_align = "" if spy_last == rs_asof else "（spy20 基准 SPY 末日 %s ≠ RS %s，口径差一天）" % (spy_last, rs_asof)

    L = []
    L.append("# 大盘环境三层粗筛包 v1.0+v1.1（脚本生成，AI 读这一份出结论）")
    L.append("")
    L.append("> 只列客观事实，**不下买卖结论、不贴黑盒状态词与策略指令**。按「大盘定仓 → 概念/行业主线 → 个股双联表」三层顺序读；判断按 `agents/技术分析师.md` §3.4。")
    L.append("")
    L.append(AI_EXEC_PROMPT)
    L.append("")
    mh_date = (mh or {}).get("date") or "—"
    br_date = (br or {}).get("current", {}).get("date") or "—"
    g_date = (groups or {}).get("rs_as_of_date") or "—"
    bd_end = days[-1][0] if days else "—"
    L.append("> **数据日（不混算）**：A1/A2/A3/C 至 `%s`（market-health %s / 宽度 %s / RS %s，RS 可评分池 %d 只）；概念逐日净贡献(B1/B2/B3)截止 `%s`、行业组源 `%s`。缺数据列标 N/A，不填 0、不编。"
             % (rs_asof, mh_date, br_date, rs_asof, len(pool), bd_end, g_date))
    L.append("")

    # ============ 模块 A ============
    L.append("## 模块 A：大盘事实与宽基缠论（定总仓位与环境背景）")
    L.append("")
    L.append("### A1. 近 40 交易日日度原值序列")
    L.append("")
    L.append("> `net4_diff`=涨4%−跌4%家数；`A/D净家数`=advancing−declining；`SPY距MA50/MA200%` 由日线滚动算 **SMA50/SMA200**（B/C 的 `距MA50%` 是 RS 快照 `ema_50_distance`=EMA50，口径不同）；`days_since_ftd`=距 FTD 自然日（非派发日数），`event` 触发日标 `FTD*`、FTD 有效期内后续日标 `FTD有效`。**缺、留 N/A**：`SPY_RVOL`、`RSP_pct`、`US10Y_Δbps`、`half_day/CPI/FOMC`；VIX 仅约 10 天有。")
    L.append("")
    seq = _daily_sequence(br, 40)
    L.extend(seq if seq else ["- 无数据"])
    L.append("")
    L.append("### A2. 宽基简版缠论卡（SPY / QQQ / IWM，周线 / 日线 / 4h）")
    L.append("")
    L.extend(_index_chanlun_cards())
    L.append("")
    L.append("### A3. 大盘客观快照（派发日 / VIX / FTD 成色）")
    L.append("")
    if mh:
        q = mh.get("ftd_quality") or {}
        L.append("- 派发日 %s；VIX %s；跟随日 %s（%s）；近 40 日 SPY 距 MA50/MA200%% 见 A1。"
                 % (mh.get("distribution_day_count"), _fmt(mh.get("vix")),
                    mh.get("follow_through_date") or "无", "FTD" if mh.get("follow_through_day") else "非FTD"))
        if q:
            share = q.get("near_high_share")
            L.append("- FTD 成色：涨4%% %s 只、靠近高点 %s 只（%s）；新进趋势模板 %s（%s/%s 天）"
                     % (q.get("stocks_up_4pct"), q.get("up_4pct_near_high_count"),
                        ("%.1f%%" % (share * 100)) if share is not None else "—",
                        q.get("new_template_entries"), q.get("template_entry_sessions"), q.get("template_window_sessions")))
    else:
        L.append("- 大盘健康无数据")
    L.append("")

    # ============ 模块 B ============
    L.append("## 模块 B：概念主题 + 行业组集体行为")
    L.append("")
    L.append("> 净贡献三段为互不重叠的 **近3日/第4-10日/第11-20日**（contributors 组口径）；`20d涨幅` 用 rs-history `perf_month`（≈20 交易日）；`剔除Top2后20d均涨`、`20d跑赢SPY占比`（基准 SPY20d=%s%%）由 RS 快照按成分真算。**概念级无 RRG 象限**（RRG 仅行业组级，概念标 N/A）。%s"
             % (_fmt(spy20, "", 1), spy_align))
    L.append("")
    tag_daily = _theme_daily_stats(members, "tag") if members else []
    micro_daily = _theme_daily_stats(members, "name") if members else []
    L.append("### B1. 概念 / 微主题簇表（tag + micro，n≥5，各 Top 12；按真概念强度分排序）")
    L.append("")
    L.append("> 排序分 = (跑赢SPY占比 + B3近15日净正天数占比×100 + RS中位数)/3，与执行词 §2 判真概念同口径、与 n 无关（不按绝对净家数，避免大组霸榜）；小样本凭成色上位，门槛仍为 n≥5。")
    L.append("")
    b1_tag, tag_top = _concept_table("tag", members, days, rs_idx, spy20, rrg, terms, micro_zh,
                                     min_n=5, top=12, theme_daily=tag_daily)
    b1_micro, micro_top = _concept_table("micro", members, days, rs_idx, spy20, rrg, terms, micro_zh,
                                         min_n=5, top=12, theme_daily=micro_daily)
    L.extend(b1_tag)
    L.append("")
    L.extend(b1_micro)
    L.append("")
    L.append("### B2. 传统行业组表（n≥8，Top 12）")
    L.append("")
    b2, _ = _concept_table("group", members, days, rs_idx, spy20, rrg, terms, micro_zh,
                           min_n=8, top=12, group_contrib=days)
    L.extend(b2)
    L.append("")
    L.append("### B3. 活跃概念 15 日逐日净贡献热力表（B1 前 10，tag 口径）")
    L.append("")
    L.extend(_concept_heatmap([n for n, _ in tag_top], tag_daily, 15))
    L.append("")

    # 概念20d中位数映射（供 C 列「相对概念中位数差20d%」）：对全部 tag/micro 概念真算，不只 B1 top
    concept_p20_med = {}
    for sym_map in (tag2syms, micro2syms):
        for name, syms in sym_map.items():
            m = _concept_metrics(syms, rs_idx, spy20)
            if m and m["p20_med"] is not None:
                concept_p20_med[name] = m["p20_med"]

    # ============ 模块 C：第一层大赢家候选池（不漏赢家宽池）============
    import statistics as _st
    from collections import Counter as _Counter
    L.append("## 模块 C：大赢家候选池（三层框架第一层 · 不漏赢家）")
    L.append("")
    L.append("> 判据是有没有可能成为今年的大赢家，不是现在能不能买；宽池 50–100 只，四轨 OR 入池（任一命中即进）+ 进严出宽滞回，每日只报新进/退出这唯一增量。股票池：rs-history 可评分池（普通股近似，未单独剔 ETF/ETN/SPAC/权证，见口径），流动性底线 市值≥5亿 & 日均额≥$10M；`perf_week/perf_month` 为 5d/20d 涨幅。末段缠论初筛联表自 `facts_card`（仅本地有 K 线者真算，其余 `N/A(无本地K线)`）。第二/三层（结构跟踪、好位置提醒）节奏另定，本包只出客观事实、不下买卖结论。")
    L.append("")
    G = lambda r, n: (r or {}).get(n)

    # 今/昨两日各自用当日快照独立算顶端概念（杜绝未来函数）：真概念判据 + RS中位≥90 + B3 净正天数占比≥0.5
    snaps = _rs_snapshots(2)
    prev_date, prev_snap = snaps[-2] if len(snaps) >= 2 else (None, {})
    def _top_of(idx, asof):
        return (_top_concepts((tag2syms,), idx, spy20, tag_daily, asof)
                | _top_concepts((micro2syms,), idx, spy20, micro_daily, asof))
    top_concepts_t = _top_of(rs_idx, rs_asof)
    top_concepts_y = _top_of(prev_snap, prev_date) if prev_snap else top_concepts_t
    tracks_t = _winner_tracks(rs_idx, sym2themes, top_concepts_t)
    tracks_y = _winner_tracks(prev_snap, sym2themes, top_concepts_y)
    U_t, U_y = set(tracks_t), set(tracks_y)
    # 进严出宽滞回：进=今日任一轨道命中；出=跌破流动性底线，且非「常规 RS≥80 或 3mRS≥70」、也非「深洗 12mRS≥85 且 1mRS≥70」
    # 深洗二波 C 轨本身 3mRS≤60，必须用深洗线单独保护，否则 C 轨天天大进大出
    liq_t = lambda s: (G(rs_idx.get(s), "market_cap_usd") or 0) >= 5e8 and (G(rs_idx.get(s), "adv_usd") or 0) >= 1e7
    def _stay(s):
        if not liq_t(s):
            return False
        r = rs_idx.get(s) or {}
        rs, rs1, rs3, rs12 = (r.get("rs_rating") or 0, r.get("rs_rating_1m") or 0,
                              r.get("rs_rating_3m") or 0, r.get("rs_rating_12m") or 0)
        return (rs >= 80 or rs3 >= 70) or (rs12 >= 85 and rs1 >= 70)
    keep = {s for s in U_y if _stay(s)}
    pool_set = U_t | keep
    pool_syms = sorted(pool_set)
    new_in, dropped = sorted(U_t - U_y), sorted(U_y - pool_set)
    stayed_hit, only_keep = sorted(U_t & U_y), sorted(keep - U_t)

    L.append("### 轨道定义（四轨 OR 入池，E 业绩加速暂无数据源）")
    L.append("")
    L.append("> A 大中盘加速领涨(big & RS≥98) | B 概念簇顶端共振(顶端 tag/micro：真概念 & RS中位≥90，且个股 RS≥92 & 3月RS≥80) | C 深洗二波(12月RS≥92 & 1月RS≥80 & 3月RS≤60，接住 MU/SNDK/BE/AMD/DELL 主升后深洗拐二波) | D 小盘黑马(NOT 大中盘门槛 & RS≥98 & 3月RS≥92，与 A 互斥、消除 $10M/$30M 断档) | E 业绩加速 **N/A（无财报数据源，留字段位待接通后作独立加分轨，不做硬 AND）**。")
    L.append("")

    # 快照 1：入池轨道人数与重叠（账面自洽：昨日池=持续命中+仅滞回留存+退出；今日池=持续命中+仅滞回留存+新进）
    L.append("### 快照1 · 入池轨道人数与重叠")
    L.append("")
    for code, name in (("A", "A 大中盘加速"), ("B", "B 概念簇顶端共振"), ("C", "C 深洗二波"), ("D", "D 小盘黑马")):
        L.append("- %s：%d" % (name, sum(1 for t in tracks_t.values() if code in t)))
    L.append("- E 业绩加速：0（暂无数据源，N/A）")
    L.append("- 今日轨道命中并集 %d（重叠扣减 %d）；昨日池 %d = 持续命中 %d + 仅滞回留存 %d + 今日退出 %d；今日池 %d = 持续命中 %d + 仅滞回留存 %d + 今日新进 %d"
             % (len(U_t), sum(len(t) for t in tracks_t.values()) - len(U_t), len(U_y),
                len(stayed_hit), len(only_keep), len(dropped), len(pool_syms),
                len(stayed_hit), len(only_keep), len(new_in)))
    L.append("- **今日新进**：%s" % (", ".join(new_in) if new_in else "无"))
    L.append("- **今日退出**：%s" % (", ".join(dropped) if dropped else "无"))
    L.append("")

    # 标签：生物医药用全部 tag/micro + 行业组兜底（AVZO 概念为空但行业组 Medical-Biomed/Biotech 也算）；
    # 事件拉升与深跌偏离拆成两个独立标签，不与趋势共振股混算
    BIO = ("biotech", "pharma", "drug", "oncolog", "therapeut", "clinical", "genom", "biomed")
    def themes_of(s):
        th = sym2themes.get(s) or []
        # 大票挂多概念时取权重最高的一条（JSON 顺序不保证主线在前）；无概念则回退行业组
        primary = max(th, key=lambda x: x.get("weight") or 0) if th else None
        return (primary.get("tag"), primary.get("micro")) if primary else ("—", "—")
    def is_bio(s):
        th = sym2themes.get(s) or []
        txt = " ".join(str(x.get("tag") or "") + " " + str(x.get("micro") or "") for x in th)
        txt += " " + str(G(rs_idx.get(s), "ibd_industry_group") or "")
        return any(k in txt.lower() for k in BIO)
    bio = {s for s in pool_syms if is_bio(s)}
    surge = lambda s: (G(rs_idx.get(s), "perf_month") or 0) > 100
    deep = lambda s: (G(rs_idx.get(s), "ema_50_distance") or 0) < -15
    ev = [s for s in pool_syms if surge(s) or deep(s)]

    # 快照 2：集中度 Top10 + 生物医药/事件拉升/深跌偏离占比
    L.append("### 快照2 · 行业与 tag/micro 集中度 Top10（单列生物科技/医药占比）")
    L.append("")
    grp = _Counter(G(rs_idx.get(s), "ibd_industry_group") or "—" for s in pool_syms)
    tagc = _Counter(themes_of(s)[0] for s in pool_syms)
    L.append("- 行业组 Top10：%s" % ", ".join("%s %d" % (k, v) for k, v in grp.most_common(10)))
    L.append("- tag Top10：%s" % ", ".join("%s %d" % (k, v) for k, v in tagc.most_common(10)))
    L.append("- 生物科技/医药（tag/micro 或行业组含 biotech/pharma/drug/oncolog/therapeut/clinical/genom/biomed）：%d/%d = %.1f%%"
             % (len(bio), len(pool_syms), 100 * len(bio) / max(1, len(pool_syms))))
    L.append("- 事件拉升(|20d%%|>100%%)：%d 只（%s）；深跌偏离(距MA50<-15%%)：%d 只（%s）"
             % (sum(1 for s in pool_syms if surge(s)), ", ".join(s for s in pool_syms if surge(s)) or "无",
                sum(1 for s in pool_syms if deep(s)), ", ".join(s for s in pool_syms if deep(s)) or "无"))
    L.append("")

    # 快照 3：分布速览（中位数 [P25,P75]）
    L.append("### 快照3 · 分布速览（中位数 [P25,P75]）")
    L.append("")
    def _dist(k, scale=1):
        v = sorted((G(rs_idx.get(s), k) / scale) for s in pool_syms if G(rs_idx.get(s), k) is not None)
        return "%.1f [%.1f, %.1f]" % (_st.median(v), v[len(v) // 4], v[3 * len(v) // 4]) if v else "N/A"
    L.append("- 距MA50%%：%s" % _dist("ema_50_distance"))
    L.append("- ATR14%%：%s" % _dist("se_atr14_pct"))
    L.append("- 市值(亿$)：%s" % _dist("market_cap_usd", 1e8))
    L.append("- 日均额(百万$)：%s" % _dist("adv_usd", 1e6))
    L.append("- 20d%%>100%% 极端事件票：%d 只" % sum(1 for s in pool_syms if surge(s)))
    L.append("")

    # 快照 4：本地 K 线覆盖率
    kdir = os.path.join(ROOT, "l1-base", "data", "kline")
    has_k = lambda s, lv: os.path.exists(os.path.join(kdir, lv, "US." + s + ".json"))
    L.append("### 快照4 · 本地 K 线覆盖率（第二层盯结构的前置）")
    L.append("")
    for lv in ("daily", "4h", "60m"):
        n = sum(1 for s in pool_syms if has_k(s, lv))
        L.append("- %s：%d/%d = %.1f%%" % (lv, n, len(pool_syms), 100 * n / max(1, len(pool_syms))))
    full3 = sum(1 for s in pool_syms if all(has_k(s, lv) for lv in ("daily", "4h", "60m")))
    L.append("- 三周期齐全：%d/%d = %.1f%%" % (full3, len(pool_syms), 100 * full3 / max(1, len(pool_syms))))
    L.append("")

    # _chanlun_probe 缓存一次（含结构化 dict），快照5、候选池 TXT 与 winner_pool.json 共用，避免双重计算
    probe_cache = {s: _chanlun_probe(s, imp, G(rs_idx.get(s), "se_atr14_pct"), with_struct=True)
                   for s in pool_syms}
    # 快照 5：缠论状态分布（本地有日线者真算，其余按轨道/乖离归类）
    L.append("### 快照5 · 缠论状态分布（本地有日线者真算，其余按轨道/乖离归类）")
    L.append("")
    sc = _Counter()
    for s in pool_syms:
        if has_k(s, "daily") and imp is not None:
            st = probe_cache[s][0][6]
            sc[st if st and st != "—" else "其他"] += 1
        elif "C" in tracks_t.get(s, []) or deep(s):
            sc["深洗(无本地K线,轨道判定)"] += 1
        else:
            sc["无本地K线(未分类)"] += 1
    for k, v in sc.most_common():
        L.append("- %s：%d" % (k, v))
    L.append("")

    # 候选池全名单
    L.append("### 候选池全名单（%d 只）" % len(pool_syms))
    L.append("")
    pool_records = []
    for s in pool_syms:
        rec = _c_row(s, rs_idx, sym2themes, imp, terms, micro_zh, concept_p20_med, probe=probe_cache[s][0])
        rec["track"] = "+".join(tracks_t[s]) if s in tracks_t else "留存"
        lbl = []
        if s in bio:
            lbl.append("生物医药")
        if surge(s):
            lbl.append("⚠事件拉升")
        if deep(s):
            lbl.append("深跌偏离")
        rec["tags"] = ",".join(lbl) if lbl else "—"
        pool_records.append(rec)
    L.extend(_emit_fields(pool_records, POOL_FIELDS, POOL_HDR, POOL_SEP) if pool_records else ["- 无命中"])
    L.append("")

    s_end = len(L)
    if not args.for_prompt:
        L.append("## 溯源说明（疑问先看这里，不用翻代码）")
        L.append("")
        L.append("- 思想与公式：`docs/参考-stock-screener交易体系.md` / `docs/参考-stock-screener完整算法.md`；三层工作流与红蓝对抗：`agents/技术分析师.md` §3.4；方案 `docs/plan/PLAN-36-2026-12-27-大盘环境三层粗筛包.md`。")
        L.append("- 抓数与落盘：`agents/数据层守护者.md` §四、§五；踩坑：`rules/教训.md`。")
        L.append("")

    lines = L[:s_end] if args.for_prompt else L
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="") as fh:
        fh.write("\n".join(lines))
    print("写入 %s（%d 行，v1.0+v1.1）；缺数据项已标 N/A" % (OUT, len(lines))
          + ("；--for-prompt 已剥溯源说明" if args.for_prompt else ""))

    # 结构化候选池 list：与 TXT 同源一次算、两份投影，第二/三层程序直接读，不解析 TXT
    pool_json = {
        "as_of": rs_asof,
        "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "count": len(pool_syms),
        "tracks": {c: sum(1 for t in tracks_t.values() if c in t) for c in "ABCD"},
        "new_in": new_in, "dropped": dropped, "only_keep": only_keep,
        "market": {"above_ma200_pct": (br or {}).get("current", {}).get("above_sma200_pct"),
                   "distribution_days": (mh or {}).get("distribution_day_count"),
                   "vix": (mh or {}).get("vix"),
                   "follow_through_date": (mh or {}).get("follow_through_date")},
        "stocks": [],
    }
    for s in pool_syms:
        r = rs_idx.get(s) or {}
        _, struct = probe_cache[s]
        th = sym2themes.get(s) or []
        primary = max(th, key=lambda x: x.get("weight") or 0) if th else {}
        pool_json["stocks"].append({
            "symbol": "US." + s,
            "track": tracks_t[s] if s in tracks_t else ["留存"],
            "tags": [x for x in (["生物医药"] if s in bio else []) +
                     (["⚠事件拉升"] if surge(s) else []) + (["深跌偏离"] if deep(s) else [])],
            "theme": primary.get("tag"), "micro": primary.get("micro"),
            "group": r.get("ibd_industry_group"),
            "rs": {"all": r.get("rs_rating"), "1m": r.get("rs_rating_1m"),
                   "3m": r.get("rs_rating_3m"), "12m": r.get("rs_rating_12m")},
            "ma50": r.get("ema_50_distance"), "atr14": r.get("se_atr14_pct"),
            "cap": r.get("market_cap_usd"), "adv": r.get("adv_usd"), "p20": r.get("perf_month"),
            "has_k": {lv: has_k(s, lv) for lv in ("daily", "4h", "60m")},
            "chanlun": struct,
        })
    POOL_JSON = os.path.join(os.path.dirname(OUT), "winner_pool.json")
    with open(POOL_JSON, "w", encoding="utf-8", newline="") as fh:
        json.dump(pool_json, fh, ensure_ascii=False, indent=1)
    print("写入 %s（%d 只，结构化候选池 list）" % (POOL_JSON, len(pool_syms)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
