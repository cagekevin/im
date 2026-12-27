"""读模型：页面/API 的唯一组装点。

**这个文件不读盘。** 外部数据（事件流 / 事实表 / K 线 / 清单）全部从
`data_ctx.RoundContext` 取，一次请求一个 ctx。这条由
`tests/test_layering.py::TestDataComesFromOnePlace` 钉着——
这里写 `store.read_facts` 或 `events.load_events` 会直接红。

为什么是 build_levels 而不是 build（2026-12-05 改）：
`build("daily")` 只跑一个周期，**看不到别的周期**，所以共振级永远是 None
（页面显示"算不出"）。而共振是"几个周期在说同一件事"，
必须跨周期汇总——那是 `build_levels()` 的活。

三条规矩：
1. GET 不改状态：不落盘、不写事件、不动事件流。
2. 每个数字带 `asOf` / `source`，否则页面在撒谎（验收 8）。
3. 历史日期读落盘；没落盘就说 `not_archived`，**不许临时重算冒充历史**。
"""
import json
import os
import sys
from dataclasses import asdict, dataclass
from typing import Any

# 直接运行本文件时 sys.path[0] 是 server/，找不到上一级的 _boot_trading。
# 只加这一行（父目录），加完立刻交给 _boot_trading——路径规则仍只有一处。
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _boot_trading  # noqa: E402,F401  sys.path 只在这里设一次

import decide     # noqa: E402
import chanlun    # noqa: E402,F401  L2 缠论适配器（唯一入口，只调用不重算）
import chanlun_screen  # noqa: E402   L2 缠论多周期选股判据（PLAN-32）
import executor   # noqa: E402
import l2_in      # noqa: E402
import paths_l3 as paths  # noqa: E402
import periods    # noqa: E402
import scan       # noqa: E402
import timeutil   # noqa: E402

# build 结果**不在这里缓存**（2026-12-05 删除）。
#
# 原来有个 _BUILD_CACHE，键是 (date, 事实表指纹)。它存在的唯一理由是
# "一个页面加载会调三次 build"——观察台一次、异常一次、概念页一次。
# 那是**重复调用**的问题，缓存只是让第 2、3 次变快。
#
# 现在由 `data_ctx.RoundContext` 持有这一轮的结果（`ctx.build()`），
# 同一个 ctx 上只算一次。重复调用不存在了，缓存就没有存在的意义。
# 顺带消失的还有 `_facts_stamp()`：每次请求 516 次 stat，只为算缓存键。


def _ctx(date=None):
    """给没传 ctx 的调用者现造一个。**一次请求内应该由调用方造好传进来。**

    显式 with_quotes=True：显示要实时快照。判定/写路径的 ctx 默认不要，
    由 RoundContext 默认值控制——不在这里给所有 ctx 白取快照。
    """
    import data_ctx
    return data_ctx.RoundContext(date, with_quotes=True)


# "被放弃的"三个原因码只有 executor.SKIP_WRITE_REASONS 一份。
# 快照要列名字的口径和落盘留痕的口径是同一件事，直接引用，不另抄一份。


def _source(symbol, level):
    """这个数字从哪个文件来。验收 8 要的就是这一列。路径从 owner 取，不硬编码。

    统一成正斜杠：路径是**给人看/给前端用**的标识，不是本地文件句柄。
    Windows 上 os.path.relpath 给反斜杠，页面源码列会变成
    `l1-base\\data\\kline\\...`，同一份代码在两个平台产出不同的 JSON，
    前端拼 URL、日志比对、测试断言全得跟着平台变。
    """
    return paths.rel(l2_in.kline_path(symbol, level))


def _facts(ctx, level, symbol):
    """这只票这个周期的事实。**从 ctx 取（恒 REST），不自己读盘。**"""
    return ctx.facts(level, symbol)


def g3_passed():
    """影子运行（G-3）是否已通过。

    文件缺失 = 未通过。**不许默认放行**——横幅是"别拿它做决定"的最后一道闸。
    """
    path = os.path.join(paths.trading_state_dir(), "shadow.json")
    if not os.path.exists(path):
        return False
    try:
        with open(path, encoding="utf-8") as f:
            return bool(json.load(f).get("g3Passed"))
    except (json.JSONDecodeError, OSError):
        return False


def _main_level(level):
    """默认周期是 **L3 的意图**（intent.json 的 defaultLevel），不写死 "daily"。"""
    return level or decide.default_level()


def known_levels(ctx=None):
    """**页面该认哪些周期** = 默认集 ∪ 事实表里实际有数据的周期。

    为什么不是只有 `periods.KNOWN`（2026-12-07 改）：
    `KNOWN` 是"默认抓哪些"，不是"页面上有哪些"。收藏的票可以追加周期
    （如 15m），那些周期只有少数票有数据——用 `KNOWN` 决定显示，
    15m 就永远不出现。

    **有才显示，没有就不显示。** 15m 只在抓过它的票上出现，
    不会给 163 只没数据的票画一个空面板。

    排序仍走 `periods.order()`：它按分钟数排，不认识的周期名会被
    `minutes()` 拒绝——但这里的来源是事实表目录，只可能是真抓过的周期。
    """
    ctx = ctx or _ctx()
    names = set(periods.KNOWN)
    # `fact_levels` 是"事实表里有哪些周期"。取不到就退回默认集——
    # 这是展示层的兜底，不是判断，缺了不影响对错，只是少显示几个周期。
    names.update(getattr(ctx, "fact_levels", None) or {})
    # 周期只由事实表决定：K 线 live 不在显示链路里（PLAN-20），
    # 收藏票的 extraPeriods 抓了 REST 才出现，没抓不显示。
    # 只保留能认出名字的（事实表目录是磁盘来的，防一手脏目录名）
    ok = []
    for name in names:
        try:
            periods.minutes(name)
        except ValueError:
            continue
        ok.append(name)
    return periods.order(ok)


def levels_view(ctx=None):
    """给页面看的周期表：**名字合法 + 实际有多少只**。

    可用 = L1 有原始 K 线 **或** L2 事实表有数据。
    2026-12-05 修正：周线是 L2 从日线聚合的，L1 根本没有周线文件，
    原来只看 l2_in.kline_levels() 就把它标成 symbols=0 →
    前端详情页把周线置灰、显示"未接入"，可事实表里明明有 86 只。
    能看的是事实表，不是原始文件——用事实表判可用才对。

    2026-12-07：遍历范围从 `KNOWN` 改为 `known_levels()`（含追加周期），
    否则收藏票的 15m 抓了也不会出现在页面上。
    """
    ctx = ctx or _ctx()
    capable = ctx.capable_levels
    facts = ctx.fact_levels
    out = []
    for key in known_levels(ctx):
        n = max((capable.get(key) or {}).get("symbols", 0), facts.get(key, 0))
        out.append({"key": key, "cn": periods.cn(key), "symbols": n})
    return out


def symbols_view(ctx=None):
    """给搜索框的标的清单（只要 symbol，名字另算、这里不编）。

    和 `levels_view` 一样属于启动数据：一次页面加载随 /api/health 下发。
    成员来自 `ctx.watch_symbols` —— 清单唯一 owner 是 concepts.all_members()，
    这里只透传，不另造一份、不从 brief 里挖（brief 是行情摘要，职责不同）。
    """
    ctx = ctx or _ctx()
    return list(ctx.watch_symbols)


def _market_health_payload(raw):
    """外部大盘健康 → 前端形状。字段名照对方组件（`MarketHealthExposure.jsx`）。

    **不在这一层重命名/裁剪对方语义**：`breadthDivergence` / `ftdQuality` /
    `components` 的内部键保持外部原文，前端按原文渲染。`history` 全量下发。
    """
    if not raw:
        return None
    return {
        "date": raw.get("date"),
        "benchmarkSymbol": raw.get("benchmark_symbol"),
        "exposureScore": raw.get("exposure_score"),
        "stance": raw.get("stance"),
        "distributionDays": raw.get("distribution_day_count"),
        "trend": raw.get("trend"),
        "cycleState": raw.get("cycle_state"),
        "rallyDay": raw.get("rally_day"),
        "followThroughDate": raw.get("follow_through_date"),
        "vix": raw.get("vix"),
        "breadthDivergence": raw.get("breadth_divergence"),
        "ftdQuality": raw.get("ftd_quality"),
        "components": raw.get("components") or {},
        "history": [
            {
                "date": p.get("date"),
                "exposureScore": p.get("exposure_score"),
                "stance": p.get("stance"),
                "cycleState": p.get("cycle_state"),
                "rallyDay": p.get("rally_day"),
                "followThrough": p.get("follow_through"),
                "failedFtd": p.get("failed_ftd"),
            }
            for p in (raw.get("history") or [])
        ],
    }


def _rs_groups(ctx):
    """每张概念/子类卡的 RS：本卡有 RS 成员的平均，缺的成员不计入。

    组定义只认 `ctx.by_subconcept()`（与概念卡同一口径）：子类各算各的，
    "比特币·挖矿"和"比特币·交易/持有"不共用父组分数。
    成员全缺 → `rs=None`（不填 0）。按 RS 从高到低排，缺数据的排最后。
    """
    out = []
    for name, sub, syms in ctx.by_subconcept():
        vals = [v for v in (ctx.rs_of(sym) for sym in syms) if v is not None]
        out.append({
            "name": name,
            "sub": sub,
            "rs": int(round(sum(vals) / len(vals))) if vals else None,
            "valid": len(vals),
            "total": len(syms),
        })
    out.sort(key=lambda g: (g["rs"] is None, -(g["rs"] or 0)))
    return out


def _rs_payload(ctx):
    """外部全市场 RS → 前端形状。`bySymbol` 投影整数 RS 及 1/3/12 月细分。"""
    doc = ctx.rs
    if not doc:
        return None
    by_symbol = {}
    for sym, rec in (doc.get("bySymbol") or {}).items():
        if not isinstance(rec, dict):
            continue
        v = rec.get("rs")
        if v is not None:
            by_symbol[sym] = {
                "rs": v,
                "rs1m": rec.get("rs1m"),
                "rs3m": rec.get("rs3m"),
                "rs12m": rec.get("rs12m"),
            }
    return {
        "asOf": doc.get("date"),
        "universe": doc.get("universe"),
        "groups": _rs_groups(ctx),
        "bySymbol": by_symbol,
    }


# 筛选器价格迷你走势图的窗口（自己的 daily 事实表，不用对方盘后快照）。
# 20 根 ≈ 一个月，和截图里的迷你走势长度相当；只做显示，不进任何判定。
SCANNER_SPARK_BARS = 20
SCANNER_DEFAULT_SORT = "rs_rating"   # 筛选器默认排序字段唯一 owner


