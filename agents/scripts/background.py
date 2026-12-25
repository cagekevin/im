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
import glob
import json
import os
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CONTRIB_DIR = os.path.join(ROOT, "l1-base", "data", "context", "breadth_contrib")
EXT = os.path.join(ROOT, "l1-base", "data", "context")
OUT = os.path.join(ROOT, "output", "context", "background.txt")
GROUPS_DETAIL = os.path.join(ROOT, "output", "context", "groups_detail.txt")
ENTER_STREAK = 3  # 连正进榜门槛（连正热度，非「持续」）
BOARD_LBL_ENTER = f"连正{ENTER_STREAK}天"
BOARD_LBL_MORE = f"连正≥{ENTER_STREAK + 1}天"
COT_FOCUS = ("sp-500", "nasdaq-100", "russell-2000", "vix", "ust-10y",
             "gold", "bitcoin", "wti-crude", "usd-index", "japanese-yen")
STRONG_RS_MIN = 70
STRONG_N_MIN = 8
RS_WEAK_MAX = 40  # §5 摘要「RS<40」的拖累组分界
# 「持续」唯一判据：每段合计净>0 且 净正天数占比≥PERSIST_NUM/PERSIST_DEN。
# 整数比是唯一真相源，PERSIST_FRAC 由它派生，避免 0.6 与 pos*5>=n*3 两处漂移。
PERSIST_NUM, PERSIST_DEN = 3, 5
PERSIST_FRAC = PERSIST_NUM / PERSIST_DEN
# 非重叠三段累计终点（升序 days，最新在末尾）：W1=近3天、W2=第4~10天、W3=第11~20天。
# 切片边界与长度全从这唯一序列派生，_board 的回溯窗口也取末项。
SEG_BOUNDS = (3, 10, 20)
SEG_DESC = "/".join(f"W{i+1}(近{hi}天)" if i == 0 else f"W{i+1}(第{lo+1}~{hi}天)"
                    for i, (lo, hi) in enumerate(zip((0,) + SEG_BOUNDS[:-1], SEG_BOUNDS)))

# 数据更新频率（出处：交易体系 §九/§八——COT 周度滞后一周、因子约滞后两个月；其余为对方盘后日更）
FREQ = {
    "大盘健康": "日更", "宽度": "日更", "宽度贡献明细": "日更（逐交易日）",
    "组排名": "日更", "RRG": "周度（tail 8周，current 为周起始）",
    "Scoreboard": "日更（逐交易日记账）", "因子": "因子约滞后两个月（Ken French）",
    "COT": "周度（CFTC 官方，滞后约一周）", "期权": "日更", "主题簇映射": "静态（几乎不变，asof 标在内）",
}


def _lag_text(data_date, base_date):
    """相对数据基准日的滞后天数，避免'新旧不分'。"""
    if not data_date or not base_date:
        return ""
    try:
        from datetime import date
        y, m, d = (int(x) for x in data_date[:10].split("-"))
        by, bm, bd = (int(x) for x in base_date[:10].split("-"))
        lag = (date(by, bm, bd) - date(y, m, d)).days
        return f"滞后 {lag} 天" if lag > 0 else "当日"
    except Exception:
        return ""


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
            if "up_4pct" in s:
                counts[g][0] += 1
            if "down_4pct" in s:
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


def _sgn(v):
    """名次变化带符号（+上升/-下降），缺失显式标 N/A。"""
    if v is None:
        return "N/A（无数据）"
    try:
        return f"{int(v):+d}"
    except (TypeError, ValueError):
        return str(v)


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


def _board_changes(days):
    """滚动一天：昨天=前 N-1 天算的连正热度表，今天=全 N 天。算新进/掉出/连正3天→连正4天。"""
    if len(days) < ENTER_STREAK + 1:
        return None
    def board_map(segment):
        return {g: st for g, _, st in _board(segment)}
    today = board_map(days)
    yest = board_map(days[:-1])
    new = sorted(set(today) - set(yest))
    out = sorted(set(yest) - set(today))
    to4 = sorted(g for g in set(today) & set(yest)
                 if yest[g] == BOARD_LBL_ENTER and today[g] == BOARD_LBL_MORE)
    return {"today": today, "yest": yest, "new": new, "out": out, "to4": to4}


def _cross_window(days, kind="group"):
    """「持续」交集：非重叠三段各自 is_persistent（合计净>0 且净正占比≥60%）的组取交集。
    与 §3.6 共用 is_persistent，单一判据不并存。"""
    per = {label: set(_seg_summary(seg, kind)["persistent"])
           for label, _, seg in _segments(days)}
    common = set.intersection(*per.values()) if per else set()
    return {"per": per, "common": sorted(common)}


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


def _zhlist(names, terms, kind=None):
    return ", ".join(_zh(n, terms, kind) for n in names)