def _scanner_spark(ctx, symbol, level):
    """某票最近 N 根收盘价（选中周期）；没有就返回空数组（不画假图、不填 0）。"""
    rows = ctx.facts(level, symbol) or []
    return [round(float(r["close"]), 4)
            for r in rows[-SCANNER_SPARK_BARS:] if r.get("close") is not None]


# derived 字段的 column → L2 ema50_retest() 返回 key 的映射（唯一一处）
_DERIVED_KEY = {
    "ema50_retest": "hit",
    "ema50_trigger": "trigger",
    "ema50_pullback_atr": "pullbackAtr",
    "ema50_swing_high": "swingHigh",
    "gap_fade": "hit2",
    "gap_fade_gap_pct": "gapPct",
    "gap_fade_close_pos": "closePos",
}


def scanner_row(ctx, sym, full, level="daily", derived=None):
    """筛选器**统一行**：按字段表 source 逐条取值，条件求值/排序/展示共用它。

    `scanner_fields.json` 是数据定义的唯一 owner，每条声明 column/source/shape：
      - source=external → 取 `full[column]`（外部 RS 快照）
      - source=local + shape=scalar → 取 `ctx.facts(level,sym)` 末根的 `column`
      - source=local + shape=series → spark = 近 20 根选中周期收盘数组
      - source=derived → 从 `derived[(level,sym)]` 取 L2 纯函数算好的值（显式传入，不在本函数现算）
    加数据/改来源只改字段表；本地缺 facts 取值 None（不拿外部兜底，ADR-0000）。
    身份列（symbol/name/concept/rs）不是筛选项，固定附上。
    """
    import scanner_expr as sx
    fields = sx.fields()
    facts = ctx.facts(level, sym) or []
    last = facts[-1] if facts else {}
    d = (derived or {}).get((level, sym)) or {}
    row = {}
    for _name, rec in fields.items():
        col = rec["column"]
        source = rec.get("source")
        if source == "derived":
            row[col] = d.get(_DERIVED_KEY.get(col, col))
        elif source == "local":
            if rec.get("shape") == "series":
                row[col] = _scanner_spark(ctx, sym, level) if col == "spark" else None
            else:
                row[col] = last.get(col)
        else:
            row[col] = full.get(col)
    row["symbol"] = sym
    row["name"] = full.get("company_name")
    row["concept"] = ctx.concept_of(sym)
    row["rs"] = None  # 由调用方从 rec 补（bySymbol 的 rs 不在 full 里）
    return row


def scanner_payload(ctx=None, preset_id=None, filters=None, groups=None,
                    group_join="any", sort_by=None, sort_order="desc",
                    expression=None, level="daily"):
    """股票筛选器：对**清单成员**用对方评级字段筛选。

    数据源 = `ctx.rs`（rs/ 派生物，每票含 `full` 全部字段），不读盘、不碰全市场
    21MB 原始数据。筛选逻辑在 scanner_expr（照搬对方口径），本函数只组装。

    expression: 前端 canonical expression（对方 shape）。给了就整份替换
        preset_id/filters/groups 的筛选语义（唯一生效来源）。
    preset_id / filters / groups: 旧入口兼容（GET 预设快查、脚本调用）。
        preset_id 用预设 filters；filters 给了覆盖预设；两者都不给 → 全部清单票。
    preset_id 即使与 expression 同给，也只用于 presetName 与默认排序，不参与求值。
    """
    import scanner_expr as sx

    ctx = ctx or _ctx()
    # 单周期缠论快照（用户选的 level）：一次请求读一次，供单周期胶囊判定
    cl_snap = ctx.chanlun_screen(level)
    cl_syms = (cl_snap.get("symbols") or {}) if isinstance(cl_snap, dict) else {}
    doc = ctx.rs
    cfg = decide._config_json("scanner_presets.json", "筛选器预设")
    presets = cfg.get("presets") or []
    labels = decide._config_json("scanner_labels.json", "筛选器展示文案")
    fields = sx.fields()
    by_symbol = (doc or {}).get("bySymbol") or {}
    members = ctx.watch_symbols          # 清单全部成员（去重，property）

    # derived 派生列：本次请求对选中周期的每个 sym 算一次，显式传给 all scanner_row。
    # 不是缓存——是一次请求内的显式参数，请求结束即弃（PLAN-30 §4）。
    import indicators
    _retest_none = {"hit": None, "trigger": None, "pullbackAtr": None,
                    "swingHigh": None, "runupAtr": None}
    _fade_none = {"hit": None, "gapPct": None, "closePos": None}
    derived = {}
    for sym in members:
        facts = ctx.facts(level, sym) or []
        d = dict(indicators.ema50_retest(facts)) if facts else dict(_retest_none)
        # 高开低走只筛日线：非日线不调、给 None（用户 2026-12-20 定）
        fade = indicators.gap_fade(facts) if (level == "daily" and facts) else dict(_fade_none)
        # 命中 key 分开放：retest 用 hit，gap_fade 用 hit2，避免两个形态互相覆盖
        d["hit2"] = fade["hit"]
        d["gapPct"] = fade["gapPct"]
        d["closePos"] = fade["closePos"]
        # 单周期缠论买卖点（用户选 level）：从该周期快照取本票 state，判不出给 None（ADR-0000）
        st = cl_syms.get(sym)
        d["cl_single_buy"] = (chanlun_screen.single_hit(st, "buy")
                              if isinstance(st, dict) else None)
        d["cl_single_sell"] = (chanlun_screen.single_hit(st, "sell")
                               if isinstance(st, dict) else None)
        # 二买/三买（2B/L2B、3B/L3B）：收窄到对应类买点、排除背驰，与 clSingleBuy 分开
        d["cl_three_buy"] = (chanlun_screen.single_hit(
            st, "buy", mmds=chanlun_screen.THREE_BUY_MMDS, allow_bc=False)
            if isinstance(st, dict) else None)
        d["cl_second_buy"] = (chanlun_screen.single_hit(
            st, "buy", mmds=chanlun_screen.SECOND_BUY_MMDS, allow_bc=False)
            if isinstance(st, dict) else None)
        derived[(level, sym)] = d

    # 预设 → canonical expression：前端选预设直接深拷贝，零字段转换。
    preset_expressions = {
        p.get("id"): sx.filters_to_expression(p.get("filters"))
        for p in presets if p.get("id")
    }

    # 本地形态胶囊（我们自己的派生形态，不混进对方预设文件）。
    # levelLocked="daily" 的胶囊只筛日线、前端隐藏周期选择；None 表示可切周期。
    local_screens = [
        {"id": "ema50Retest", "name": "高点回踩",
         "expression": sx.filters_to_expression({"ema50Retest": True}),
         "levelLocked": None},
        {"id": "gapFade", "name": "高开低走",
         "expression": sx.filters_to_expression({"gapFade": True}),
         "levelLocked": "daily"},
        # 单周期缠论买卖点：不置顶，用户自己选周期（复用本地周期行；levelLocked=None）
        {"id": "clSingleBuy", "name": "缠论·单周期买点",
         "expression": sx.filters_to_expression({"clSingleBuy": True}),
         "levelLocked": None},
        {"id": "clSingleSell", "name": "缠论·单周期卖点",
         "expression": sx.filters_to_expression({"clSingleSell": True}),
         "levelLocked": None},
        # 三买（3B/类三买）：只认三类买点、排除背驰；用户自选周期
        {"id": "clThreeBuy", "name": "缠论·三买(3B)",
         "expression": sx.filters_to_expression({"clThreeBuy": True}),
         "levelLocked": None},
        # 二买（2B/类二买）：只认二类买点、排除背驰；用户自选周期
        {"id": "clSecondBuy", "name": "缠论·二买(2B)",
         "expression": sx.filters_to_expression({"clSecondBuy": True}),
         "levelLocked": None},
    ]

    # 预设命中数：对方 chip 上带"(N)"。纯内存求值，28 预设实测 0.003s。
    # 用同一份清单口径（members），与筛选结果一致；不读盘、不算业务。
    preset_counts = {}
    for p in presets:
        conds = sx.legacy_to_conditions(p.get("filters"))
        n = 0
        for sym in members:
            rec = by_symbol.get(sym)
            full = rec.get("full") if isinstance(rec, dict) else None
            if not isinstance(full, dict):
                continue
            # 与筛选结果同一口径：吃统一行；传 level 与 derived（PLAN-30 §4/§5）
            if sx.evaluate_expression(scanner_row(ctx, sym, full, level, derived), conds):
                n += 1
        preset_counts[p.get("id")] = n

    # 字段可用性：按 source 分别判定——external 看快照 full 的列，local 看本地事实表末根。
    # 前端据此显示"无数据"，不填 0（ADR-0000）；无样本时 available=None（未知）。
    sample_full = next((rec.get("full") for rec in by_symbol.values()
                        if isinstance(rec, dict) and isinstance(rec.get("full"), dict)), None)
    sample_sym = next((sym for sym, rec in by_symbol.items()
                       if isinstance(rec, dict) and isinstance(rec.get("full"), dict)), None)
    sample_facts = ctx.facts(level, sample_sym) or [] if sample_sym else []
    have_ext = set(sample_full) if sample_full is not None else None
    have_loc = set(sample_facts[-1]) if sample_facts else (set() if sample_sym else None)
    def _available(rec):
        if rec.get("source") == "derived":
            return True   # 派生列恒可求值；算不出返回 None，前端按"—"显示（ADR-0000）
        if rec.get("source") == "local":
            if rec.get("shape") == "series":
                return bool(sample_facts) if sample_sym else None
            return (rec["column"] in have_loc) if have_loc is not None else None
        return (rec["column"] in have_ext) if have_ext is not None else None
    fields = {name: dict(rec, available=_available(rec)) for name, rec in fields.items()}

    use_expression = isinstance(expression, dict)
    preset = None
    use_filters = filters
    if not use_expression:
        if preset_id and not use_filters:
            preset = next((p for p in presets if p.get("id") == preset_id), None)
            if preset:
                use_filters = preset.get("filters")
        if not preset and preset_id:
            return {"error": "未知预设 %s" % preset_id}
    else:
        # expression 生效时 preset_id 只用于显示名与默认排序，不再决定筛选条件。
        if preset_id:
            preset = next((p for p in presets if p.get("id") == preset_id), None)

    rows = []
    for sym in members:
        rec = by_symbol.get(sym)
        if not isinstance(rec, dict):
            continue
        full = rec.get("full")
        if not isinstance(full, dict):
            continue
        # 统一行：按字段表 source 取值，求值/排序/展示共用（不再直接吃 full）
        row = scanner_row(ctx, sym, full, level, derived)
        row["rs"] = rec.get("rs")        # 兼容页面现有 RS 显示（bySymbol 的 rs 不在 full 里）
        if use_expression:
            hit = sx.evaluate_from_expression(row, expression)
        else:
            hit = sx.evaluate_expression(row, sx.legacy_to_conditions(use_filters),
                                         groups, group_join)
        if not hit:
            continue
        rows.append(row)

    # 排序：预设的 sort_by 优先，否则按 RS 降序；None 永远排最后
    sfield = sort_by or (preset or {}).get("sort_by") or SCANNER_DEFAULT_SORT
    sfield = sx.column_of(sfield) or sfield
    desc = (sort_order or (preset or {}).get("sort_order") or "desc") == "desc"
    rows.sort(key=lambda r: sort_key(r.get(sfield), desc))

    # 双/三周期全组合置顶信号：读全部周期快照，扫全部高→低周期对/三元组，
    # 不管用户当前选了什么周期/胶囊都常驻返回；L3 只读 ctx 快照、判据归 L2。
    all_snaps = {lv: ctx.chanlun_screen(lv) for lv in periods.order(periods.KNOWN)}
    syms_set = set(members)
    cl_pair_signals = chanlun_screen.pair_signals(all_snaps, symbols=syms_set)
    cl_triple_signals = chanlun_screen.triple_signals(all_snaps, symbols=syms_set)

    return {
        "asOf": (doc or {}).get("date"),   # 外部 RS 快照日期
        "localAsOf": (sample_facts[-1].get("asOf") or "")[:10] if sample_facts else None,  # 本地选中周期事实表日期
        "level": level,                    # 当前选中周期（前端元信息条显示）
        "clPairSignals": cl_pair_signals,  # 双周期全组合买/卖命中（顶部置顶区，常驻）
        "clTripleSignals": cl_triple_signals,  # 三周期全组合买/卖命中（顶部置顶区，常驻）
        "universe": (doc or {}).get("universe"),
        "labels": labels,                  # 展示文案唯一来源，前端零内嵌
        "defaultSort": SCANNER_DEFAULT_SORT,  # 默认排序字段唯一来源（前端不硬编码）
        "presetId": preset_id or "custom",
        "presetName": (preset or {}).get("name") if preset else "自定义筛选",
        "presets": presets,
        "presetExpressions": preset_expressions,
        "presetCounts": preset_counts,
        "localScreens": local_screens,     # 本地形态胶囊（前端点选即筛，含周期锁定口径）
        "expression": expression if use_expression else None,
        "fields": fields,
        "rows": rows,
        "total": len(rows),
        "scanned": len(members),
    }


def sort_key(value, desc):
    """None 永远排最后，不受升降序影响。数字按数值、字符串/数组按字典序。"""
    if value is None:
        return (1, 0)
    if isinstance(value, list):
        # 概念列是多值数组：按显示值（顿号连接）排序，与字符串列同一口径，
        # 不另造分支。空数组 join 成空串，等同字符串列的空值行为。
        value = "、".join(str(x) for x in value)
    if isinstance(value, str):
        # 板块/行业/形态是字符串列：-字符串会得 NaN，必须按字典序排。
        key = value.casefold()
        return (0, _ReverseStr(key) if desc else key)
    return (0, -value if desc else value)


class _ReverseStr:
    """字符串降序包装：让 __lt__ 反向，供 sorted 比较。"""

    __slots__ = ("key",)

    def __init__(self, key):
        self.key = key

    def __lt__(self, other):
        return self.key > other.key


def health_payload(ctx=None):
    """**全站共享展示数据的唯一入口。** live 与静态快照共用这一份。

    放"每个页面都要显示、且与具体某一屏无关"的全局/外部数据：
    周期表、清单、UI 文案、大盘健康、全市场 RS。
    单屏行情（价格/涨跌/梯子/CD）仍走 `brief` / `quote()`，不进这里。
    诊断字段（路径/账本大小/是否隔离）只加在 live 路由里，不写进快照。
    """
    ctx = ctx or _ctx()
    return {
        "levels": levels_view(ctx),
        "symbols": symbols_view(ctx),
        "defaultLevel": decide.default_level(),
        "ui": decide.ui_text(),
        "discipline": decide.discipline_items(),
        "g3Passed": g3_passed(),
        "marketHealth": _market_health_payload(ctx.market_health),
        "rs": _rs_payload(ctx),
    }


# ---------------------------------------------------------------------------
# 由 build() 组装（今天，现算）
# ---------------------------------------------------------------------------

def _market(ctx, b):
    """大盘成员：默认日线 + 6 周期可切（卡片复用信号池样式）。

    成员来自清单的「大盘」概念，不是写死的四只。`byLevel` 的每个周期各有
    自己的行情和 spark（CD 日起点按该周期自己的命中行），前端只做展示切换。
    """
    out = []
    view = fact_view(ctx, b)
    for sym in executor.indices(ctx):
        q = quote(view, sym)
        if q is None:
            continue
        f = view.index[(sym, "daily")]   # 显示索引（live），不读判定索引
        row = q.to_dict()
        row["level"] = "daily"
        row["byLevel"] = _card_by_level(ctx, q)
        row["blueOverYellow"] = bool(f.blueOverYellow)
        row["source"] = _source(sym, "daily")
        row["bars"] = f.bars
        out.append(row)
    return out


def _starred_rows(ctx, b, starred):
    """首页收藏区：每只已收藏的票一张卡，字段与大盘卡同构。

    名单来自 `config/starred.json`（顺序即卡片顺序）；行情仍走
    `quote` + `_card_by_level`——和信号池、概念成员、大盘是同一份，
    这里不重算任何指标。没有事实表的票跳过，不填 0、不画假卡。
    """
    if not starred:
        return []
    view = fact_view(ctx, b)
    out = []
    for sym in starred:
        q = quote(view, sym)
        if q is None:
            continue
        row = q.to_dict()
        by_level = _card_by_level(ctx, q)
        row["byLevel"] = by_level
        row["source"] = _source(sym, q.level)
        out.append(row)
    return out


def _concept_of(ctx, symbol):
    """这只票属于哪些概念。反查表挂在 ctx 上，一次请求建一次。"""
    return ctx.concept_of(symbol)


def resonance_levels(b, symbol, direction="buy"):
    """哪几个周期命中了 CD（buy/sell）。只翻译 executor 已有的结果，不重新算。

    用户口径：显示"谁加谁"（日线 + 4小时），不显示"共振 N 级"——
    级别数字没有信息量，周期组合才告诉你信号从哪来。
    """
    return (b.get("resonance") or {}).get((symbol, direction)) or []


def _cd_mark(row):
    """一根事实行的 CD 标记。只翻译 L2 已算好的 cdBuy/cdSell，不判断。"""
    buy = bool(row.get("cdBuy"))
    sell = bool(row.get("cdSell"))
    if not buy and not sell:
        return None
    sig = "both" if buy and sell else ("buy" if buy else "sell")
    return {"type": sig, "date": str(row.get("asOf") or "")[:10]}


def _card_by_level(ctx, q):
    """卡片投影：quote.periods 的数值原样 + spark/sparkCd。不重算任何指标。

    spark 与 sparkCd 同一次算出，只在卡片组装时算，
    不进 quote、不进 brief；没有数据不补假走势。

    **窗口固定为最近 60 根，不按"有没有 CD"分叉**（2026-12-09 用户定）。

    原来这里从 `ctx.window()` 命中的那根 CD 起算，没 CD 才回退 60 根。
    后果：信号池里的票必然有 CD，折线只有 1-2 个点；而普通股票有 60 个点。
    同一张卡片，进池的票看起来像"只有一个点"——用户要的是它和正常股票一样。

    CD 标记不受影响：`_cd_mark()` 仍逐根判断，命中那根照样画标记。
    只是**起点不再跟着 CD 走**，改由固定窗口决定。
    """
    out = {}
    for lv, v in q["periods"].items():
        rows = ctx.facts(lv, q["symbol"])
        tail = [r for r in rows[-60:] if r.get("close") is not None]
        spark = {
            "closes": [round(float(r["close"]), 4) for r in tail],
            "cd": [_cd_mark(r) for r in tail],
        }
        # 迷你图末点跟实时价：和卡片上的价格同一个数，盘中不出现"数字动、线不动"。
        if v.get("close") is not None and spark["closes"]:
            spark["closes"][-1] = round(float(v["close"]), 4)
        out[lv] = dict(v, spark=spark["closes"], sparkCd=spark["cd"])
    return out


def _group_watchlist_entries(raw_watchlist):
    """按 symbol 合并多周期入池记录，保留首次出现顺序。

    **合并只发生在展示层，数据层不合并。** 这是有意的分工，别把合并下沉。

    为什么数据层必须保留每周期一条（见 events.derive 的 watch 注释）：
    CD 是分周期有效的信号，60m 的 CD 只对应 60m 的穿出。池里每周期一条，
    判定层才能按 (symbol, level) 判断开仓资格，不会让 60m 的 CD 去开 daily 的仓。

    为什么展示层要合并：卡片网格 + 分段控制器已经能切周期，再按入池周期
    各出一张卡就是同一只票显示 4 遍。用户要看的是"这只票在池里"，
    而不是"这只票在 4 个周期各入过一次池"。

    卡片的入池日/判定口径取 cdDate 最晚的那条，见 `_build_watchlist_row`。
    """
    grouped = {}
    order = []
    for w in raw_watchlist:
        sym = w["symbol"]
        if sym not in grouped:
            grouped[sym] = []
            order.append(sym)
        grouped[sym].append(w)
    return order, grouped