def _spike_flags(groups):
    """升幅榜里蹿得快≠真强的标记：RS<70 或 RS≥80占比<30 或 n<8。只标事实。"""
    if not groups:
        return []
    mv = groups.get("payload", {}).get("movers", {}).get("gainers", [])
    out = []
    for x in mv:
        rs = x.get("avg_rs_rating") or 0
        n = x.get("num_stocks") or 0
        pct80 = x.get("pct_rs_above_80") or 0
        flags = []
        if rs < STRONG_RS_MIN:
            flags.append(f"RS{rs:.0f}<{STRONG_RS_MIN}")
        if n < STRONG_N_MIN:
            flags.append(f"n={n}<{STRONG_N_MIN}")
        if pct80 < 30:
            flags.append(f"RS80占比{pct80:.0f}%<30%")
        out.append({"group": x.get("industry_group"), "rank_1m": x.get("rank_change_1m"),
                    "flags": flags})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="大盘背景分析材料 → 一个 txt")
    ap.add_argument("--for-prompt", action="store_true",
                    help="剥掉 §9 溯源表（供打不开本地文档的网页端模型使用）")
    args = ap.parse_args(argv)
    manifest = _load(os.path.join(EXT, "_manifest.json")) or {}
    base_date = manifest.get("as_of_date")
    mh_path = _latest(os.path.join(ROOT, "l1-base", "data", "market-health"))
    br_path = _latest(os.path.join(ROOT, "l1-base", "data", "market-breadth"))
    mh = _load(mh_path)
    br = _load(br_path)
    days = _contribs()
    groups = _load(os.path.join(EXT, "groups.json"))
    members_doc = _load(MEMBERS_PATH)
    members = members_doc.get("members", {}) if members_doc else {}
    terms = _load_terms()
    micro_zh = _load(MICRO_ZH_PATH) or {}
    rrg = _load(os.path.join(EXT, "rrg.json"))
    score = _load(os.path.join(EXT, "scoreboard.json"))
    factor = _load(os.path.join(EXT, "factor.json"))
    cot = _load(os.path.join(EXT, "cot.json"))
    options = _load(os.path.join(EXT, "options.json"))

    L = []
    L.append("# 大盘背景分析材料（脚本生成，AI 读这一份出结论）")
    L.append("")
    L.append("> 只列事实与口径，**不下买卖结论**。判断按 `agents/技术分析师.md` §3.4。")
    L.append("> **先读承接、再看点火**：§1/§3/§3.5/§3.6/§5 是承接裁判层（趋势/结构/非重叠三段「持续」），§2/§4 点火项与 §5 升幅榜只作异动提示。每节标题带 `[池子 | 日期 | 口径]` 标签，不同池不同日不混算。")
    L.append(f"> **「持续」唯一口径**：非重叠三段 {SEG_DESC} 各自合计净>0 且净正天数占比≥{PERSIST_FRAC:.0%}；热点表「连正 N 天」是连贯度事实，不叫「持续」。")
    if not args.for_prompt:
        L.append("> **对任何数值有疑问，先看 §9 溯源表**——思想和公式在哪份文档、哪一节写清了，不用翻代码。")
    L.append("")

    # 数据日期与缺口：每类标数据日期 + 更新频率 + 相对基准滞后，杜绝新旧不分
    L.append("## 0. 数据日期与缺口（每类都标日期/频率/滞后，别把旧数据当新数据用）")
    L.append("")
    L.append(f"- **数据基准日**：{base_date or '—'}（manifest.as_of_date）；下面「滞后」都相对这一天算。")
    L.append("")
    L.append("| 数据 | 数据日期 | 更新频率 | 相对基准日 |")
    L.append("|---|---|---|---|")

    def row(name, d, note=""):
        date_s = d or "无数据（未拉）"
        L.append(f"| {name} | {date_s}{(' ' + note) if note else ''} | {FREQ.get(name, '日更')} | {_lag_text(d, base_date)} |")

    row("大盘健康", mh.get("date") if mh else None)
    row("宽度", br.get("current", {}).get("date") if br else None)
    bd = f"{days[0][0]}~{days[-1][0]}" if days else None
    row("宽度贡献明细", days[-1][0] if days else None,
        f"（区间 {bd}，{len(days)}天）" if days else "")
    row("组排名", groups.get("rs_as_of_date") if groups else None)
    row("RRG", rrg.get("as_of_date") if rrg else None)
    row("Scoreboard", score.get("ledger_through") if score else None,
        f"（记账自 {score.get('recording_since')}）" if score else "")
    row("因子", factor.get("horizons", {}).get("5", {}).get("factors_through") if factor else None,
        f"（picks 到 {factor.get('picks_through')}）" if factor else "")
    row("COT", cot.get("report_date") if cot else None)
    row("期权", options.get("equity_as_of_date") if options else None)
    tr_asof = members_doc.get("_source", {}).get("asof") if members_doc else None
    row("主题簇映射", tr_asof)
    L.append("")
    L.append("- **看滞后一列**：COT/因子天生滞后（周度/约两月），不是没更新；其余数据日期=基准日才算当日。scoreboard/因子的结论只能说「这段区间里」。")
    L.append("")

    # 大盘技术
    L.append(f"## 1. 大盘技术（承接裁判层 · 定仓位上限）`[池子：全市场快照 | 日期：{mh.get('date') if mh else '—'} | 口径：趋势距离评分/FTD]`")
    L.append("")
    if mh:
        L.append(f"- 环境评分 **{mh.get('exposure_score')}**（0–100 趋势距离评分，非仓位%）/ 状态 {_zh(mh.get('stance'), terms, 'stance')}；周期 {_zh(mh.get('cycle_state'), terms, 'cycle_state')}；趋势 {_zh(mh.get('trend'), terms, 'trend')}")
        L.append(f"- 派发日 {mh.get('distribution_day_count')}；VIX {_fmt(mh.get('vix'))}")
        L.append(f"- 跟随日 {mh.get('follow_through_date') or '无'}")
        q = mh.get("ftd_quality")
        if q:
            share = q.get('near_high_share')
            share_pct = f"{share * 100:.1f}%" if share is not None else "—"
            L.append(f"- FTD 质量：涨4% {q.get('stocks_up_4pct')} 只、其中靠近高点 {q.get('up_4pct_near_high_count')} 只"
                     f"（{share_pct}）；新进趋势模板 {q.get('new_template_entries')}（统计 {q.get('template_entry_sessions')}/{q.get('template_window_sessions')} 天）")
        div = mh.get("breadth_divergence")
        if div:
            L.append(f"- 宽度背离：{'是' if div.get('flagged') else '否'}；站上200日线 {_fmt(div.get('above_sma200_pct'), '%')}；距高点 {_fmt(div.get('index_off_high_pct'), '%')}")
        comp = mh.get("components") or {}
        if comp:
            L.append("- 评分分项：" + "；".join(f"{k}={_fmt(v)}" for k, v in comp.items()))
    else:
        L.append("- 无数据")
    L.append("")

    # 宽度快照：点火雷达（±4%/比率）与慢结构参考（T2108/200日线/新高新低）分列
    L.append(f"## 2. 宽度快照`[池子：全市场宽度快照 | 日期：{br.get('current', {}).get('date') if br else '—'} | 口径：±4%家数/5日10日比率=点火雷达；T2108/200日线/新高新低=慢结构参考]`")
    L.append("")
    if br:
        c = br.get("current", {})
        L.append(f"- **点火雷达（脉冲异动，不单独定背景）**：涨4% {c.get('stocks_up_4pct')} / 跌4% {c.get('stocks_down_4pct')}；5日比率 {c.get('ratio_5day')} / 10日比率 {c.get('ratio_10day')}")
        L.append(f"- **慢结构参考（承接校成色）**：T2108 {_fmt(c.get('t2108_pct'), '%')}；站上200日线 {_fmt(c.get('above_sma200_pct'), '%')}；新高 {c.get('new_high_52week_count')} / 新低 {c.get('new_low_52week_count')}")
    else:
        L.append("- 无数据")
    L.append("")

    # 非重叠三段宽度净贡献（承接裁判层）
    bd_s = f"{days[0][0]}~{days[-1][0]}" if days else "—"
    L.append(f"## 3. 宽度净贡献·非重叠三段 W1/W2/W3（承接裁判层）`[池子：宽度贡献明细 contributors（当日触发信号个股，非全市场） | 日期：{bd_s} | 口径：±4%家数差/段内独立合计净+净正占比≥60%]`")
    L.append("")
    if days:
        for label, want, seg in _segments(days):
            s = _seg_summary(seg, "group")
            L.append(f"**{label}（{want}天，实际 {s['actual']} 天）**：合计净 {s['net']:+d}，净正天数 {s['pos_days']}/{s['actual']}；本段达标组（合计净>0 且净正占比≥60%）共 {len(s['persistent'])} 个")
        L.append("")
        L.append(f"- **「持续」唯一判据**：W1(近{SEG_BOUNDS[0]}天)/W2(第{SEG_BOUNDS[0]+1}~{SEG_BOUNDS[1]}天)/W3(第{SEG_BOUNDS[1]+1}~{SEG_BOUNDS[2]}天) 三段**各自独立**达标（合计净>0 且净正天数占比≥{PERSIST_FRAC:.0%}，整数 pos*{PERSIST_DEN}≥n*{PERSIST_NUM}）才算真持续；三段交集见 §3.5。只在 W1 冒出来的 = 脉冲，别当趋势。")
        L.append("- 三个窗口互不重叠，前 3 天的脉冲不会把 W2/W3 一起拉正；净值为 0 的日子不计入净正天数。")
    else:
        L.append("- 无数据（宽度贡献明细未拉）")
    L.append("")

    # 板块交集与变化摘要（脚本算好，AI 不用跨表 join / 数交集）
    L.append(f"## 3.5 板块交集与变化摘要（承接裁判层）`[池子：宽度贡献明细 contributors | 日期：{bd_s} | 口径：W1/W2/W3 三段各自达标取交集 + 连正热度滚动]`")
    L.append("")

    if days:
        cw = _cross_window(days, "group")
        L.append(f"- **「持续」组（W1/W2/W3 三段各自达标取交集，{PERSIST_FRAC:.0%} 口径）**：{len(cw['common'])} 个"
                 + ("：" + _zhlist(cw["common"], terms, "group") if cw["common"] else "（无）"))
        ch = _board_changes(days)
        if ch:
            L.append("- **连正热度滚动一天对比 `[点火雷达变动]`**（对比前19天与20天窗口；连正≠持续，仅短期连贯度）：")
            L.append(f"  - 新进榜（刚达{BOARD_LBL_ENTER}）{len(ch['new'])} 个：{_zhlist(ch['new'], terms, 'group') or '无'}")
            L.append(f"  - 掉出榜（连正中断）{len(ch['out'])} 个：{_zhlist(ch['out'], terms, 'group') or '无'}")
            L.append(f"  - {BOARD_LBL_ENTER}→{BOARD_LBL_MORE} {len(ch['to4'])} 个：{_zhlist(ch['to4'], terms, 'group') or '无'}")
    else:
        L.append("- 无数据（宽度贡献明细未拉）")
    L.append("")

    # 主题簇集体行为：按用户给的真实业务分组，直接挂股票代码算，绕开 IBD 官方分类
    asof_m = members_doc.get("_source", {}).get("asof", "—") if members_doc else "—"
    L.append(f"## 3.6 主题簇集体行为（真实业务分组，承接裁判层）`[池子：theme_members 3297只 ∩ contributors 有信号票 | 映射asof：{asof_m} / 明细：{bd_s} | 口径：±4%净信号·W1/W2/W3 三段各自达标]`")
    L.append("")
    if days and members:
        L.append(f"- 分组来源：用户主题分组 asof {asof_m}，覆盖 {len(members)} 只股票；把宽度明细的代码直接挂主题，按非重叠三段 {SEG_DESC} 算净贡献（净正=涨4%家数>跌4%家数）。")
        L.append(f"- **「持续」唯一判据（与 §3/§3.5 共用 is_persistent）**：三段各自合计净>0 且净正天数占比≥{PERSIST_FRAC:.0%}；只看一段会误判。")
        # level 是 theme_members 里的字段名：micro 层的名字存在 name 字段
        for level, label, kind in (("category", "6 大类", "category"), ("tag", "tag 明细", "tag"), ("name", "micro 明细（最细业务，如挖矿 vs 持币）", "micro")):
            daily = _theme_daily_stats(members, level)
            segs = _segments(daily)
            names = set().union(*(set(st) for _, st in daily)) if daily else set()
            rows = []
            for n in names:
                vals = [_seg_net(seg, n, "theme") for _, _, seg in segs]
                stats = [(sum(v), sum(1 for x in v if x > 0), len(v)) for v in vals]
                allpos = all(is_persistent(v) for v in vals)
                rows.append((stats[0][0], n, stats, allpos))
            rows.sort(key=lambda x: -x[0])
            persistent = [r for r in rows if r[3]]  # 达标全量置顶，防被 W1 排名截断吞掉
            if level == "name":
                L.append(f"- **{label}：三段持续(净>0且≥{PERSIST_FRAC:.0%}) 的 {len(persistent)} 个**（达标；本版暂缺扩散度字段；共 {len(rows)} 个 micro 参评，其余未达标未展开）：")
            else:
                L.append(f"- **{label}：三段持续的 {len(persistent)} 个**（共 {len(rows)} 个参评，达标全量置顶，其余未达标未展开）：")
            for net, n, stats, allpos in persistent:
                zh = _zh(n, terms, kind, micro_zh) if kind else n
                seg_txt = " / ".join(f"{lab} {v:+d}({pos}/{ln})" for (lab, _, _), (v, pos, ln) in zip(segs, stats))
                L.append(f"  - {zh}：{seg_txt} ✅三段持续(≥{PERSIST_FRAC:.0%})")
            if level != "name":
                rest = [r for r in rows if not r[3]]
                L.append(f"  - **未达标观察项（按 W1 净贡献前 10）**：")
                for net, n, stats, allpos in rest[:10]:
                    zh = _zh(n, terms, kind, micro_zh) if kind else n
                    seg_txt = " / ".join(f"{lab} {v:+d}({pos}/{ln})" for (lab, _, _), (v, pos, ln) in zip(segs, stats))
                    L.append(f"    - {zh}：{seg_txt}")
    else:
        L.append("- 无数据（宽度明细或 theme_members.json 未生成）")
    L.append("")

    # 热点表（连正热度，点火雷达层）
    L.append(f"## 4. 板块连正热度表（点火雷达层，非「持续」）`[池子：宽度贡献明细 contributors | 日期：{bd_s} | 口径：连续净正天数，{BOARD_LBL_ENTER}进榜/{BOARD_LBL_MORE}]`")
    L.append("")
    board = _board(days) if days else []
    L.append(f"- 在榜 {len(board)} 个板块；这是**连正热度**（短期连贯度，属点火雷达），{BOARD_LBL_ENTER}进榜、{BOARD_LBL_MORE}。真正的「持续」以 §3.5 非重叠三段 W1/W2/W3 各自达标(净>0且≥{PERSIST_FRAC:.0%})为准，两者不混用。")
    if board:
        L.append(f"- **全部 {len(board)} 个在榜板块**（连正天数 + 标签）：")
        for g, s, st in board:
            L.append(f"  - {_zh(g, terms, 'group')}：{st}（{s}天）")
    L.append("- 连正热度只作短期异动提示，不据此定背景方向或下「持续」结论；方向候选看 §3.5 三段持续组。")
    L.append("")

    # 组方向
    g_asof = groups.get("rs_as_of_date") if groups else "—"
    rrg_asof = rrg.get("as_of_date") if rrg else "—"
    L.append(f"## 5. 组方向与 RRG（承接裁判层）`[池子：groups.json RS池 {len((groups or {}).get('payload', {}).get('rankings', {}).get('rankings', []))}组 / RRG | 日期：组排名 {g_asof}、RRG {rrg_asof} | 口径：RS、四周期名次变化(+上升/-下降)]`")
    L.append("")
    if groups:
        rk = groups.get("payload", {}).get("rankings", {}).get("rankings", [])
        def grp_line(x):
            return (f"{_zh(x.get('industry_group'), terms, 'group')}：RS {_fmt(x.get('avg_rs_rating'))}，"
                    f"n={_fmt(x.get('num_stocks'), '', 0)}，"
                    f"1周 {_sgn(x.get('rank_change_1w'))} / 1月 {_sgn(x.get('rank_change_1m'))} / "
                    f"3月 {_sgn(x.get('rank_change_3m'))} / 6月 {_sgn(x.get('rank_change_6m'))}")
        rss = sorted(x.get('avg_rs_rating') for x in rk if x.get('avg_rs_rating') is not None)
        med = rss[len(rss)//2] if rss else None
        ge70 = sum(1 for v in rss if v >= STRONG_RS_MIN)
        lt40 = sum(1 for v in rss if v < RS_WEAK_MAX)
        chg1m = [x.get('rank_change_1m') for x in rk if x.get('rank_change_1m') is not None]
        up1m = sum(1 for v in chg1m if v > 0) / len(chg1m) * 100 if chg1m else None
        L.append(f"- **全池摘要**（{len(rk)} 组）：RS 中位数 {_fmt(med)}；RS≥{STRONG_RS_MIN} 共 {ge70} 组、RS<40 共 {lt40} 组；1月名次上升占比 {_fmt(up1m, '%')}。")
        L.append(f"- **RS 前 15 组（n≥{STRONG_N_MIN}）**：")
        top = [x for x in rk if (x.get('num_stocks') or 0) >= STRONG_N_MIN][:15]
        for x in top:
            L.append(f"  - {grp_line(x)}")
        L.append(f"- **RS 后 10 组（拖累项，n≥{STRONG_N_MIN}）**：")
        for x in [x for x in rk if (x.get('num_stocks') or 0) >= STRONG_N_MIN][-10:]:
            L.append(f"  - {grp_line(x)}")
        strong = _strong_groups(groups)
        L.append(f"- **RS 四周期强组（RS≥{STRONG_RS_MIN} 且 n≥{STRONG_N_MIN} 且 1周/1月/3月/6月名次全正；RS 池口径，与 §3.5 contributors「持续」组不同池、不混为一谈）：{len(strong)} 个**")
        for x in strong:
            L.append(f"  - {grp_line(x)}")
        mv = groups.get("payload", {}).get("movers", {}).get("gainers", [])
        if mv:
            L.append(f"- 1月升幅榜全部 {len(mv)} 个（排名蹿得快≠真强，须对照 RS/n/RS≥80占比）：")
            for x in mv:
                L.append(f"  - {_zh(x.get('industry_group'), terms, 'group')}：1月 {_sgn(x.get('rank_change_1m'))} 名，RS {_fmt(x.get('avg_rs_rating'))}，n={_fmt(x.get('num_stocks'), '', 0)}，RS≥80 占比 {_fmt(x.get('pct_rs_above_80'), '%', 1)}")
        # 完整 188 行明细另存，正文不铺开以省 token / 防中间忽略
        with open(GROUPS_DETAIL, "w", encoding="utf-8") as fh:
            fh.write(f"# 全部 {len(rk)} 个行业组 RS 排名明细（groups.json，as_of {g_asof}）\n")
            fh.write("名次变化：+为上升、-为下降；N/A（无数据）=缺值\n\n")
            for x in rk:
                fh.write("- " + grp_line(x) + "\n")
        L.append(f"- 完整 {len(rk)} 组逐行明细见 `output/context/groups_detail.txt`（正文只放摘要+头尾切片，防长上下文中间忽略）。")
    else:
        L.append("- 组排名无数据")
    if rrg:
        rows = rrg.get("payload", {}).get("groups", {}).get("groups", [])
        q = defaultdict(int)
        for x in rows:
            q[x.get("quadrant")] += 1
        order = ("Leading", "Weakening", "Improving", "Lagging")
        parts = [f"{_zh(k, terms, 'rrg_quadrant')} {q.get(k, 0)}" for k in order]
        L.append(f"- RRG 轮动（{len(rows)}组）象限：" + " / ".join(parts) + "；**看尾巴方向**，强组落「走弱」=强但减速")
    else:
        L.append("- RRG 无数据")
    L.append("")

    # 反馈层
    L.append(f"## 6. 反馈层（只调信心与校验信号，不进方向判定）`[池子：scoreboard 记账 / Ken French 因子 | 日期：{score.get('recording_since') if score else '—'}~{score.get('ledger_through') if score else '—'}、因子到 {factor.get('horizons', {}).get('5', {}).get('factors_through') if factor else '—'} | 口径：各 origin 超额、alpha显著性]`")
    L.append("")
    if score:
        L.append(f"- Scoreboard 区间：{score.get('recording_since')}~{score.get('ledger_through')}，benchmark={score.get('benchmark')}")
        L.append("")
        L.append("| 策略 | 来源 | 区间 | n | 5日超额 | 20日超额 |")
        L.append("|---|---|---|---|---|---|")
        for c in score.get("cohorts", []):
            if c.get("preset") not in ("minervini", "movers_20_weekly", "club_97", "ipo", "new_highs", "se_high_tight_flag"):
                continue
            h = {x["horizon_sessions"]: x for x in c.get("horizons", [])}
            h5, h20 = h.get(5, {}), h.get(20, {})
            L.append(f"| {_zh(c.get('preset'), terms, 'preset')} | {_zh(c.get('origin'), terms, 'origin')} | "
                     f"{c.get('first_date')}~{c.get('last_date')} | {h5.get('sample_size', 'N/A（无数据）')} | "
                     f"{_fmt(h5.get('median_excess_return_pct'), '%', 2)} | {_fmt(h20.get('median_excess_return_pct'), '%', 2)} |")
        L.append("")
        L.append("- **来源分实盘/历史产物/回放，不同来源和时期，禁混。结论只能说「这段区间里」，禁说长期/一直。ipo 暂无回放样本。**")
    else:
        L.append("- Scoreboard 无数据")
    if factor:
        L.append(f"- 因子（Ken French）：picks {factor.get('picks_since')}~{factor.get('picks_through')}，因子数据到 {factor.get('horizons', {}).get('5', {}).get('factors_through')}")
        for hk in ("5", "20", "60"):
            hv = factor.get("horizons", {}).get(hk, {})
            fits = hv.get("fits", [])
            capm = next((f for f in fits if f.get("model") == "capm"), {})
            ff5 = next((f for f in fits if f.get("model") == "ff5_mom"), {})
            capm_t, ff5_t = capm.get("alpha_t"), ff5.get("alpha_t")
            sig = lambda t: "不显著(|t|<2)" if t is not None and abs(t) < 2 else "显著"
            L.append(f"  - {hk}日：CAPM 超额 {_fmt(capm.get('alpha_annualized_pct'), '%/年', 2)} t={_fmt(capm_t, '', 2)}[{sig(capm_t)}]；"
                     f"FF5 超额 {_fmt(ff5.get('alpha_annualized_pct'), '%/年', 2)} t={_fmt(ff5_t, '', 2)}[{sig(ff5_t)}]；"
                     f"小盘因子={_fmt(ff5.get('loadings', {}).get('smb'), '', 2)} 动量因子={_fmt(ff5.get('loadings', {}).get('mom'), '', 2)}")
        L.append("- alpha 不显著 + 高小盘动量 = 赚的是因子钱，不是选股能力（显著性标签已按 |t|<2 算好）。")
    else:
        L.append("- 因子无数据")
    L.append("")

    # 背景观察
    cot_date = cot.get("report_date") if cot else "—"
    opt_date = options.get("equity_as_of_date") if options else "—"
    L.append(f"## 7. 背景观察（链外，不进判定）`[池子：期权 / COT 逐品种 | 日期：期权 {opt_date}、COT {cot_date} | 口径：coverage、主力净头寸/3年分位，估算/滞后]`")
    L.append("")
    if options:
        L.append(f"- 期权：覆盖率 {_fmt(options.get('coverage'), '', 3)}，数据日 {options.get('equity_as_of_date')}，提供方 {options.get('provider')}；GEX 是模型估算，不是事实")
    else:
        L.append("- 期权无数据")
    cot_rows = _cot_focus()
    have = [x for x in cot_rows if x]
    if have:
        L.append(f"- COT 报告日 {have[0]['report_date']}（滞后约一周）；**3年分位定义：0=过去3年最净空、100=最净多**（分位高=相对偏多/少空，不是绝对净多）；分位≥95 或 ≤5=极端，Δnet 正=加多或减空：")
        L.append("")
        L.append("| 品种 | 参与者 | 合约/类型 | 净头寸 | 占OI | 3年分位(0最空/100最多) | 周变化Δnet |")
        L.append("|---|---|---|---|---|---|---|")
        for x in cot_rows:
            if not x:
                continue
            nm = _zh(x['name'], terms, 'cot_name').split('（')[0]
            pct_oi = x['pct_oi']
            oi_s = _fmt(0.0 if pct_oi is not None and abs(pct_oi) < 0.05 else pct_oi, '%')
            L.append(f"| {nm} ({x['price_symbol']}) | {_zh(x['who'], terms, 'participant').split('（')[0]} | "
                     f"{_zh(x['mapping'], terms, 'mapping').split('（')[0]} | {_sgn(x['net'])} | "
                     f"{oi_s} | {_fmt(x['pctile_3y'], '', 0)} | {_sgn(x['delta'])} |")
        L.append("")
        # 极端共振计数（脚本算好，不用 AI 数行）
        equity_names = ("S&P 500", "Nasdaq-100", "Russell 2000")
        equity = [x for x in cot_rows if x and x["name"] in equity_names]
        hi = [_zh(x["name"], terms, 'cot_name').split('（')[0] for x in equity
              if x["pctile_3y"] is not None and x["pctile_3y"] >= 95]
        lo = [_zh(x["name"], terms, 'cot_name').split('（')[0] for x in equity
              if x["pctile_3y"] is not None and x["pctile_3y"] <= 5]
        same_delta = len({(x["delta"] > 0) for x in equity}) == 1 if equity else False
        L.append(f"- **股指极端共振**（脚本计数）：分位≥95 的 {len(hi)} 个（{', '.join(hi) or '无'}）；≤5 的 {len(lo)} 个（{', '.join(lo) or '无'}）；三大股指净头寸变化同向={same_delta}。")
        L.append("- 读法：多个股指主力分位同向到极端=资金一致，单品种极端=可能是个别；**COT 滞后，不能用来确认当日事件（如 FTD）**；指数代理品种价格非实值。")
    else:
        L.append("- COT 逐品种无数据（跑 fetch_context.py 拉 cot/ 子目录）")
    L.append("")

    # 使用红线
    L.append("## 8. 给 AI 的使用红线")
    L.append("")
    L.append("**阅读顺序与必覆盖清单（每类都要给当次数字，一类都不能跳；跳了就是漏分析）**：")
    L.append("")
    L.append("- **先读承接裁判层**（§1/§3/§3.5/§3.6/§5）定趋势与仓位上限，**再看点火雷达层**（§2点火项/§4/§5升幅榜）看异动；两层打架时以承接裁判层为主、红蓝双向呈现矛盾。")
    L.append("1. **环境** §1：exposure 分档 + 周期 + FTD 成色（涨4%只数/靠近高点占比/新进趋势模板）。")
    L.append("2. **宽度快照** §2：±4%家数 + 5日/10日比率（点火雷达，脉冲异动不单独定背景）；T2108/站上200日线/新高vs新低（慢结构参考，承接校成色）。")
    L.append(f"3. **非重叠三段** §3：{SEG_DESC} 三段各自合计净、净正天数、达标组，三段一起判，不许只看一段。")
    L.append("3.5 **交集与变化** §3.5：三段各自达标取交集的「持续」组几个 + 连正热度新进/掉出/跃迁，脚本已算好，直接读。")
    L.append("3.6 **主题集体行为** §3.6：按真实业务分组（6大类/tag/micro）判断哪些在集体行动——**W1/W2/W3 三段各自达标(净>0且≥60%)的真集体持续业务**，这是主分析维度，一类都不能跳。**大类→细项强制下钻：大类只做导航（一个大类可能与几十个不相关micro加总=统计聚合，不是一条主线）；必须拆到tag、再拆到micro逐簇看三段是否各自达标；只有细项层面三段持续、且簇内不是少数孤票凑出来的簇才是真持续方向；只看大类不看细项=背景分析未完成，禁止据此给方向结论或交选股输入。本版 §3.6 暂缺「扩散度/坏票比例」字段，勿自行脑补或编造。**")
    L.append(f"4. **连正热度表** §4：几个{BOARD_LBL_ENTER}、几个{BOARD_LBL_MORE}（点火雷达的短期连贯度，不叫「持续」、不据此定方向）。")
    L.append("5. **组方向** §5：RS 四周期强组几个（RS≥70+n≥8+四周期全正）+ 升幅榜里哪些是蹿得快≠真强 + RRG 象限分布；全池 188 组逐行明细见 `groups_detail.txt`。")
    L.append("6. **反馈层** §6：scoreboard 各 preset 分 origin 的超额 + 因子 alpha 是否显著、是不是因子钱；必须带区间。")
    L.append("7. **持仓定位** §7：COT 各股指主力净头寸分位/周变化 + 期权 coverage；COT 滞后、纯背景。")
    L.append("")
    L.append("**红线**：")
    L.append("- 用上面的当次数字，不用形容词；脚本只列事实、**不写结论**。判断按 `agents/技术分析师.md` §3.4 红蓝对抗规则——**红蓝双方各拿这批数字打一遍、不许只站一边**，再写阶段和仓位。")
    L.append("- **本版 ±4% 口径未做波动率/市值/量能校准**：固定 ±4% 门槛下高波市与小盘高 Beta 票天然更容易触发，大组原始净计数天然偏大；§3/§3.6 未提供同池分母，**禁止拿 §5 的 n 去除 §3/§3.6 的净计数**（跨池相除=伪精确）。不要当成「波动率/市值已校准」的指标。")
    L.append("- 每节标题的 `[池子 | 日期 | 口径]` 标签是硬口径：**不同池不直接相除、不相加，不同日不混作同一天**；§0 滞后表先扫一遍。")
    L.append("- 结论只能说「这段区间里」，禁说长期/一直/永远；那段是涨/跌/震荡要一起说。")
    L.append("- 背景只调仓位和信心，不输出买卖点、止损、个股方向。期权/COT 标估算/滞后、纯背景。")
    L.append("")

    # 溯源表：每个数值有疑问时去哪查"为什么"；--for-prompt 时剥掉
    s9_start = len(L)
    L.append("## 9. 数值溯源表（疑问先看这里，不用翻代码）")
    L.append("")
    L.append("**思想类**（为什么这么设计、这个数在体系里干什么）→ `docs/参考-stock-screener交易体系.md`：")
    L.append("")
    L.append("| 本文数值 | 为什么 / 去哪节 |")
    L.append("|---|---|")
    L.append("| exposure 分档、派发日、VIX、FTD 质量 | §三 ① 环境（为什么排第一、趋势主导+有界修正、派发日基线、FTD 成色） |")
    L.append("| 涨跌家数、T2108、宽度净贡献 | §三 ① 环境（宽度验证少数股票撑指数）、§十 纪律（不知道就说不知道） |")
    L.append("| 非重叠三段 W1/W2/W3、连正热度表 | `agents/技术分析师.md` §3.4（非重叠三段为什么这么分、持续唯一判据、连正≠持续） |")
    L.append("| 组排名、RRG 象限、RS 四周期强组筛选 | §五 ③ 方向（为什么用时间归一化不用横截面、简单平均不用市值加权）；`agents/技术分析师.md` §3.4（蹿得快≠真强的判据） |")
    L.append("| scoreboard 超额、因子 alpha | §八 ⑥ 反馈（体系会退化、alpha 是不是因子钱）、§八 8.4 时间边界 |")
    L.append("| 期权 GEX、COT 净头寸/分位 | §九 链外观察窗（为什么是估算/滞后、为什么不进判定）；`agents/技术分析师.md` §3.4（COT 怎么读、为什么滞后不能确认当日事件） |")
    L.append("| 任何「这个数为什么这样算」的疑问 | §一 地基、§二 判断链（整套体系信什么、每个东西为哪一步服务） |")
    L.append("")
    L.append("**公式类**（具体怎么算、权重多少、阈值哪来的）→ `docs/参考-stock-screener完整算法.md`：")
    L.append("")
    L.append("| 本文数值 | 怎么算 / 去哪节 |")
    L.append("|---|---|")
    L.append("| exposure 评分公式、硬上限、分档 | §七 大盘评分（7.2 前置指标、7.3 评分、7.4 分档） |")
    L.append("| FTD 判定、near_high、trend_template_entry | §七 7.2（FTD 状态机）；交易体系 §3.2/3.3（质量字段口径） |")
    L.append("| 组分数、组排名 | §六 行业组排名（6.2 组分数：简单平均/最小成员数） |")
    L.append("| RS（若从 scanner 看到） | §二 RS Rating（2.1~2.5 超额收益、百分位、综合） |")
    L.append("| scoreboard/因子具体公式 | 交易体系 §8.2 + 源码脚注（本文只报数，不重算） |")
    L.append("")
    L.append("**数据怎么拉、拉到哪** → `agents/数据层守护者.md` §四、§五（拼路径规则 + 每类产物结构）。")
    L.append("**数据口径踩过的坑** → `rules/教训.md`（按关键词查，不通读）。")
    L.append("")

    lines = L[:s9_start] if args.for_prompt else L
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="") as fh:
        fh.write("\n".join(lines))
    print(f"写入 {OUT}（{len(lines)} 行）；缺数据项已在 §0 标注" + ("；--for-prompt 已剥 §9" if args.for_prompt else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