def _build_watchlist_row(ctx, b, view, dec, sym, entries):
    """观察池行 = quote 摘要 + 池状态 + 卡片切片；不再自己算行情。

    一只票可能在多个周期各自入池（WDAY 有 4 条），池记录是**每周期一条**——
    60m 的 CD 只对应 60m 的穿出，周期不能混（交易规则）。
    但卡片只出一张，取 **cdDate 最晚**的那条作为本卡的入池日/判定口径。

    为什么取最晚（2026-12-09 用户定）：卡片上的"入池 MM-DD · N 天"问的是
    "最近一次因为哪天的 CD 进的池"。取最早会让刚入池的票显示成早就等着了
    （实测 15 只多周期票里 12 只显示偏早）。
    """
    # 显式取 cdDate 最大，不依赖 list 顺序（derive 按 cdDate 升序排，
    # 但同日期时顺序取决于 dict 遍历，不稳定）。同日取周期名兜底，结果确定。
    w = max(entries, key=lambda x: (x.get("cdDate") or "", x.get("level") or ""))
    entry = w["level"]
    q = quote(view, sym)
    if q is None:
        return None
    d = dec.get((sym, entry))

    # 周期列表 = byLevel 的 keys（有数据的全部周期）。
    # 原来另算 resonanceLevels（入池 ∪ 共振），Tab 现在统一只读 byLevel，
    # 那个字段只剩文案计数用，已收口删除——不再维护第二份周期列表。
    by_level = _card_by_level(ctx, q)

    # 默认视图取入池周期自己的数值（仍来自 quote.periods，不另算）；
    # chg 例外：仍是日线口径（quote 的 main 就是 daily）。
    row = q.to_dict()
    src = row["periods"].get(entry) or {}
    row["level"] = entry
    row.update({
        "close": src.get("close"), "blueUpper": src.get("blueUpper"),
        "blueLower": src.get("blueLower"), "position": src.get("position"),
        "distBlueUpper": src.get("distBlueUpper"), "asOf": src.get("asOf"),
        "cdDate": w.get("cdDate"), "days": w.get("days"),
        "lifecycleUsed": bool(w.get("lifecycleUsed")),
        # 这次入池的身份 + 该卡全部周期的身份：展示层按 eventId 隐藏，不按 symbol。
        "eventId": w.get("eventId"),
        "entryEvents": [{"level": x["level"], "eventId": x.get("eventId")}
                        for x in entries],
        "byLevel": by_level,
        "spark": by_level.get(entry, {}).get("spark") or [],
        "inPool": True,
        "action": d.action if d else "none",
        "reason": d.reason if d else None,
        "reasonText": decide.REASONS.get(d.reason, "") if d else "仅观察",
        "canOpen": bool(d and d.action == "open"),
    })
    return row


def starred_doc():
    """收藏清单的**原始文档**（`config/starred.json` 的完整内容）。

    条目有两种写法：

        "US.ISRG"                                   收藏，抓默认周期集
        {"code": "US.LITE", "extraPeriods": ["15m"]} 收藏 + 多看一层

    **写操作要拿这一份再存回去**，不能用 `starred_symbols()` 的结果写回——
    那会把对象条目压成纯字符串，`extraPeriods` 就丢了。
    """
    path = paths.starred_path()
    if not os.path.exists(path):
        return []
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError):
        return []
    return doc if isinstance(doc, list) else []


def hidden_ids():
    """信号池隐藏清单（`config/hidden.json`）的**唯一读取实现**。

    **为什么是展示意图、不写 `watch_remove`（2026-12-08 定案；后来人别改回去）**

    用户要的是"界面上不想看到它"，不是"不再跟踪这只票"。这两件事在账本上
    后果完全不同：

    - `watch_remove` 是 PRD 4.6 的账本操作：终结 `watch_add` 生命周期、决定
      "能不能开新仓"、必须填 reason 留痕（架构 6.2）。那是"彻底放弃"，不是
      "暂时不看"。它一行没删，仍在 `/api/events`，供真正不再跟踪时用。
    - 按 **eventId** 记、不是按 symbol：按 symbol = 永久拉黑；下一次 CD 是新的
      watch_add、新编号，不在名单里 → 信号池自己回来（用户明确要求"不能永远
      回不来"）。新信号 = 新一天的 CD（writer 幂等键含 date），同一天同票同周期
      本来就不会写第二条，这是既有口径，不是这次引入的。
    - 不进 `starred.json`：收藏和显隐过滤正交，一个文件两个职责迟早分叉。
    - 不放浏览器本地：换设备就丢，且页面数据必须从读模型出（分层边界）。

    完整契约见 `tests/test_hidden_api.py`；过滤实现见 `visible_watch_entries()`，
    写入口见 `app.api_hidden()`。
    """
    path = paths.hidden_path()
    if not os.path.exists(path):
        return set()
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError):
        return set()
    if not isinstance(doc, list):
        return set()
    return set(x for x in doc if isinstance(x, str) and x)


def starred_code(item):
    """收藏条目 → 代码。字符串直接返回，对象取 code，认不出返回 None。"""
    if isinstance(item, str):
        return item
    if isinstance(item, dict):
        code = item.get("code")
        return code if isinstance(code, str) else None
    return None


def starred_symbols():
    """收藏清单（`config/starred.json`）的**唯一读取实现**。

    收藏是展示意图：哪些票进首页收藏区。不进判定、不产生事件、**不置顶**
    （2026-12-08 取消）。
    `GET /api/starred`、`POST /api/starred` 的读取、
    观察池排序、收藏区都从这里取，不各自 open 一遍。

    **两种条目都认**（2026-12-07 改）：
    原来这里是 `[s for s in doc if isinstance(s, str)]`，会把对象条目
    静默丢掉——收藏了 `{"code": "US.LITE", ...}` 的票，页面上星标消失，
    而且不报错。现在统一取 `code`，两种写法都能收藏。
    """
    out = []
    for item in starred_doc():
        code = starred_code(item)
        if code and code not in out:
            out.append(code)
    return out


def starred_extra_periods():
    """收藏票额外要抓的周期 → `{code: [周期]}`。**多数票没有条目。**

    这是"少数按我的秩序来"的入口：只有收藏的票能追加周期，
    没收藏的票一律抓默认周期集。

    只能追加、不能替换——替换会让那只票少一层周期，
    共振判定会静默变成"没信号"。
    """
    out = {}
    for item in starred_doc():
        if not isinstance(item, dict):
            continue
        code = starred_code(item)
        extra = item.get("extraPeriods")
        if not code or not isinstance(extra, list):
            continue
        got = [p for p in extra if isinstance(p, str)]
        if got:
            out[code] = got
    return out


def starred_opend():
    """（**PLAN-13 专用**）要抓盘中 K 线的收藏票 code 列表（`useOpenD: true`）。

    跟 `starred_symbols()` / `starred_extra_periods()` 同一模具：收藏清单是唯一来源。
    只挂收藏——没收藏的票不许开 OpenD。

    PLAN-20 停掉了 K 线 tick 的调用，当前**没有消费者**；保留是因为 PLAN-13 实施时
    `_opend_kline_tick()` 要靠它决定抓哪些票。别当它已废弃。
    """
    out = []
    for item in starred_doc():
        if not isinstance(item, dict) or not item.get("useOpenD"):
            continue
        code = starred_code(item)
        if code and code not in out:
            out.append(code)
    return out


def visible_watch_entries(entries, hidden):
    """按 eventId 过滤掉被隐藏的入池信号。

    藏的是"这一次信号"，不是这只票：下一次 CD 是新的 watch_add、新编号，
    不在 hidden 里 → 自动回到信号池。这是展示层口径，不碰账本。
    为什么不写 `watch_remove`：理由只写在 `hidden_ids()`，不在这里重复。
    """
    return [w for w in entries
            if not (w.get("eventId") and w["eventId"] in hidden)]


def _watchlist(ctx, b):
    """观察池每一行 + 可切换的各周期行情。

    共振列列出的是「近 5 日窗口内出过同方向 CD」的周期。点某个周期切整行
    行情时，前端必须用**那个周期自己的数据**，不能拿入池周期的数字改个标签——
    所以这里把每个共振周期的行情一次给全（`byLevel`），前端只做展示切换。
    `byLevel` 只含有数据的周期：没有就是没有，不填 0、不补假数据。

    收藏状态不在行内——前端从全局收藏清单读（2026-12-08 取消收藏置顶，
    收藏只决定进不进收藏区，不影响行序、不进判定）。

    隐藏按 eventId 过滤入池记录：藏掉的是"这一次信号"，不是这只票。
    下一次 CD 是新入池事件、新编号，自然不在此列 → 信号池自己回来。
    """
    ctx = ctx or _ctx()
    dec = {(d.symbol, d.level): d for d in b["decisions"]}

    raw = visible_watch_entries(b["state"]["watchlist"], hidden_ids())
    order, grouped = _group_watchlist_entries(raw)
    view = fact_view(ctx, b)
    rows = [_build_watchlist_row(ctx, b, view, dec, sym, grouped[sym])
            for sym in order]
    return [r for r in rows if r]


def _concepts(ctx=None):
    """按**子类**分行统计每个周期窗口内的 CD 命中。

    口径（2026-12-05 PRD 5.6 + 2026-12-06 全周期）：
    1. 不跨子类合并。"比特币·挖矿"和"比特币·交易/持有"不是一件事。
    2. **窗口 = 5 个交易日**，不是"今天这一根"。
       CD 平均 65 根才出现一次，只看今天会漏掉 92%。
    3. **每个周期独立统计**：共振早就按事实表里的全部周期数了，
       概念卡原来只看 daily 一个周期，其它周期明明有 CD 却看不见。
    4. 分母是**有数据的成员**，不是全部成员。
       缺数据会压低比例导致永不触发，所以分母要诚实。

    **数据从事实表数，不从 signals 反推。**
    signals 只含"今天这一根"的 CD，用它算窗口必然错。
    窗口口径只有一份实现：`ctx.window_hits()`，这里不自己切窗口。
    """
    ctx = ctx or _ctx()
    levels = known_levels(ctx)
    out = []
    for cname, sub, syms in ctx.by_subconcept():
        hits, have, avg_chg = _subconcept_stats(ctx, syms, levels)
        out.append({
            "concept": cname, "sub": sub,
            "members": len(syms),
            "haveData": have,
            "cdByLevel": hits,
            "chg": avg_chg,
        })
    return out


def _subconcept_stats(ctx, syms, levels):
    """单个子类：各周期 5 日 CD 命中 + 日线等权涨跌。

    `cdByLevel` 只有有命中的周期才有值；CD 比例的分母是"有日线事实的成员"
    （`have`）——只有快照、没有日线事实的成员不能算进去，否则稀释 CD 比例。
    涨跌另用 `chg_n` 计数：快照优先（全标的实时），没有快照回 REST；
    只有快照、没有日线事实的成员也计入涨跌分母。
    窗口口径只有一份实现：`ctx.window_hits()`，这里不自己切窗口。
    """
    hits = {}
    have = 0
    chg_sum = 0.0
    chg_n = 0
    quotes = ctx.quotes
    for sym in syms:
        for lv in levels:
            has_buy, has_sell = ctx.window_hits(lv, sym)
            if not (has_buy or has_sell):
                continue
            cell = hits.setdefault(lv, {"buy": 0, "sell": 0})
            if has_buy:
                cell["buy"] += 1
            if has_sell:
                cell["sell"] += 1

        rows = _facts(ctx, "daily", sym)
        if rows:
            have += 1
        snap = quotes.get(sym)
        if snap and snap.get("chgPct") is not None:
            chg = snap["chgPct"]           # 全标的实时
        elif rows:
            chg = rows[-1].get("chg")      # 没快照回日线 REST
        else:
            chg = None
        if chg is not None:
            chg_sum += float(chg)
            chg_n += 1
    return hits, have, (round(chg_sum / chg_n, 2) if chg_n else None)


def _account(b):
    """账户快照。

    这三个数都是加总，不含判断（判断在 decide）。放在读模型里是因为
    账本页和观察台都要看，但谁都不该自己再算一遍。

    `openCost` 用成本不用市值：现金 = 本金 − 持仓成本 + 已实现，
    这样四个数能对上（用市值的话，"占用 + 现金 ≠ 本金"）。
    """
    params = b["params"]
    capital = params["capital"]
    t = _account_totals(b["state"]["positions"], b["state"]["ledger"])
    return {
        "capital": capital,
        "positionSize": params["positionSize"],
        "openCost": t["openCost"],
        "openFee": t["openFee"],
        "realized": t["realized"],
        "fees": t["fees"],
        "cash": round(capital - t["openCostRaw"] - t["openFeeRaw"] + t["realizedRaw"], 2),
        "openCount": t["openCount"],
        "closedCount": t["closedCount"],
    }


def _account_totals(positions, ledger):
    """账户加总：今日与历史各组装自己的 capital/cash，但加总只有这一份。

    `openCost` 用成本不用市值：现金 = 本金 − 持仓成本 + 已实现。
    持仓的买入佣金也算已花出去的钱（否则"现金 − 占用 = 本金"对不上）；
    已平仓那部分佣金已经含在 pnl 里，不重复扣。
    """
    open_cost = sum((p.get("qty") or 0) * (p.get("entry") or 0) for p in positions)
    open_fee = sum(p.get("fee") or 0 for p in positions)
    realized = sum((r.get("pnl") or 0) for r in ledger)
    fees = round(sum((r.get("fee") or 0) for r in ledger) + open_fee, 2)
    return {
        "openCost": round(open_cost, 2), "openCostRaw": open_cost,
        "openFee": round(open_fee, 2), "openFeeRaw": open_fee,
        "realized": round(realized, 2), "realizedRaw": realized,
        "fees": fees,
        "openCount": len(positions), "closedCount": len(ledger),
    }


def _actions(b):
    """今天机器人想做什么。快照要回答"它干了什么、放弃了什么"。

    只搬 Decision，不重新判。skip 分两层给：
    - `skipped`：按原因汇总（扫一眼用）
    - `skippedDetail`：逐只列（`reason + symbol + level + rank + quotaRemain`），
      以 reason ∈ executor.SKIP_WRITE_REASONS（被放弃的那三个）为口径，
      PRD「放弃了哪几只」靠它。
    L3 / 快照页只渲染，不许在这里二次筛。
    """
    opens, closes, skip_by, skip_detail = [], [], {}, []
    for d in b["decisions"]:
        if d.action == "open":
            opens.append({"symbol": d.symbol, "level": d.level,
                          "price": d.price, "concept": d.concept,
                          "detail": d.detail})
        elif d.action == "close":
            closes.append({"symbol": d.symbol, "level": d.level,
                           "price": d.price, "tradeId": d.tradeId,
                           "detail": d.detail})
        else:
            skip_by[d.reason] = skip_by.get(d.reason, 0) + 1
            if d.reason in executor.SKIP_WRITE_REASONS:
                skip_detail.append({
                    "symbol": d.symbol, "level": d.level, "reason": d.reason,
                    "rank": d.rank, "quotaRemain": d.quotaRemain,
                    "concept": d.concept, "price": d.price, "detail": d.detail,
                })
    return {
        "open": opens,
        "close": closes,
        "skipped": [{"reason": k, "count": v}
                    for k, v in sorted(skip_by.items(), key=lambda kv: -kv[1])],
        "skippedDetail": skip_detail,
    }


@dataclass(frozen=True)
class FactView:
    """quote 的唯一输入：某时点的事实索引 + 三个取值来源。

    今天和归档都必须构造它；`quote` 不再接受 `(ctx, b)`，
    所以“另写一套行”没有入口。
    """
    index: dict
    by_symbol: dict
    window_hits: Any
    name_of: Any
    concepts_of: Any
    default_level: str
    quotes: Any = None


def fact_view(ctx, b):
    """今天的事实视图：索引就是 REST 事实索引，窗口/名字/概念/快照来自 ctx。

    价格/涨跌的实时值在 `quote()` 里从 `quotes` 叠加；索引本身恒 REST，
    窗口 CD 也恒 REST（离散事件和账本同源）。`by_symbol` 是 index 按票分桶，
    ctx 上只建一次，供 `quote()` 按票取周期，不再每次扫全量 index。
    """
    return FactView(index=b["fact_index"],
                    by_symbol=ctx.fact_index_by_symbol(b["fact_index"]),
                    window_hits=ctx.window_hits,
                    name_of=ctx.symbol_name, concepts_of=ctx.concept_of,
                    default_level=decide.default_level(), quotes=ctx.quotes)


@dataclass(frozen=True)
class Quote:
    """行情摘要的唯一实体。

    frozen：谁都不能原地改共享对象；投影要加字段，先 `to_dict()` 复制。
    唯一构造器是 `quote()`——第二份实现没有入口。
    """
    symbol: str
    name: str
    concepts: Any
    level: str
    close: Any
    chg: Any
    chg20: Any
    chg60: Any
    distHigh: Any
    pct250: Any
    blueUpper: Any
    blueLower: Any
    yellowUpper: Any
    yellowLower: Any
    position: Any
    distBlueUpper: Any
    asOf: Any
    periods: dict
    priceAsOf: Any = None

    def to_dict(self):
        return asdict(self)

    # 只读的 dict 兼容：老代码可以继续 q["periods"]，但 q["x"] = ... 会直接报错。
    def __getitem__(self, key):
        return getattr(self, key)

    def get(self, key, default=None):
        return getattr(self, key, default)

    def keys(self):
        return asdict(self).keys()


def quote(view, sym):
    """标的摘要：**唯一实体**。身份 + 行情 + 位置 + 距离 + 时间 + 多周期 CD。

    三个投影（brief 行 / 观察池行 / 概念成员行）都从这里取，不再各自算。
    唯一输入是 `FactView`——今天和归档走同一个入口。
    字段命名全站统一：blueUpper / blueLower（无 blueUp / blueDn 别名）。
    """
    idx = view.index
    # **这只票实际有哪些周期，就显示哪些**（2026-12-07 改）。
    #
    # 原来按 `periods.order(periods.KNOWN)` 遍历再过滤，于是追加周期
    # （收藏票的 15m）永远进不来——它不在 KNOWN 里。
    # 现在从 idx 里取这只票真实有的周期：有才显示，没有就不显示。
    levels = periods.order(view.by_symbol.get(sym, {}))
    if not levels:
        return None
    default = view.default_level
    main_level = default if default in levels else levels[0]
    main = idx[(sym, main_level)]
    facts = {lv: idx[(sym, lv)] for lv in levels}
    # 实时快照：价格/涨跌/价格时刻直接取；位置与距离**用实时价 + REST 梯沿重算**
    # （位置是判断、距离是派生算术，归 L3；梯沿是 L2 指标，恒 REST）。
    # 代价：梯沿本身盘中也会漂移，用收盘梯沿 + 现价判出的位置会有偏差，收盘归位。
    snap = (view.quotes or {}).get(sym)
    live_price = snap.get("price") if snap else None
    live_chg = snap.get("chgPct") if snap else None
    price_as_of = snap.get("asOf") if snap else None

    def _pos_dist(f, live):
        """(位置, 距沿%)。**L3 不算，只搬运。**

        没有快照 → 原样用 REST 事实（L2 已算好，L3 再算一遍没有意义，
        还会因舍入产生跨层不一致）。
        有快照 → 交给 L2 的 `scan.project()`：注意 L3 不做比较、不选基准、
        不算百分比，只把"价"和"事实"递过去、把结果拿回来。
        """
        if live is None:
            return f.position, f.distBlueUpper
        return scan.project(f, live)

    per = {}
    for lv in levels:
        f = facts[lv]
        has_buy, has_sell = view.window_hits(lv, sym)
        price = live_price if live_price is not None else f.close
        pos, dist = _pos_dist(f, live_price)
        per[lv] = {
            "asOf": f.asOf,
            "close": price,
            "blueUpper": f.blueUpper, "blueLower": f.blueLower,
            "position": pos, "distBlueUpper": dist,
            # CD 状态只有这一对布尔，不再有 cd 单值（2026-12-08 收口）。
            # 同周期既有抄底又有卖出时两个都真——各消费方按三态展示，
            # 不许再压成一个值把 sell 吞掉。
            # 和 cdBuyLevels/cdSellLevels 同源（ctx.window_hits），但形状不同：
            # 这里是"这个周期的状态"，那边是"这只票哪些周期命中"。
            "cdBuy": bool(has_buy), "cdSell": bool(has_sell),
        }
    main_price = live_price if live_price is not None else main.close
    main_pos, main_dist = _pos_dist(main, live_price)
    return Quote(
        symbol=sym, name=view.name_of(main_level, sym),
        concepts=view.concepts_of(sym), level=main_level,
        close=main_price,
        chg=live_chg if live_chg is not None else main.chg,
        chg20=getattr(main, "chg20", None), chg60=getattr(main, "chg60", None),
        distHigh=getattr(main, "distHigh", None), pct250=getattr(main, "pct250", None),
        blueUpper=main.blueUpper, blueLower=main.blueLower,
        yellowUpper=getattr(main, "yellowUpper", None),
        yellowLower=getattr(main, "yellowLower", None),
        position=main_pos, distBlueUpper=main_dist,
        asOf=main.asOf, periods=per, priceAsOf=price_as_of,
    )


def brief(ctx, b, symbols=None):
    """观察台简表 = quote 的列表投影，只负责挑选和排序。

    **唯一列表投影**：全部标的摘要只从这里出；侧边栏/表格只做字段选择。
    按站上蓝梯的周期数降序；判据是 `periods[lv].position == 2`（来自 L2 Fact）。
    同数保持清单顺序（稳定排序）。
    """
    symbols = symbols if symbols is not None else ctx.watch_symbols
    view = fact_view(ctx, b)
    rows = [r for sym in symbols for r in [quote(view, sym)] if r]

    def above_count(r):
        return sum(1 for v in r["periods"].values() if v and v["position"] == 2)

    rows.sort(key=lambda r: -above_count(r))
    return [r.to_dict() for r in rows]


# 详情页左侧可筛列表：一级 screen → (短名, side, mmds, allow_bc)，与筛选器胶囊同源
# 判据归 chanlun_screen.hit_levels（复用 single_hit），列表投影归 brief() 唯一实现。
_SIDEBAR_SCREENS = {
    "clSecondBuy": ("二买2B", "buy", chanlun_screen.SECOND_BUY_MMDS, False),
    "clThreeBuy": ("三买3B", "buy", chanlun_screen.THREE_BUY_MMDS, False),
    "clSingleBuy": ("买点", "buy", None, True),
    "clSingleSell": ("卖点", "sell", None, True),
}
_LV_SHORT = {"weekly": "周", "daily": "日", "4h": "4h", "2h": "2h",
             "60m": "60m", "30m": "30m"}


def sidebar_list(ctx=None, screen="", period="all", date=None):
    """详情页左侧列表：按缠论胶囊跨周期筛出命中票 + 每票命中周期列表。

    screen 空 → 全部标的（brief 全量，无 hit_levels）。
    period="all" → 任一周期命中即入列；否则只留命中该周期的票。
    每行附 `hit_levels`（该票命中的全部周期，高→低），供前端行内徽章标注。
    `screens` / `levels` / `lv_short` 由后端下发，前端零内嵌文案。
    """
    ctx = ctx or _ctx(date)
    b = ctx.build()
    all_rows = brief(ctx, b)
    snaps = {lv: ctx.chanlun_screen(lv) for lv in periods.order(periods.KNOWN)}
    avail_levels = [lv for lv in periods.order(periods.KNOWN) if snaps[lv]]
    screens = [{"id": "", "name": "全部标的"}] + [
        {"id": sid, "name": spec[0]} for sid, spec in _SIDEBAR_SCREENS.items()
    ]
    meta = {"screens": screens, "levels": avail_levels, "lv_short": _LV_SHORT}

    spec = _SIDEBAR_SCREENS.get(screen)
    if spec is None:
        return dict(meta, screen="", period="all", rows=all_rows)

    _, side, mmds, allow_bc = spec
    hits = chanlun_screen.hit_levels(snaps, side, mmds=mmds, allow_bc=allow_bc)
    if period != "all":
        hits = {sym: lvs for sym, lvs in hits.items() if period in lvs}

    # 保持 brief 的排序（站上蓝梯周期数降序），只投影命中的票
    rows = []
    for r in all_rows:
        lvs = hits.get(r["symbol"])
        if lvs:
            row = dict(r)
            row["hit_levels"] = lvs
            rows.append(row)
    return dict(meta, screen=screen, period=period, rows=rows)


def _anomalies(rows):
    """补上 id / resolved。P4-a 只显示，不处理。"""
    out = []
    for i, a in enumerate(rows):
        out.append({
            "id": "an-%03d" % (i + 1),
            "kind": a.get("kind"),
            "symbol": a.get("symbol"),
            "level": a.get("level"),
            "symbols": a.get("symbols"),
            "detail": a.get("detail"),
            "resolved": False,
        })
    return out


def _payload(ctx, b):
    # 收藏清单读一次：信号池卡片按钮状态与收藏区用的是同一份。
    starred = starred_symbols()
    return {
        "date": b["today"],
        "asOf": b["as_of"],
        # 这一屏是什么时候生成的（美东）。前端拿它显示"已刷新 HH:MM:SS"。
        "refreshedAt": b.get("observed_at"),
        "paramsVersion": b["version"],
        "runId": b["runId"],
        "scope": b["scope"],
        "archived": False,
        "g3Passed": g3_passed(),
        "eventsCount": len(ctx.events),
        "market": _market(ctx, b),
        "watchlist": _watchlist(ctx, b),
        "starred": _starred_rows(ctx, b, starred),
        "positions": [_with_text(p) for p in b["state"]["positions"]],
        "ledger": [_with_text(x) for x in b["state"]["ledger"]],
        "account": _account(b),
        "concepts": _concepts(ctx),
        "actions": _actions(b),
        "anomalies": _anomalies(b["anomalies"]),
        "brief": brief(ctx, b),
        "gaps": _gaps(b),
        # 全市场 CD 广度序列（展示用，不进判定）。事实表一更新下次请求就是新的。
        "cdBreadth": ctx.cd_breadth,
        # 日期条：最近 10 个交易日（最新在前）。前端据此渲染"回看"按钮。
        "recentDates": recent_dates(ctx, 10),
        "isToday": True,
    }


def _with_text(row):
    """给账本 / 持仓行补人话。

    码在 events（_pair / _buy_side 只搬不解释），中文表在 decide.REASONS。
    翻译只发生在这里一处：两处各翻一遍，三个月后一定有一处忘了改。
    """
    out = dict(row)
    out["buyReasonText"] = decide.REASONS.get(row.get("buyReason"),
                                              row.get("buyReason") or "")
    out["closeReasonText"] = decide.REASONS.get(row.get("reason"),
                                                row.get("reason") or "")
    return out


def _gaps(b):
    out = []
    if b["gaps"]:
        out.append("%d 只标的没算出（%s）"
                   % (len(b["gaps"]), next(iter(b["gaps"].values()))))
    # 周期过期由 anomaly 清单如实展示（哪个周期、停在哪、本周期不开不平）。
    # 这里不再用整轮 latest 另拼一句"全市场…本轮不开不平"——它与事实矛盾
    # （只有过期周期停摆，别的周期照常开平），且与 anomaly 重复。
    return out


# ---------------------------------------------------------------------------
# 历史：只读落盘，不重算
# ---------------------------------------------------------------------------

def _events_until(ctx, date):
    """截到某天（含）为止的事件。

    `derive()` 不会自己按日期过滤，它只是拿 as_of 当"多少天"的基准。
    要回看某天的持有状态，必须先把事件截断——这是"读当时的状态"，
    和"用今天的代码重算当时的判断"是两件事，PRD 3.5.1 只禁止后者。
    """
    return ctx.events_until(date)


def _payload_from_archive(ctx, date):
    """历史读模型：**全部由事件流还原**，不依赖任何"按日期归档"的产物。

    为什么这样改（2026-12-05）：
    原来这里调 `store.load_facts(date)`——那个函数**从来不存在**，
    历史分支从没跑通过，点任何历史日期都会 AttributeError。

    而且"按日期归档 facts"这个设计本身是多余的：
    **信号池的状态就是事件**（watch_add / watch_remove / open / close）。
    事件流已经按 `date` 记了每条，截断到某一天就能还原那天的状态，
    不需要再存一份快照。

    这里只做两件事：
      1. `events.derive(截断后的事件, as_of=date)` → 那天的观察池/持仓/账本
      2. 行情数字从**今天的事实表**里取（历史 Bar 不会变，见下）

    **行情数字可以取今天的**：事实表是"一根 Bar 一行、永不修改"，
    2026-12-01 那根日线的梯子今天算、明天算都一样。
    所以历史页不需要"当天的快照文件"，直接读事实表里 asOf <= date 的最后一行。

    **判定（action/reason）留空**：那是当时的判断，当时没落盘，补就是编。
    """
    # 截断**一次**：derive 和 eventsCount 用的是同一份事件，读两遍只是白读。
    evs = _events_until(ctx, date)
    st = ctx.derive(evs, as_of=date)
    t = _account_totals(st["positions"], st["ledger"])

    # 每只票在 date 当天（或之前最近一根）的事实。
    # 记下结果而不是重算：同一只票可能既是观察池成员又在 market 里查过。
    # None 也要记住（"确认没有"也是结论）。
    fact_index = {}
    archive_gaps = []

    def _fact_at(symbol, level):
        key = (symbol, level)
        if key in fact_index:
            return fact_index[key]
        rows = [r for r in ctx.facts(level, symbol)
                if (r.get("asOf") or "")[:10] <= date]
        row = rows[-1] if rows else None
        fact = None
        if row is not None:
            try:
                fact = ctx.as_fact(level, symbol, row)
            except (TypeError, KeyError, ValueError):
                # 老行缺字段：如实报缺口，不抛 500。
                archive_gaps.append("%s %s 的事实行缺字段（%s）"
                                    % (symbol, level, row.get("asOf") or "?"))
        fact_index[key] = fact
        return fact

    # 历史页的 CD 当时没落盘：窗口来源明确返回空，不拿今天的信号冒充。
    # 行情字段仍走唯一的 quote 实体，和今日页同口径。
    view = FactView(index=fact_index,
                    by_symbol=ctx.fact_index_by_symbol(fact_index),
                    window_hits=lambda _lv, _sym: (False, False),
                    name_of=ctx.symbol_name,
                    concepts_of=ctx.concept_of,
                    default_level="daily",
                    quotes={})   # 归档页恒 REST，不给实时价

    # 大盘：成员来自清单里配置的那个概念（名字在 intent.json）
    market = []
    for sym in executor.indices(ctx):
        f = _fact_at(sym, "daily")
        if not f:
            continue
        row = quote(view, sym).to_dict()
        row.update({
            "level": "daily",
            "blueOverYellow": bool(f.blueOverYellow),
            "source": _source(sym, "daily"),
            "bars": f.bars,
        })
        market.append(row)

    watchlist = []
    for w in st["watchlist"]:
        sym, entry = w["symbol"], w["level"]
        _fact_at(sym, entry)
        day_f = _fact_at(sym, "daily")   # 涨跌取日线，和观察台当天口径一致
        q = quote(view, sym)
        if q is None:
            # 没数据也要有行（否则页面没法移除它）——只给身份字段。
            row = {"symbol": sym, "level": entry,
                   "concepts": _concept_of(ctx, sym),
                   "close": None, "chg": None,
                   "blueUpper": None, "blueLower": None,
                   "distBlueUpper": None, "position": None, "asOf": None}
        else:
            row = q.to_dict()
            src = row["periods"].get(entry) or {}
            row.update({
                "level": entry, "chg": day_f.chg if day_f else None,
                "close": src.get("close"), "blueUpper": src.get("blueUpper"),
                "blueLower": src.get("blueLower"), "position": src.get("position"),
                "distBlueUpper": src.get("distBlueUpper"),
                "asOf": src.get("asOf"),
            })
        # 归档页的 spark 与实时卡片同口径：固定最近 60 根（截至该日期），
        # 不从 CD 日起算。理由同 _card_by_level——进过池的票不该只有 1-2 个点。
        # `upto=date` 保留：归档看的是那天为止的数据，不能画到今天。
        hist = [r for r in ctx.facts(entry, sym)
                if r.get("asOf") and r["asOf"][:10] <= date
                and r.get("close") is not None]
        tail = hist[-60:]
        spark = {
            "closes": [round(float(r["close"]), 4) for r in tail],
            "cd": [_cd_mark(r) for r in tail],
        }
        row.update({
            "cdDate": w.get("cdDate"), "days": w.get("days"),
            "lifecycleUsed": bool(w.get("lifecycleUsed")),
            "resonance": w.get("resonance"),
            "spark": spark["closes"], "sparkCd": spark["cd"],
            # 判定当时没落盘 → 留空，不补
            "action": "none", "reason": None,
            "reasonText": "该日判定未落盘", "canOpen": False,
        })
        watchlist.append(row)

    return {
        "date": date,
        "asOf": max((m["asOf"] for m in market), default=None),
        "paramsVersion": None,
        "runId": None,
        "scope": "archive",
        "archived": True,
        "g3Passed": g3_passed(),
        "eventsCount": len(evs),
        "market": market,
        "watchlist": watchlist,
        "positions": [_with_text(p) for p in st["positions"]],
        "ledger": [_with_text(x) for x in st["ledger"]],
        "account": {
            "capital": None, "positionSize": None,
            "openCost": t["openCost"],
            "openFee": t["openFee"],
            "realized": t["realized"],
            # 口径与今日一致：平仓佣金在 pnl 里、持仓买入佣金另算。
            "fees": t["fees"],
            "cash": None,
            "openCount": t["openCount"],
            "closedCount": t["closedCount"],
        },
        "concepts": [],
        "actions": {"open": [], "close": [], "skipped": []},
        "anomalies": st.get("anomalies") or [],
        "brief": [],
        "gaps": archive_gaps + [
            "历史页 = 截断到该日的事件流 + 事实表里 asOf ≤ 该日的最后一根",
            "action/reason 当时未落盘，历史页留空，不补判",
        ],
        # 全市场 CD 广度是全历史统计，与回看哪天无关（前端可在图里竖线标当天）。
        "cdBreadth": ctx.cd_breadth,
        "recentDates": recent_dates(ctx, 10),
        "isToday": False,
    }


def _resolve_concept_members(ctx, name, sub=None):
    """概念成员清单：子类不合并；清单正文已在 ctx 里，不再读盘。"""
    all_members = ctx.members(name)
    if sub:
        raw = ctx.watchlist_raw.get(name) or {}
        all_members = list((raw.get("subs") or {}).get(sub) or [])
    if not all_members:
        raise KeyError(name)
    return all_members


def _empty_member_row(sym):
    """概念成员行只存**成员状态**；行情字段按 symbol 从 `daily.brief` 取。

    没有数据的成员也要有一行（否则页面没法移除它），状态全为空。
    """
    return {
        "symbol": sym, "haveData": False,
        "inPool": False, "cdDate": None, "days": None,
        "cdBuyLevels": [], "cdSellLevels": [], "byLevel": {},
        "action": "none", "reason": None,
        "reasonText": "仅观察", "canOpen": False,
    }


def _build_concept_member_row(ctx, b, view, dec, pool, sym, level):
    """概念成员行 = 成员状态 + `byLevel` 卡片切片。

    quote 只用来产出 `byLevel`（它带 spark）；行情摘要本身不再逐行内嵌，
    前端按 symbol 从 `daily.brief` 查——同一个 quote 字段全屏只存一份。
    """
    row = _empty_member_row(sym)
    q = quote(view, sym)
    if q is None:
        return row
    w = pool.get((sym, level)) or {}
    d = dec.get((sym, level))
    by_level = _card_by_level(ctx, q)
    row["haveData"] = True
    row.update({
        "inPool": bool(w), "cdDate": w.get("cdDate"), "days": w.get("days"),
        "cdBuyLevels": resonance_levels(b, sym, "buy"),
        "cdSellLevels": resonance_levels(b, sym, "sell"),
        "byLevel": by_level,
        "action": d.action if d else "none",
        "reason": d.reason if d else None,
        "reasonText": decide.REASONS.get(d.reason, "") if d else "仅观察",
        "canOpen": bool(d and d.action == "open"),
    })
    return row


def concept_detail(name, sub=None, days=10, ctx=None, brief_rows=None):
    """概念详情页：**该概念最近 10 个交易日的 CD 信号 + 黄蓝梯子情况**。

    为什么要这个页面（2026-12-05 用户定）：
    首页的概念卡片只显示"现在有多少成员出 CD"——那是**一个数**。
    点进去要看的是"这个板块最近十天在干什么"，那是**一条时间线**。

    三块内容，各回答一个问题：

    | 块 | 回答 | 数据 |
    |---|---|---|
    | 成员 × 日期 的 CD 矩阵 | 哪天有几只出信号 | 事实表 cdBuy/cdSell |
    | 每只成员当前的梯子位置 | 站上 / 带内 / 跌破 | 事实表 position |
    | 板块整体状态 | 今天几只站上、几只跌破 | 上一条的汇总 |

    **口径**：
    - 只看 daily 级别。概念是"板块级资金在动"，用日线看趋势；
      30m 看的是盘中噪音，不适合判断"板块在不在动"。
    - 子类不合并（挖矿和交易所不是一件事）。
    - 分母是**有数据的成员**，不是全部成员。
    """
    ctx = ctx or _ctx()
    level = "daily"
    all_members = _resolve_concept_members(ctx, name, sub)

    # CD 视图统一 5 日窗口、全周期，直接取 executor 已算好的 resonance_map。
    # 不再单独算 10 日 daily 矩阵——那是重复计算，且口径和共振不一致。
    b = ctx.build()
    view = fact_view(ctx, b)
    dec = {(d.symbol, d.level): d for d in b["decisions"]}
    pool = {(w["symbol"], w["level"]): w for w in b["state"]["watchlist"]}
    rows_out = [_build_concept_member_row(ctx, b, view, dec, pool, sym, level)
                for sym in all_members]

    # 成员行情只有 `daily.brief` 一份。调用方（overview / 快照）把本轮已经
    # 算好的 brief 传进来，这里按成员过滤；独立调用时自己取一次，口径相同。
    if brief_rows is None:
        brief_rows = brief(ctx, b, all_members)
    member_set = set(all_members)
    member_brief = [r for r in brief_rows if r.get("symbol") in member_set]
    brief_by_sym = {r["symbol"]: r for r in member_brief}

    have = [r for r in rows_out if r["haveData"]]
    # 板块整体：只数有数据的成员，分母诚实。
    # buyHits/sellHits = 有 CD 的成员数（口径和共振一致，5日窗口全周期）。
    # 位置来自 brief，成员状态里不再重复存 quote 字段。
    summary = {
        "members": len(all_members),
        "haveData": len(have),
        "above": sum(1 for r in have
                     if (brief_by_sym.get(r["symbol"]) or {}).get("position") == 2),
        "inside": sum(1 for r in have
                      if (brief_by_sym.get(r["symbol"]) or {}).get("position") == 1),
        "below": sum(1 for r in have
                     if (brief_by_sym.get(r["symbol"]) or {}).get("position") == 0),
        "buyHits": sum(1 for r in have if r["cdBuyLevels"]),
        "sellHits": sum(1 for r in have if r["cdSellLevels"]),
    }

    # 每张成员卡自带周期 Tab，读自己的 byLevel；不需要板块级聚合字段
    # （原 segByLevel 在改成每卡 Tab 后无人消费，已删）。
    return {
        "concept": name, "sub": sub, "level": level,
        "summary": summary,
        "members": rows_out,
        "isToday": True,
    }


def recent_dates(ctx=None, n=10):
    """最近 n 个**交易日**，最新在前。

    为什么由事实表驱动、不是由事件驱动：
    交易日是"行情有没有"的事实，事件是"那天有没有交易"的事实。
    两者不同：一年 250 个交易日，但可能只有 20 天有事件。
    用事件驱动日期条，会出现"昨天没有交易 → 昨天这个按钮不存在"，
    人就没法回看昨天的行情。

    **为什么不是"最近 10 个自然日"**：周末和节假日没有 Bar，
    给一堆点了是空的日期只会让人以为系统坏了。
    从事实表取真实存在的 asOf，每个都点得开。

    数据来源：拿一只**必然有数据**的标的（大盘第一只）的日线 asOf。
    不扫全表——那要读 82 个文件，而日期轴只需要一条序列。
    """
    ctx = ctx or _ctx()
    idx = executor.indices(ctx)
    if not idx:
        return []
    rows = ctx.facts("daily", idx[0])
    ds = sorted({(r.get("asOf") or "")[:10] for r in rows if r.get("asOf")},
                reverse=True)
    return ds[:n]


# ---------------------------------------------------------------------------
# 对外
# ---------------------------------------------------------------------------

def daily(date=None, ctx=None):
    """今日读模型。date 早于今天 → 读落盘，缺就 not_archived。

    `ctx` 由调用方给（一次请求一个），不给就现造。
    页面要观察台 + 异常 + 概念页三块时，传同一个 ctx 就只算一轮。
    """
    ctx = ctx or _ctx(date)
    if date and date < timeutil.today():
        return _payload_from_archive(ctx, date)

    b = ctx.build()          # 判定/账本纯 REST；显示出口在 fact_view 里派生 live
    return _payload(ctx, b)


def _lag_vs_daily(ctx, symbol, level, as_of):
    """这个周期的数据比日线落后多少。

    30m 停在 12-02、日线已经 12-03 时，图会少一天。asOf 本身是对的，
    但页面如果不标出来，人会以为"这天就这样"。
    """
    if level == "daily":
        return {"lagging": False, "dailyAsOf": as_of}
    dbars, gap = ctx.bars("daily", symbol)
    if gap or not dbars:
        return {"lagging": False, "dailyAsOf": None}
    daily_as_of = dbars[-1]["ts"]
    a, b = timeutil.parse(as_of), timeutil.parse(daily_as_of)
    return {"lagging": bool(a and b and a < b), "dailyAsOf": daily_as_of}


def stock_facts(symbol, level="daily", ctx=None):
    """一根 Bar 的摘要 + 来源。**不铺整条序列。**

    快照页要对每只票写一行：最后一根的 OHLC、梯子位置、CD 命中次数。
    用 `stock()` 等于为每只票铺 6 条和全历史等长的数组，然后只取最后一个元素——
    85 只票 × 6 条 × 600 根，全是造出来就扔的列表。

    没有事实表就返回 None（"还没算"由调用方决定怎么显示，不在这里编）。
    """
    level = _main_level(level)
    ctx = ctx or _ctx()
    facts = ctx.facts(level, symbol)
    if not facts:
        return None
    last = facts[-1]
    return {
        "symbol": symbol, "level": level,
        "ts": last.get("asOf"),
        "o": last.get("open"), "h": last.get("high"),
        "l": last.get("low"), "c": last.get("close"), "chg": last.get("chg"),
        "blueUpper": last.get("blueUpper"), "blueLower": last.get("blueLower"),
        # CD 次数要扫全序列，但只扫一遍、只累加，不另存数组
        "cdBuyCount": sum(1 for f in facts if f.get("cdBuy")),
        "cdSellCount": sum(1 for f in facts if f.get("cdSell")),
        "asOf": last.get("asOf"),
        "source": _source(symbol, level),
    }


def stock(symbol, level="daily", ctx=None):
    """任意标的的序列。现算，不缓存。

    不预置档案：磁盘有 K 线就画，没有就 unknown_symbol。
    某周期没接 → bars 为空 + reason=not_ingested，**不画假图**。
    """
    level = _main_level(level)
    if level not in scan.LEVELS:
        raise ValueError("未知级别: %s（合法：%s）" % (level, ", ".join(scan.LEVELS)))

    # **读 L2 的事实表，不重算。**
    # 事实表里每根 Bar 的梯子和 CD 都已经算好了（L2 算一次存永久）。
    # 这里再调 indicators 就是第五个数据源——同一个公式五处实现，必然分叉。
    ctx = ctx or _ctx()
    facts = ctx.facts(level, symbol)
    if not facts:
        # 完全没有这个标的 → 404；只是这个周期没算 → 200 + not_ingested
        if not ctx.has_kline(symbol, "daily"):
            raise KeyError(symbol)
        return {"symbol": symbol, "level": level, "bars": [],
                "reason": "not_ingested", "asOf": None, "lastBarAt": None,
                "lagging": False, "dailyAsOf": None}

    lag = _lag_vs_daily(ctx, symbol, level, facts[-1]["asOf"])

    vol = ctx.volumes(level, symbol)
    bars = [{"ts": f["asOf"], "o": f["open"], "h": f["high"],
             "l": f["low"], "c": f["close"], "chg": f.get("chg"),
             "v": vol.get(f["asOf"])}
            for f in facts]
    # 缠论：L2 算、L3 搬运（PLAN-31）。输入就是上面这份 bars 对象本身（不另拼一份），
    # 必须在下面的末根实时价叠加之前算——缠论结构认收盘 Bar，实时价只归画 K 线。
    # 算不出不静默：返回 {"error": ...}，前端不画并报「算不出」。
    zs_detail = None
    try:
        chanlun_data, zs_detail = chanlun.compute_with_zs(bars, ctx.chanlun_config)
    except Exception as exc:
        chanlun_data = {"error": "%s: %s" % (type(exc).__name__, exc)}
    # 末根跟实时价：影线/涨跌一并跟着，OHLC 保持自洽。
    # 只在今日；归档不走这里（`_payload_from_archive` 的 quotes 为空）。
    snap = (ctx.quotes or {}).get(symbol)
    price = snap.get("price") if snap else None
    if price is not None and bars:
        last = bars[-1]
        prev_c = bars[-2]["c"] if len(bars) > 1 else None
        last["c"] = round(float(price), 4)
        if last["h"] is None or last["c"] > last["h"]:
            last["h"] = last["c"]
        if last["l"] is None or last["c"] < last["l"]:
            last["l"] = last["c"]
        if prev_c:
            last["chg"] = round((last["c"] - prev_c) / prev_c * 100, 4)

    return {
        "symbol": symbol, "level": level,
        "zsDetail": zs_detail,
        "bars": bars,
        # 指标数据统一挂在 indicators 下，键 = 前端指标模块 id（PLAN-31）。
        # 拉模型不认识任何具体指标，只按 id 把数据交给对应模块。
        "indicators": {
            "ladder": {
                "blueUpper": [f["blueUpper"] for f in facts],
                "blueLower": [f["blueLower"] for f in facts],
                "yellowUpper": [f["yellowUpper"] for f in facts],
                "yellowLower": [f["yellowLower"] for f in facts],
                "cdBuy": [f["asOf"] for f in facts if f.get("cdBuy")],
                "cdSell": [f["asOf"] for f in facts if f.get("cdSell")],
            },
            "chanlun": chanlun_data,
        },
        "asOf": facts[-1]["asOf"],
        "lastBarAt": facts[-1]["asOf"],
        "lagging": lag["lagging"],
        "dailyAsOf": lag["dailyAsOf"],
        # 周线若 L1 没给，就是 L2 从日线聚合出来的——来源必须说清，
        # 否则三个月后没人知道这张图是哪来的。
        "source": _source(symbol, level),
    }


def company_profile(symbol):
    """标的业务简介（静态知识，不进 quote 实体）。没有就返回 None，不编。"""
    path = paths.company_profiles_path()
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f).get(symbol)
    except (OSError, ValueError):
        return None


@dataclass(frozen=True)
class StockPage:
    """个股详情页的完整读模型契约。

    字段必填：少一个块（比如列表）构造时就 TypeError，
    不可能再返回一份“只完成一半”的响应。
    """
    symbol: str
    levels: list
    series: dict
    quote: object
    brief: list
    profile: object
    asOf: object
    reason: object
    factsCard: object
    recommendLevel: object = None


def stock_page(symbol, levels, ctx=None, with_facts_card=False):
    """多周期序列：**一个 ctx、一次读盘、一次序列化**。

    原来是前端按周期各发一次 `/api/stock`，每个请求各造 ctx、各读一遍事实表。
    这里复用 `stock()` 做单周期组装（公式与来源只有一处），只把 ctx 提出来共用。

    响应必须带齐 `StockPage` 的所有块：当前票 quote、多周期 series、
    全部标的 brief（列表块）、profile。少一块就构造失败。

    `with_facts_card` 默认 False：纯事实卡片要逐根回放缠论（~3~7 s），只给
    「复制缠论数据」按钮用，不能挂在每次打开个股页上；点按钮时才带
    `?factsCard=1` 走同一套组装算一次。
    """
    levels = list(levels or [])
    for lv in levels:
        if lv not in scan.LEVELS:
            raise ValueError("未知级别: %s（合法：%s）" % (lv, ", ".join(scan.LEVELS)))

    ctx = ctx or _ctx()
    # 完全没有这个标的 → 404；在清单里只是没数据 → 200 + reason=no_data。
    if not ctx.has_kline(symbol, "daily"):
        if symbol not in ctx.watch_symbols:
            raise KeyError(symbol)
        empty = {lv: {"symbol": symbol, "level": lv, "bars": [],
                      "reason": "no_data", "asOf": None, "lastBarAt": None,
                      "lagging": False, "dailyAsOf": None}
                 for lv in levels}
        page = StockPage(symbol=symbol, levels=levels, series=empty,
                         quote=None, brief=brief(ctx, ctx.build()),
                         profile=company_profile(symbol), asOf=None,
                         reason="no_data", factsCard=None)
        return asdict(page)

    series = {}
    as_of = None
    for lv in levels:
        data = stock(symbol, lv, ctx=ctx)
        series[lv] = data
        if as_of is None and data.get("asOf"):
            as_of = data["asOf"]
    # 抬头卡、列表块、跨周期速览读同一份 build / quote / brief，不另算。
    b = ctx.build()
    view = fact_view(ctx, b)
    q = quote(view, symbol)
    # 主波段周期推荐：各周期活跃中枢明细（stock() 已随 series 算出，不重算）+ ATR14 绝对值
    atr14 = None
    rs_rec = ((ctx.rs or {}).get("bySymbol") or {}).get(symbol)
    if isinstance(rs_rec, dict):
        atr_pct = (rs_rec.get("full") or {}).get("se_atr14_pct")
        if atr_pct is not None and q.get("close") is not None:
            atr14 = float(q["close"]) * float(atr_pct) / 100.0
    zs_by_lv = {lv: (series.get(lv) or {}).get("zsDetail") for lv in series}
    recommend_level = chanlun_screen.recommend_level(zs_by_lv, atr14)
    facts_card = None
    if with_facts_card:
        # 纯事实卡片：只投影本请求已算好的 series，不重算、不读盘（L2 纯函数）。
        rs_rec = ((ctx.rs or {}).get("bySymbol") or {}).get(symbol)
        rs_fact = None
        if isinstance(rs_rec, dict):
            rs_fact = {k: rs_rec.get(k) for k in ("rs", "rs1m", "rs3m", "rs12m")}
            full = rs_rec.get("full") or {}
            rs_fact["week52HighDist"] = full.get("week_52_high_distance")
            rs_fact["week52LowDist"] = full.get("week_52_low_distance")
            rs_fact["marketCapUsd"] = full.get("market_cap_usd")
            rs_fact["atr14Pct"] = full.get("se_atr14_pct")
            if rs_fact.get("rs") is None:
                rs_fact = None
        facts_card = chanlun_screen.facts_card(series, symbol, rs=rs_fact,
                                               config=ctx.chanlun_config)
    page = StockPage(symbol=symbol, levels=levels, series=series,
                     quote=q, brief=brief(ctx, b),
                     profile=company_profile(symbol), asOf=as_of,
                     reason=None, factsCard=facts_card,
                     recommendLevel=recommend_level)
    return asdict(page)


def overview(date=None, concept=None, sub=None, anomalies=False):
    """**一次页面加载 = 一次请求 = 一轮 build。**

    概念页原来发两个请求：一个概念详情、一个观察台。两个请求各自造 ctx、
    各自 build 一轮，同一屏把 6 个周期 × 85 只算两遍。
    这不是"缓存没加"，是**边界挂错了层**——ctx 的寿命应该是"这次请求"，
    而页面要的两块数据应该在同一次请求里出。

    返回 {"daily": ..., "concept": ...}；概念不存在就抛 KeyError，
    由 app 层翻成 404（判断留在这里，不搬到路由里）。
    带 `concept` 时 daily 只保留概念页真正用的字段（asOf / g3Passed / brief）；
    brief 是按成员过滤后的投影，成员行的行情字段靠它解析。
    """
    ctx = _ctx(date)
    daily_payload = daily(date, ctx)
    out = {}
    if concept:
        detail = concept_detail(concept, sub, ctx=ctx,
                                brief_rows=daily_payload.get("brief"))
        out["concept"] = detail
        # 概念成员行只存状态 + byLevel；行情字段由前端按 symbol 从这份
        # `daily.brief` 取。这里先按成员过滤，在线和静态快照看到的是同一份
        # brief 投影，不另造列表。
        member_set = {r.get("symbol") for r in detail["members"]}
        out["daily"] = {
            "asOf": daily_payload.get("asOf"),
            "g3Passed": daily_payload.get("g3Passed"),
            "brief": [r for r in (daily_payload.get("brief") or [])
                      if r.get("symbol") in member_set],
        }
    else:
        out["daily"] = daily_payload
    if anomalies:
        # 异常本来就在 daily 里；单独取一次只是为了不逼调用方从 daily 里挖，
        # **复用同一个 ctx**，不会再算一轮。
        out["anomalies"] = daily_payload["anomalies"]
    return out
