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
import os
import sys
from dataclasses import asdict, dataclass
from typing import Any

# 直接运行本文件时 sys.path[0] 是 server/，找不到上一级的 _boot_trading。
# 只加这一行（父目录），加完立刻交给 _boot_trading——路径规则仍只有一处。
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _boot_trading  # noqa: E402,F401  sys.path 只在这里设一次
import settings
import live_state
import trade_plans

import decide     # noqa: E402
import chanlun    # noqa: E402,F401  L2 缠论适配器（唯一入口，只调用不重算）
import chanlun_screen  # noqa: E402   L2 缠论多周期选股判据（PLAN-32）
import concept_metrics  # noqa: E402   L2 板块比较纯计算
import relspy       # noqa: E402   L2 相对SPY指标适配器
import executor   # noqa: E402
import l2_out     # noqa: E402
import paths_l3 as paths  # noqa: E402
import periods    # noqa: E402
import scan       # noqa: E402
import timeutil   # noqa: E402
import money      # noqa: E402  账本交易成本与预估盈亏

# 比较基准：首页大盘广度与板块相对收益共用这一个常量，两处引用它。
BENCHMARK = "US.SPY"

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






def _main_level(level):
    """页面没指定周期时取 `settings.default_level()`（固定 daily，唯一 owner）。"""
    return level or settings.default_level()


def known_levels(ctx=None, plans=False):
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
    if plans:
        names.update(trade_plans.EXTRA_PERIODS)
    # `fact_levels` 是"事实表里有哪些周期"。取不到就退回默认集——
    # 这是展示层的兜底，不是判断，缺了不影响对错，只是少显示几个周期。
    names.update(getattr(ctx, "fact_levels", None) or {})
    # 普通视图依正式事实表周期；计划视图明确支持 5m 临时 seed/push。
    # 只保留能认出名字的（事实表目录是磁盘来的，防一手脏目录名）
    ok = []
    for name in names:
        try:
            periods.minutes(name)
        except ValueError:
            continue
        ok.append(name)
    return periods.order(ok)


def level_labels(levels):
    """页面周期中文名的唯一投影：翻译走 periods.cn()（周期语法 owner）。"""
    return {lv: periods.cn(lv) for lv in levels}






def _market_health_payload(raw, ctx):
    """外部大盘健康 → 大盘页实际渲染的字段（唯一展示投影）。"""
    if not raw:
        return None
    labels = ctx.market_health_labels
    stance = raw.get("stance")
    trend = raw.get("trend")
    components = raw.get("components") or {}
    comp_labels = labels.get("components") or {}
    return {
        "date": raw.get("date"),
        "exposureScore": raw.get("exposure_score"),
        "stance": (labels.get("stance") or {}).get(stance, stance) or "—",
        "distributionDays": raw.get("distribution_day_count"),
        "trend": (labels.get("trend") or {}).get(trend, trend) or "—",
        "vix": raw.get("vix"),
        "components": [{"label": comp_labels.get(k, k), "value": v}
                       for k, v in components.items()],
        "history": [{"date": p.get("date"), "exposureScore": p.get("exposure_score")}
                    for p in (raw.get("history") or [])],
    }


def _ctx_dict(v):
    return v if isinstance(v, dict) else {}


def _ctx_num(v, suffix="", digits=1):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return "—"
    return (("%." + str(digits) + "f") % float(v)) + suffix


def _prompt_market_switch(mh, br):
    """与 daily_watch 同一套阈值：由大盘健康/广度的客观数字给出开关档位。"""
    if not mh or not br:
        return "N/A（缺大盘数据）"
    above = br.get("above_sma200_pct")
    dist = mh.get("distribution_day_count")
    vix = mh.get("vix")
    basis = ">MA200%% %s | 派发日 %s | VIX %s" % (
        "—" if above is None else "%.1f%%" % float(above),
        "—" if dist is None else dist,
        "—" if vix is None else "%.1f" % float(vix))
    if (above is not None and above < 30) or (dist is not None and dist >= 8) or (vix is not None and vix > 30):
        return "休眠档（%s）" % basis
    if (above is not None and above >= 55) and (dist is not None and dist <= 3) and (vix is not None and vix < 20):
        return "主副全开（%s）" % basis
    return "仅开主门（%s）" % basis


def facts_prompt_text(ctx, syms):
    """事实卡分析提示词（5 步模板 + 实时前置上下文）。

    **唯一实现**：网页「复制缠论数据」（stock_page → factsPrompt）与离线
    agents/scripts/facts_card.py 都调用这里；模板来自 ctx.facts_card_prompt，
    大盘/指数来自 ctx，不另读盘、不编数。
    """
    prompt = getattr(ctx, "facts_card_prompt", "")
    if not isinstance(prompt, str) or not prompt.strip():
        return ""
    mh = _ctx_dict(getattr(ctx, "market_health", None))
    br_doc = _ctx_dict(getattr(ctx, "market_breadth", None))
    br = _ctx_dict(br_doc.get("current"))
    labels = _ctx_dict(getattr(ctx, "market_health_labels", None))
    stance = (labels.get("stance") or {}).get(mh.get("stance"), mh.get("stance"))
    trend = (labels.get("trend") or {}).get(mh.get("trend"), mh.get("trend"))

    mh_date = mh.get("date") if isinstance(mh.get("date"), str) else "—"
    mh_segs = []
    if mh:
        if mh.get("exposure_score") is not None:
            mh_segs.append("exposure %s" % _ctx_num(mh.get("exposure_score"), "", 1))
        if stance:
            mh_segs.append("立场 %s" % stance)
        if trend:
            mh_segs.append("趋势 %s" % trend)
        if br.get("above_sma200_pct") is not None:
            mh_segs.append("广度>MA200 %s" % _ctx_num(br.get("above_sma200_pct"), "%", 1))
        if mh.get("distribution_day_count") is not None:
            mh_segs.append("派发日 %s" % mh.get("distribution_day_count"))
        if mh.get("vix") is not None:
            mh_segs.append("VIX %s" % _ctx_num(mh.get("vix"), "", 1))
        if isinstance(mh.get("follow_through_date"), str) and mh.get("follow_through_date"):
            ftd = "FTD %s" % mh.get("follow_through_date")[:10]
            q = _ctx_dict(mh.get("ftd_quality"))
            if q.get("near_high_share") is not None:
                ftd += "（成色 %s）" % _ctx_num(
                    float(q.get("near_high_share")) * 100 if isinstance(q.get("near_high_share"), (int, float)) else None,
                    "%", 0)
            mh_segs.append(ftd)
        if br.get("stocks_up_4pct") is not None or br.get("stocks_down_4pct") is not None:
            mh_segs.append("涨4%% %s/跌4%% %s" % (
                br.get("stocks_up_4pct") if br.get("stocks_up_4pct") is not None else "—",
                br.get("stocks_down_4pct") if br.get("stocks_down_4pct") is not None else "—"))
    elif br.get("above_sma200_pct") is not None:
        mh_segs.append("广度>MA200 %s" % _ctx_num(br.get("above_sma200_pct"), "%", 1))

    idx_segs = []
    idx_date = "—"
    for sym in ("SPY", "QQQ", "IWM"):
        rows = ctx.facts("daily", "US." + sym)
        last = rows[-1] if isinstance(rows, list) and rows and isinstance(rows[-1], dict) else {}
        if not last:
            idx_segs.append("%s N/A" % sym)
            continue
        if idx_date == "—" and isinstance(last.get("asOf"), str):
            idx_date = last.get("asOf")[:10]
        chg = last.get("chg")
        idx_segs.append("%s %s(%s)" % (
            sym, _ctx_num(last.get("close"), "", 2),
            ("—" if not isinstance(chg, (int, float)) or isinstance(chg, bool) else "%+.2f%%" % float(chg))))

    snap_parts = []
    if mh_segs:
        snap_parts.append("健康 %s：%s" % (mh_date, "、".join(mh_segs)))
    if idx_segs:
        snap_parts.append("指数 %s：%s" % (idx_date, "、".join(idx_segs)))
    snapshot = "；".join(snap_parts) if snap_parts else "N/A（无本地大盘数据）"

    ctx_lines = [
        "【前置上下文（由本机大盘数据带入，缺项写 N/A）】",
        "- 大盘开关：%s" % _prompt_market_switch(mh, br),
        "- 大盘快照：%s" % snapshot,
    ]
    old = "\n".join([
        "【前置上下文（由本机大盘数据带入，缺项写 N/A）】",
        "- 大盘开关：{休眠档 / 仅开主门 / 主副全开}",
    ])
    new = "\n".join(ctx_lines)
    return prompt.replace(old, new, 1) if old in prompt else (new + "\n\n" + prompt)






# 筛选器价格迷你走势图的窗口（自己的 daily 事实表，不用对方盘后快照）。
# 20 根 ≈ 一个月，和截图里的迷你走势长度相当；只做显示，不进任何判定。
SCANNER_SPARK_BARS = 20
SCANNER_DEFAULT_SORT = "rs_rating"   # 筛选器默认排序字段唯一 owner
# 股票列表固定列已经展示同义数据的筛选列：列设置不重复提供（唯一 owner）。
SCANNER_FIXED_COLUMNS = frozenset({
    "symbol", "rs", "rs_rating", "current_price", "close", "chg",
    "cl_single_buy", "cl_second_buy", "cl_three_buy",
})


def _scanner_spark(ctx, symbol, level):
    """某票最近 N 根收盘价（选中周期）；没有就返回空数组（不画假图、不填 0）。"""
    rows = ctx.facts(level, symbol) or []
    return [round(float(r["close"]), 4)
            for r in rows[-SCANNER_SPARK_BARS:] if r.get("close") is not None]


# 缠论命中快照 → 筛选器 column 的映射（公式现算已全部归位 Fact，PLAN-40 I3）
_CHANLUN_KEYS = {
    "cl_single_buy": "cl_single_buy",
    "cl_single_sell": "cl_single_sell",
    "cl_three_buy": "cl_three_buy",
    "cl_second_buy": "cl_second_buy",
    "cl_close_zone": "cl_close_zone",
    "cl_pos_in_zs_pct": "cl_pos_in_zs_pct",
    "cl_dist_zg_atr": "cl_dist_zg_atr",
    "cl_zs_qualified": "cl_zs_qualified",
    "cl_sell_recent5": "cl_sell_recent5",
    "cl_buy_recent3": "cl_buy_recent3",
}


def scanner_row(ctx, sym, full, level="daily", derived=None, view=None):
    """筛选器**统一行**：按字段表 source 逐条取值，条件求值/排序/展示共用它。

    `scanner_fields.json` 是数据定义的唯一 owner，每条声明 column/source/shape：
      - source=external → 取 `full[column]`（外部 RS 快照）
      - source=local + shape=scalar → 取指定周期或所选周期事实表末根（含逐 Bar 指标）
      - quoteField → 取 `quote()` 的同口径字段，时间取 quoteTime
      - source=local + shape=series → spark = 近 20 根选中周期收盘数组
      - source=derived → 缠论命中，从带代标记的 chanlun_screen 快照读（显式传入）
    每个字段附来源和时间。
    身份列（symbol/name/concept/rs）不是筛选项，固定附上。
    """
    import scanner_expr as sx
    view = view or fact_view(ctx, {"fact_index": {}})
    q = quote(view, sym, include_empty=True)
    fields = ctx.scanner_config["fields"]
    facts = ctx.facts(level, sym) or []
    last = facts[-1] if facts else {}
    d = (derived or {}).get((level, sym)) or {}
    row = {}
    field_sources = {}
    external_date = (ctx.rs or {}).get("date")
    for _name, rec in fields.items():
        col = rec["column"]
        source = rec.get("source")
        if source == "derived":
            key = _CHANLUN_KEYS.get(col, col)
            row[col] = d.get(key)
            field_sources[col] = {"source": "chanlun_screen" if row[col] is not None else None,
                                  "asOf": last.get("asOf") if row[col] is not None else None}
        elif rec.get("quoteField") and rec.get("quoteLevel", level) == level:
            row[col] = getattr(q, rec["quoteField"])
            field_sources[col] = {"source": source if row[col] is not None else None,
                                  "asOf": getattr(q, rec["quoteTime"]) if row[col] is not None else None}
        elif source == "local":
            if rec.get("shape") == "series":
                row[col] = _scanner_spark(ctx, sym, level) if col == "spark" else None
            else:
                local_level = rec.get("level") or level
                local_facts = facts if local_level == level else (ctx.facts(local_level, sym) or [])
                local_last = local_facts[-1] if local_facts else {}
                row[col] = local_last.get(rec.get("localColumn") or col)
                field_sources[col] = {"source": "local" if row[col] is not None else None,
                                      "asOf": local_last.get("asOf") if row[col] is not None else None}
        else:
            row[col] = full.get(col)
            field_sources[col] = {"source": "external" if row[col] is not None else None,
                                  "asOf": external_date if row[col] is not None else None}
    row["symbol"] = sym
    row["name"] = q.name
    row["scan_mode"] = full.get("scan_mode")
    row["concept"] = q.concepts
    row["rs"] = q.rs
    row["fieldSources"] = field_sources
    return row


def _chanlun_hits(st):
    """单周期缠论快照里某票的 state → 派生字段（买卖点命中 + 位置事实）；没有 state 全 None（不猜）。"""
    keys = ("cl_single_buy", "cl_single_sell", "cl_three_buy", "cl_second_buy",
            "cl_close_zone", "cl_pos_in_zs_pct", "cl_dist_zg_atr",
            "cl_zs_qualified", "cl_sell_recent5", "cl_buy_recent3")
    if not isinstance(st, dict):
        return {k: None for k in keys}
    cz = st.get("close_zone") or {}
    return {
        "cl_single_buy": chanlun_screen.single_hit(st, "buy"),
        "cl_single_sell": chanlun_screen.single_hit(st, "sell"),
        "cl_three_buy": chanlun_screen.single_hit(
            st, "buy", mmds=chanlun_screen.THREE_BUY_MMDS, allow_bc=False),
        "cl_second_buy": chanlun_screen.single_hit(
            st, "buy", mmds=chanlun_screen.SECOND_BUY_MMDS, allow_bc=False),
        "cl_close_zone": cz.get("enum"),
        "cl_pos_in_zs_pct": cz.get("pos_in_zs_pct"),
        "cl_dist_zg_atr": st.get("dist_zg_atr"),
        "cl_zs_qualified": st.get("zs_qualified"),
        "cl_sell_recent5": st.get("sell_recent5"),
        "cl_buy_recent3": st.get("buy_recent3"),
    }


def scanner_payload(ctx=None, preset_id=None, filters=None, groups=None,
                    group_join="any", sort_by=None, sort_order=None,
                    expression=None, level=None, symbols=None):
    """股票筛选器按指定标的或交易清单读取指标与评级。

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
    level = level or settings.default_level()
    doc = ctx.rs
    cfg = ctx.scanner_config
    presets = cfg["presets"]
    labels = cfg["labels"]
    fields = cfg["fields"]
    members = list(dict.fromkeys(symbols)) if symbols is not None else ctx.watch_symbols

    # 预设 → canonical expression：前端选预设直接深拷贝，零字段转换。
    preset_expressions = {
        p.get("id"): sx.filters_to_expression(p.get("filters"), fields_doc=fields)
        for p in presets if p.get("id")
    }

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

    # 展示/筛选字段清单由字段表统一投影，前端不复制 shape / 固定列规则。
    filter_fields = []
    column_fields = []
    seen_columns = set(SCANNER_FIXED_COLUMNS)
    for name, rec in fields.items():
        if rec.get("shape") == "series":
            continue
        filter_fields.append({"key": name, "column": rec["column"],
                              "kind": rec.get("kind"), "group": rec.get("group"),
                              "leveled": bool(rec.get("leveled"))})
        col = rec["column"]
        if col not in seen_columns:
            seen_columns.add(col)
            column_fields.append({"key": name, "column": col, "group": rec.get("group")})

    # 单周期缠论快照（用户选的 level）：一次请求读一次，供单周期胶囊判定
    cl_snap = ctx.chanlun_screen(level)
    cl_syms = (cl_snap.get("symbols") or {}) if isinstance(cl_snap, dict) else {}
    by_symbol = (doc or {}).get("bySymbol") or {}

    # 缠论条件的周期归属条件自己（字段表 leveled=true，仅缠论）；表达式用到哪些周期就读哪些周期的快照
    leveled_cols = {rec["column"] for rec in fields.values() if rec.get("leveled")}
    expr_conds = []
    if isinstance(expression, dict):
        expr_conds = sx.expression_required_conditions(
            expression, fields_doc=fields) + [
            c for g in sx.expression_groups(expression, fields_doc=fields)
            for c in (g.get("conditions") or [])]
    expr_cl_levels = {c.get("level") or level for c in expr_conds
                      if c.get("column") in leveled_cols}
    cl_hits = {level: {sym: _chanlun_hits(cl_syms.get(sym)) for sym in members}}
    for lv in expr_cl_levels:
        if lv == level:
            continue
        snap = ctx.chanlun_screen(lv)
        syms = (snap.get("symbols") or {}) if isinstance(snap, dict) else {}
        cl_hits[lv] = {sym: _chanlun_hits(syms.get(sym)) for sym in members}

    # 缠论命中：从缠论快照读，单独标来源。
    # 逐 Bar 指标（收益/EMA/ATR/52周/回踩/高开低走）已全部落 Fact，不再请求内现算。
    derived = {}
    for sym in members:
        derived[(level, sym)] = dict(cl_hits[level][sym])

    view = fact_view(ctx, {"fact_index": {}})
    available = set()
    local_as_of = None

    rows = []
    evaluable = 0
    for sym in members:
        rec = by_symbol.get(sym) or {}
        full = rec.get("full") or {}
        # 统一行：按字段表 source 取值，求值/排序/展示共用（不再直接吃 full）
        row = scanner_row(ctx, sym, full, level, derived, view)
        for rec in fields.values():
            value = sx.row_value(row, rec["column"])
            if value is not None and (not isinstance(value, list) or value):
                available.add(rec["column"])
        facts = ctx.facts(level, sym) or []
        if facts and facts[-1].get("asOf"):
            local_as_of = max(local_as_of or "", facts[-1]["asOf"])
        eval_row = row
        if expr_cl_levels:
            eval_row = dict(row, _levels={lv: cl_hits[lv][sym] for lv in expr_cl_levels})
        if use_expression and symbols is not None:
            hit, known = sx.evaluate_with_coverage(
                eval_row, expression, fields_doc=fields)
        elif use_expression:
            hit, known = sx.evaluate_from_expression(
                eval_row, expression, fields_doc=fields), True
        else:
            hit, known = sx.evaluate_expression(
                eval_row, sx.legacy_to_conditions(use_filters, fields_doc=fields),
                groups, group_join), True
        evaluable += int(known)
        if not hit:
            continue
        rows.append(row)

    # 排序：预设的 sort_by 优先，否则按 RS 降序；None 永远排最后
    sfield = sort_by or (preset or {}).get("sort_by") or SCANNER_DEFAULT_SORT
    sfield = sx.column_of(sfield, fields_doc=fields) or sfield
    desc = (sort_order or (preset or {}).get("sort_order") or "desc") == "desc"
    rows.sort(key=lambda r: sort_key(r.get(sfield), desc))
    fields = {name: dict(rec, available=(True if rec.get("source") == "derived" else
                                         rec["column"] in available if members else None))
              for name, rec in fields.items()}

    return {
        "asOf": (doc or {}).get("date"),   # 外部 RS 快照日期
        "localAsOf": local_as_of[:10] if local_as_of else None,
        "level": level,                    # 当前选中周期（前端元信息条显示）
        "universe": (doc or {}).get("universe"),
        "labels": labels,                  # 展示文案唯一来源，前端零内嵌
        "defaultSort": SCANNER_DEFAULT_SORT,  # 默认排序字段唯一来源（前端不硬编码）
        "presetId": preset_id or "custom",
        "presetName": (preset or {}).get("name") if preset else "自定义筛选",
        "presets": presets,
        "presetExpressions": preset_expressions,
        "expression": expression if use_expression else None,
        "fields": fields,
        "filterFields": filter_fields,
        "columnFields": column_fields,
        "rows": rows,
        "total": len(rows),
        "scanned": len(members),
        "evaluable": evaluable,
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




# ---------------------------------------------------------------------------
# 由 build() 组装（今天，现算）
# ---------------------------------------------------------------------------













def starred_doc(ctx=None):
    """收藏清单的**原始文档**（`config/starred.json` 的完整内容）。

    读盘归 `RoundContext.starred_doc`（同请求读一次）；本函数只是组装层入口。
    条目有两种写法：

        "US.ISRG"                                   收藏，抓默认周期集
        {"symbol": "US.LITE", "extraPeriods": ["15m"]} 收藏 + 多看一层

    **写操作要拿这一份再存回去**，不能把对象条目压成纯字符串写回——
    那会把 `extraPeriods` 丢掉。
    """
    return (ctx or _ctx()).starred_doc


def starred_symbol(item):
    """收藏条目 → 标的。字符串直接返回，对象取 symbol，认不出返回 None。"""
    if isinstance(item, str):
        return item
    if isinstance(item, dict):
        symbol = item.get("symbol")
        return symbol if isinstance(symbol, str) else None
    return None




def starred_extra_periods(ctx=None):
    """收藏票额外要抓的周期 → `{code: [周期]}`。**多数票没有条目。**

    这是"少数按我的秩序来"的入口：只有收藏的票能追加周期，
    没收藏的票一律抓默认周期集。

    只能追加、不能替换——替换会让那只票少一层周期，
    共振判定会静默变成"没信号"。
    """
    doc = ctx.starred_doc if ctx is not None else starred_doc()
    out = {}
    for item in doc:
        if not isinstance(item, dict):
            continue
        symbol = starred_symbol(item)
        extra = item.get("extraPeriods")
        if not symbol or not isinstance(extra, list):
            continue
        got = []
        for p in extra:
            if not isinstance(p, str):
                continue
            try:
                periods.minutes(p)
            except ValueError:
                continue
            if p not in got:
                got.append(p)
        if got:
            out[symbol] = got
    return out


@dataclass(frozen=True)
class FactView:
    """quote 的唯一输入：某时点的事实索引与取值来源。

    今天和归档都必须构造它；`quote` 不再接受 `(ctx, b)`，
    所以“另写一套行”没有入口。
    """
    index: dict
    by_symbol: dict
    window_hits: Any
    name_of: Any
    concepts_of: Any
    default_level: str
    ctx: Any = None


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
                    default_level=settings.default_level(), ctx=ctx)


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
    price: Any
    change: Any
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
    levels: dict
    priceAsOf: Any = None
    priceSource: Any = None
    restClose: Any = None
    restChg: Any = None
    restAsOf: Any = None
    rs: Any = None
    rsAsOf: Any = None
    rs1m: Any = None
    rs3m: Any = None
    rs12m: Any = None

    def to_dict(self):
        return asdict(self)

    # 只读的 dict 兼容：老代码可以继续 q["levels"]，但 q["x"] = ... 会直接报错。
    def __getitem__(self, key):
        return getattr(self, key)

    def get(self, key, default=None):
        return getattr(self, key, default)

    def keys(self):
        return asdict(self).keys()


def quote(view, sym, include_empty=False):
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
    if not levels and not include_empty:
        return None
    default = view.default_level
    main_level = default if default in levels or not levels else levels[0]
    main = idx.get((sym, main_level))
    facts = {lv: idx[(sym, lv)] for lv in levels}
    # 展示价可取快照，其余一律取 REST 事实表；位置和距离由 L2 投影。
    ctx = view.ctx
    daily_fact = idx.get((sym, "daily"))
    if daily_fact is not None:
        rest_close, rest_chg, rest_as_of = (daily_fact.close, daily_fact.chg,
                                           daily_fact.asOf)
    elif ctx:
        rows = ctx.facts("daily", sym) or []
        last_row = rows[-1] if rows else {}
        rest_close, rest_chg, rest_as_of = (last_row.get("close"), last_row.get("chg"),
                                           last_row.get("asOf"))
    elif main is not None:
        rest_close, rest_chg, rest_as_of = main.close, main.chg, main.asOf
    else:
        rest_close = rest_chg = rest_as_of = None
    snap = (ctx.quotes or {}).get(sym) if ctx else None
    live_price = snap.get("price") if snap else None
    if live_price is not None:
        main_price, main_chg, price_as_of, price_source = live_price, snap.get("chgPct"), snap.get("asOf"), snap.get("source") or "futu_snapshot"
    else:
        main_price, main_chg, price_as_of = rest_close, rest_chg, rest_as_of
        price_source = "local" if rest_close is not None else None

    per = {}
    for lv in levels:
        f = facts[lv]
        has_buy, has_sell = view.window_hits(lv, sym)
        projected = main_price if lv == main_level and main_price != f.close else live_price
        price = projected if projected is not None else f.close
        pos, dist = (scan.project(f, projected) if projected is not None
                     else (f.position, f.distBlueUpper))
        per[lv] = {
            "asOf": f.asOf,
            "price": price,
            "blueUpper": f.blueUpper, "blueLower": f.blueLower,
            "position": pos, "distBlueUpper": dist,
            # 近五个交易日的状态，与 Fact 上单根 Bar 的事件区分。
            "cdBuyRecent": bool(has_buy), "cdSellRecent": bool(has_sell),
        }
    main_pos = per[main_level]["position"] if main is not None else None
    main_dist = per[main_level]["distBlueUpper"] if main is not None else None
    rs = ctx.rs_of(sym) if ctx else None
    rs_record = (((ctx.rs or {}).get("bySymbol") or {}).get(sym) or {}) if ctx else {}
    return Quote(
        symbol=sym, name=view.name_of("daily" if ctx else main_level, sym) or sym,
        concepts=view.concepts_of(sym), level=main_level,
        price=main_price,
        change=main_chg,
        chg20=getattr(main, "chg20", None), chg60=getattr(main, "chg60", None),
        distHigh=getattr(main, "distHigh", None), pct250=getattr(main, "pct250", None),
        blueUpper=getattr(main, "blueUpper", None), blueLower=getattr(main, "blueLower", None),
        yellowUpper=getattr(main, "yellowUpper", None),
        yellowLower=getattr(main, "yellowLower", None),
        position=main_pos, distBlueUpper=main_dist,
        asOf=getattr(main, "asOf", None), levels=per,
        priceAsOf=price_as_of if price_source else None,
        priceSource=price_source,
        restClose=rest_close, restChg=rest_chg, restAsOf=rest_as_of,
        rs=rs, rsAsOf=(ctx.rs or {}).get("date") if rs_record else None,
        rs1m=rs_record.get("rs1m"), rs3m=rs_record.get("rs3m"), rs12m=rs_record.get("rs12m"),
    )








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




# ---------------------------------------------------------------------------
# 历史：只读落盘，不重算
# ---------------------------------------------------------------------------





def _resolve_concept_members(ctx, name, sub=None):
    """概念成员清单：子类不合并；清单正文已在 ctx 里，不再读盘。"""
    all_members = ctx.members(name)
    if sub:
        raw = ctx.watchlist_raw.get(name) or {}
        all_members = list((raw.get("subs") or {}).get(sub) or [])
    if not all_members:
        raise KeyError(name)
    return all_members










# ---------------------------------------------------------------------------
# 对外
# ---------------------------------------------------------------------------



def stock(symbol, level="daily", ctx=None, with_chanlun=True, live=None, plans=False):
    """任意标的的序列。默认正式 facts；显式传入 live 快照时合并显示。不读原始 K 线。

    没有这只票任何周期的事实表 → unknown_symbol。
    某周期没有事实 → bars 为空，**不画假图**。
    """
    level = _main_level(level)
    ctx = ctx or _ctx()
    known = known_levels(ctx, plans=plans)
    if level not in known:
        raise ValueError("未知级别: %s（合法：%s）" % (level, ", ".join(known)))

    facts = ctx.facts(level, symbol) or []
    if live is not None:
        facts, _ = live_state.merge_facts(live, symbol, level, facts)
    if not facts:
        if symbol not in ctx.watch_symbols and not any(
                ctx.facts(lv, symbol) for lv in known):
            raise KeyError(symbol)
        return {"symbol": symbol, "level": level, "bars": [],
                "indicators": {}, "asOf": None}

    bars = [{"ts": f["asOf"], "o": f.get("open"), "h": f.get("high"),
             "l": f.get("low"), "c": f.get("close")}
            for f in facts if f.get("asOf")]
    as_of = facts[-1]["asOf"]
    fact_by_time = {f["asOf"]: f for f in facts}
    aligned = [fact_by_time.get(b["ts"], {}) for b in bars]
    # 缠论引擎一次 process_klines：同一次计算既出 MACD 序列（图表副图恒带）也出结构
    # （with_chanlun 才随载荷带回，见 PLAN-31）。输入就是上面这份 bars 对象本身（不另拼一份），
    # 显示请求使用合并 bars（含进行中的临时 bar），正式复制请求不传 live。
    # 算不出不静默：返回 {"error": ...}，前端不画并报「算不出」。
    chanlun_indicator = {}
    try:
        chanlun_data, macd_data = chanlun.compute_with_zs(
            bars, ctx.chanlun_config)
    except Exception as exc:
        reason = "%s: %s" % (type(exc).__name__, exc)
        chanlun_data = {"error": reason}
        macd_data = {"error": reason}
    if with_chanlun:
        if not chanlun_data.get("error"):
            # 图上与缠论同开关的 EMA50 线（L2 算，公式 owner: indicators.ema）
            chanlun_data = dict(chanlun_data, ema50=chanlun.ema50_series(bars))
        chanlun_indicator = {"chanlun": chanlun_data}
    indicators_payload = {
        "ladder": {
            "blueUpper": [f.get("blueUpper") for f in aligned],
            "blueLower": [f.get("blueLower") for f in aligned],
            "yellowUpper": [f.get("yellowUpper") for f in aligned],
            "yellowLower": [f.get("yellowLower") for f in aligned],
            "cdBuy": [f["asOf"] for f in aligned if f.get("cdBuy")],
            "cdSell": [f["asOf"] for f in aligned if f.get("cdSell")],
        },
        "macd": macd_data,
        **chanlun_indicator,
    }
    bench_facts = ctx.facts(level, BENCHMARK) or []
    if live is not None:
        bench_facts, _ = live_state.merge_facts(live, BENCHMARK, level, bench_facts)
    bench_bars = [{"ts": f["asOf"], "c": f.get("close")}
                  for f in bench_facts if f.get("asOf")]
    indicators_payload["relspy"] = relspy.compute(bars, bench_bars)
    return {
        "symbol": symbol, "level": level,
        "bars": bars,
        # 指标数据统一挂在 indicators 下，键 = 前端指标模块 id（PLAN-31）。
        # 拉模型不认识任何具体指标，只按 id 把数据交给对应模块。
        "indicators": indicators_payload,
        "asOf": as_of,
    }


def company_profile(symbol, ctx=None):
    """标的业务简介（静态知识，不进 quote 实体）。读盘归 `RoundContext`。"""
    return (ctx or _ctx()).company_profile(symbol)


@dataclass(frozen=True)
class StockPage:
    """个股详情页 HTTP 契约：只剩前端实际读取的 5 块。"""
    series: dict
    quote: object
    profile: object
    factsCard: object
    factsPrompt: object


_QUOTE_CARD_KEYS = ("name", "concepts", "price", "change", "rs",
                    "priceAsOf", "rsAsOf")
_PROFILE_CARD_KEYS = ("name", "role", "oneLiner", "catalysts", "risks",
                      "howToThink")


def _project_profile(profile):
    """股票页详情只展示公司业务 6 个字段；None 原样保留。"""
    if not isinstance(profile, dict):
        return profile
    return {k: profile.get(k) for k in _PROFILE_CARD_KEYS}


def stock_page(symbol, levels, ctx=None, with_facts_card=False, with_chanlun=False, plans=False):
    """多周期序列：**一个 ctx、一次读盘、一次序列化**。

    响应只含前端 `web/stock.js` 读取的 5 块：
    `series[{bars, indicators}]`、`quote`（7 字段）、`profile`（6 字段）、
    `factsCard`、`factsPrompt`。导航列表由 overview 单独提供。

    `with_facts_card` 默认 False：纯事实卡片要逐根回放缠论（~3~7 s），只给
    「复制缠论数据」按钮用；点按钮时才带 `?factsCard=1` 走同一套组装算一次。
    """
    levels = list(levels or [])
    ctx = ctx or _ctx()
    # Watchlist 是页面标的的唯一来源。临时计算留下的 Fact 只说明有数据，
    # 不代表加入 Watchlist；页面不能据此开放个股详情。
    if symbol not in ctx.watch_symbols:
        raise KeyError(symbol)
    known = known_levels(ctx, plans=plans)
    for lv in levels:
        if lv not in known:
            raise ValueError("未知级别: %s（合法：%s）" % (lv, ", ".join(known)))

    # Copy/AI fact card remains entirely formal; display requests use the live snapshot.
    live = {} if with_facts_card else live_state.snapshot()
    # 事实表里完全没有这个标的 → 404；在清单里只是没数据 → 200 + 空 series。
    if not plans and not any(ctx.facts(lv, symbol) or live.get((symbol, lv), {}).get("facts") for lv in levels):
        if symbol not in terminal_scope(ctx):
            raise KeyError(symbol)
        empty = {lv: {"bars": [], "indicators": {}} for lv in levels}
        page = StockPage(series=empty, quote=None,
                         profile=_project_profile(ctx.company_profile(symbol)),
                         factsCard=None, factsPrompt=None)
        return asdict(page)

    series = {}
    for lv in levels:
        series[lv] = stock(symbol, lv, ctx=ctx,
                           with_chanlun=with_chanlun or with_facts_card, live=live, plans=plans)
    # 抬头卡共用本次 build。
    b = {"fact_index": {}} if plans else ctx.build()
    if not plans and symbol not in ctx.fact_index_by_symbol(b["fact_index"]):
        index = dict(b["fact_index"])
        for lv in known_levels(ctx):
            pairs, _ = ctx.latest_facts(lv, [symbol])
            if symbol in pairs:
                index[(symbol, lv)] = pairs[symbol][1]
        b = dict(b, fact_index=index)
    view = fact_view(ctx, b)
    q = quote(view, symbol, include_empty=True).to_dict()
    facts_card = None
    facts_prompt = None
    if with_facts_card:
        # 纯事实卡片：只投影本请求已算好的 series，不重算、不读盘（L2 纯函数）。
        daily_facts = ctx.facts("daily", symbol) or []
        daily_last = daily_facts[-1] if daily_facts else {}
        atr_pct = daily_last.get("se_atr14_pct")
        rs_fact = None
        if q.get("rs") is not None or daily_facts:
            rs_fact = {k: q.get(k) for k in ("rs", "rs1m", "rs3m", "rs12m")}
            rs_rec = ((ctx.rs or {}).get("bySymbol") or {}).get(symbol) or {}
            full = rs_rec.get("full") or {}
            rs_fact["rsAsOf"] = q.get("rsAsOf")
            rs_fact["week52HighDist"] = daily_last.get("week_52_high_distance")
            rs_fact["week52LowDist"] = daily_last.get("week_52_low_distance")
            rs_fact["week52AsOf"] = daily_last.get("asOf") if daily_facts else None
            rs_fact["marketCapUsd"] = full.get("market_cap_usd")
            rs_fact["atr14Pct"] = atr_pct
        facts_card = chanlun_screen.facts_card(series, symbol, rs=rs_fact,
                                               config=ctx.chanlun_config)
        facts_prompt = facts_prompt_text(ctx, [symbol])
    http_series = {lv: {"bars": d["bars"], "indicators": d["indicators"]}
                   for lv, d in series.items()}
    page = StockPage(
        series=http_series,
        quote={k: q.get(k) for k in _QUOTE_CARD_KEYS},
        profile=_project_profile(ctx.company_profile(symbol)),
        factsCard=facts_card, factsPrompt=facts_prompt)
    out = asdict(page)
    if plans:
        record = ctx.trade_plans.get(symbol, {})
        current = q.get("price") if q.get("priceSource") in ("futu_push", "futu_snapshot") else None
        out["playbook"] = trade_plans.project(record.get("playbook"), current)
        out["liveStatus"] = {lv: {k: v for k, v in live.get((symbol, lv), {}).items()
                                  if k in ("state", "reason", "barsCount", "fetched_at", "coverage")}
                             for lv in levels}
        out["quote"]["priceSource"] = q.get("priceSource")
    return out





def _visible_concepts(ctx):
    """股票页概念行与板块页共用的概念清单：排除市场总概念和空概念，保持清单顺序。"""
    market = ctx.intent["marketConcept"]
    return [name for name, members in ctx.members_by_concept().items()
            if name != market and members]


def _concept_board(ctx):
    """板块比较的唯一组装：板块页与股票页概念行共用同一份对比结果。"""
    groups = {name: ctx.members(name) for name in _visible_concepts(ctx)}
    members = set().union(*(set(syms) for syms in groups.values()))
    facts = {s: ctx.facts("daily", s) or [] for s in members}
    benchmark_rows = ctx.facts("daily", BENCHMARK) or []
    rows = concept_metrics.compare(groups, ctx.rs_history, facts, benchmark_rows)
    return rows, facts, benchmark_rows


def _concept_names_by_rs(rows):
    """概念行按板块页默认顺序（RS 降序，缺 RS 末尾）取名；同值保持清单顺序。"""
    return [r["name"] for r in sorted(
        rows, key=lambda r: (r.get("rank") is None, r.get("rank") or 0))]


def terminal_scope(ctx, scope=None, concept=None, sub=None):
    """股票页面的标的只取 Watchlist，不从事实表或本地 K 线扩充。

    临时计算可能在 Fact 中留下记录。Fact 的存在不改变 Watchlist，
    清单外标的的 Fact 生命周期不由股票页面管理。
    """
    if not scope:
        return list(ctx.watch_symbols)
    if scope == "concept":
        return list(dict.fromkeys(_resolve_concept_members(ctx, concept, sub)))
    raise ValueError("未知股票范围")


def _terminal_row(view, symbol):
    q = quote(view, symbol, include_empty=True)
    daily = view.ctx.facts("daily", symbol) or []
    last = daily[-1] if daily else {}
    return {"symbol": q.symbol, "name": q.name, "price": q.price, "change": q.change,
            "chg20": last.get("chg20"),
            "asOf": q.priceAsOf or q.restAsOf,
            "rs": q.rs,
            "spark": [f["close"] for f in daily[-60:] if f.get("close") is not None]}


def _pick(row, keys):
    return {k: row.get(k) for k in keys}


_MARKET_INDEX_KEYS = ("symbol", "name", "price", "change", "spark")
_STOCK_ROW_KEYS = ("symbol", "name", "price", "change", "spark", "rs",
                   "clBuyPoints", "asOf")
_CONCEPT_MEMBER_KEYS = ("symbol", "name", "change", "rs", "chg20")
_BREADTH_KEYS = ("date", "above_sma50_pct", "sma50_eligible_count",
                 "above_sma200_pct", "sma200_eligible_count",
                 "stocks_up_4pct", "stocks_down_4pct")
_BREADTH_CURRENT_KEYS = (
    "advance_decline_eligible_count", "advancing_count", "declining_count",
    "unchanged_count", "high_low_52week_eligible_count",
    "new_high_52week_count", "new_low_52week_count",
    "t2108_pct", "t2108_count", "t2108_eligible_count",
    "above_sma20_pct", "above_sma20_count", "sma20_eligible_count",
    "above_sma50_pct", "above_sma50_count", "sma50_eligible_count",
    "above_sma200_pct", "above_sma200_count", "sma200_eligible_count",
    "down_20pct_from_high_pct", "down_20pct_from_high_count",
    "off_high_eligible_count", "atr_10x_extension_count",
    "atr_extension_eligible_count", "broad_universe_count",
)
_BREADTH_CHART_KEYS = ("date", "stocks_up_4pct", "stocks_down_4pct")
_LEDGER_ROW_KEYS = ("symbol", "level", "openDate", "closeDate", "days", "qty",
                    "entry", "exit", "pnl", "ret", "closeReasonText")
_POSITION_ROW_KEYS = ("symbol", "level", "openDate", "qty", "entry")


def _earnings_calendar_payload(raw):
    """外部财报日历快照 → 大盘页区块（只投影前端读取字段，日期/数值缺失保留 None）。"""
    raw = _ctx_dict(raw)
    weeks = []
    for week in raw.get("weeks") or []:
        if not isinstance(week, dict):
            continue
        days = []
        for day in week.get("days") or []:
            if not isinstance(day, dict):
                continue
            entries = []
            for entry in day.get("entries") or []:
                if not isinstance(entry, dict) or entry.get("symbol") is None:
                    continue
                cap = entry.get("market_cap_usd")
                if cap is None:
                    cap = entry.get("market_cap")
                entries.append({
                    "symbol": entry.get("symbol"),
                    "name": entry.get("name"),
                    "marketCapUsd": cap,
                    "epsNextQ": entry.get("eps_next_q"),
                    "lastSurprisePct": entry.get("last_surprise_pct"),
                })
            days.append({
                "date": day.get("date"),
                "weekday": day.get("weekday"),
                "count": day.get("count"),
                "entries": entries,
            })
        weeks.append({
            "weekStart": week.get("week_start"),
            "weekEnd": week.get("week_end"),
            "total": week.get("total"),
            "days": days,
        })
    return {"weeks": weeks}


def terminal_page(view, scope=None, concept=None, sub=None, ctx=None,
                  sort_by=None, sort_order=None):
    """四页的按需读模型：每个 view 只回 `web/` 对应页面实际读取的字段。"""
    ctx = ctx or _ctx()
    view_of_quotes = fact_view(ctx, {"fact_index": {}}) if view in ("market", "stocks") else None
    if view == "plans":
        quote_view = fact_view(ctx, {"fact_index": {}})
        levels = known_levels(ctx, plans=True)
        rows = []
        for symbol in trade_plans.enabled(ctx):
            row = _terminal_row(quote_view, symbol)
            rows.append(_pick(row, ("symbol", "name", "price", "change", "rs", "asOf")))
        key = _stock_sort_display_key(sort_by or SCANNER_DEFAULT_SORT,
                                      ctx.scanner_config["fields"])
        desc = (sort_order or "desc") == "desc"
        rows.sort(key=lambda r: sort_key(r.get(key), desc))
        watch = set(ctx.watch_symbols)
        registered = [{"symbol": s, "asOf": record["playbook"]["asOf"]}
                      for s, record in sorted(ctx.trade_plans.items())
                      if record.get("playbook") and s in watch]
        return {"rows": rows, "registered": registered, "levels": levels,
                "levelLabels": level_labels(levels),
                "sortBy": key, "sortOrder": "desc" if desc else "asc"}
    if view == "market":
        indices = []
        for s in ctx.members(ctx.intent["marketConcept"]):
            row = _terminal_row(view_of_quotes, s)
            profile = ctx.company_profile(s) or {}
            if profile.get("name"):
                row["name"] = profile["name"]
            indices.append(_pick(row, _MARKET_INDEX_KEYS))
        breadth = ctx.market_breadth
        breadth_current = breadth.get("current") or {}
        breadth_chart = breadth.get("chart_data") or []
        benchmark = BENCHMARK
        spy = [{"date": f["asOf"][:10], "close": f.get("close")}
               for f in (ctx.facts("daily", benchmark) or []) if f.get("asOf")]
        return {"indices": indices, "health": _market_health_payload(ctx.market_health, ctx),
                "breadth": {
                    "history": [_pick(p, _BREADTH_KEYS)
                                for p in (breadth.get("history_90d") or [])],
                    "current": _pick(breadth_current, _BREADTH_CURRENT_KEYS),
                    "chartData": [_pick(p, _BREADTH_CHART_KEYS) for p in breadth_chart],
                },
                "benchmark": {"symbol": benchmark, "points": spy},
                "localBreadth": ctx.cd_breadth,
                "earningsCalendar": _earnings_calendar_payload(
                    _ctx_dict(getattr(ctx, "earnings_calendar", None))),
                "refreshedAt": ctx.observed_at}
    if view == "concepts":
        rows, facts, benchmark_rows = _concept_board(ctx)
        return {"rows": rows, "subs": [
            {"concept": n, "sub": subname}
            for n, subname, _ in ctx.by_sub()],
            "benchmark": {"symbol": BENCHMARK,
                          **concept_metrics.benchmark_snapshot(facts, benchmark_rows)},
            "levelLabels": level_labels(known_levels(ctx))}
    if view == "stocks":
        members = terminal_scope(ctx, scope, concept, sub)
        if scope == "concept":
            rows = [_pick(_terminal_row(view_of_quotes, s), _CONCEPT_MEMBER_KEYS)
                    for s in members]
            return {"rows": rows}
        levels = known_levels(ctx)
        labels = level_labels(levels)
        snaps = {}
        for lv in levels:
            snapshot = ctx.chanlun_screen(lv) or {}
            snaps[lv] = {"symbols": snapshot.get("symbols") or {}}
        buy_points = chanlun_screen.buy_points_by_level(snaps, members)
        rows = []
        for s in members:
            row = _terminal_row(view_of_quotes, s)
            row["clBuyPoints"] = buy_points[row["symbol"]]
            rows.append(_pick(row, _STOCK_ROW_KEYS))
        return {"rows": rows,
                "levels": levels,
                "levelLabels": labels,
                "buyPointLabels": {m: chanlun_screen.mmd_cn(m)
                                   for m in chanlun_screen.BUY_MMDS}}
    if view == "ledger":
        ledger = [_pick(_with_text(p), _LEDGER_ROW_KEYS) for p in ctx.state["ledger"]]
        quote_view = fact_view(ctx, {"fact_index": {}})
        today = timeutil.today()
        prices, positions = {}, []
        for p in ctx.state["positions"]:
            symbol = p["symbol"]
            if symbol not in prices:
                prices[symbol] = quote(quote_view, symbol, include_empty=True)
            q = prices[symbol]
            row = _pick(p, _POSITION_ROW_KEYS)
            row.update(price=q.price, priceAsOf=q.priceAsOf, priceSource=q.priceSource,
                       days=timeutil.days_between(p.get("openDate"), today))
            row.update(money.unrealized(p, q.price, ctx.params))
            positions.append(row)
        return {"positions": positions, "ledger": ledger,
                "levelLabels": level_labels(known_levels(ctx))}
    raise ValueError("未知页面")


_STOCK_FIXED_SORT_KEYS = ("symbol", "name", "price", "change", "rs")


def _stock_sort_display_key(key, fields):
    """把排序键归一到股票表实际展示列：字段声明 quoteField 且是固定展示列时，表头画在那个固定列。"""
    if key in _STOCK_FIXED_SORT_KEYS:
        return key
    import scanner_expr as sx
    _name, rec = sx.resolve_field(key, fields)
    if not rec:
        return key
    quote_field = rec.get("quoteField")
    if quote_field in _STOCK_FIXED_SORT_KEYS:
        return quote_field
    return rec["column"]


def _stock_list_sort_value(row, key):
    """股票列表是 terminal 基行 + scanner 附加列的合并行；排序值按展示字段取。"""
    if key in _STOCK_FIXED_SORT_KEYS:
        return row.get(key)
    extra = row.get("extra") or {}
    return extra.get(key)


def _project_stock_extra(extra, columns):
    """按当前展示列投影 scanner 附加行；只回请求列，不暗留未请求字段。"""
    if not extra:
        return {}
    projected = {}
    sources = extra.get("fieldSources") or {}
    kept_sources = {}
    for col in columns:
        if col in extra:
            projected[col] = extra[col]
        if col in sources:
            kept_sources[col] = {"asOf": sources[col].get("asOf")}
    if kept_sources:
        projected["fieldSources"] = kept_sources
    return projected


def stocks_list(level=None, expression=None, sort_by=None, sort_order="desc",
                columns=None, scope=None, concept=None, ctx=None):
    """股票列表页唯一读模型：基行 + 筛选器附加行 → 一次 join + 一次排序。

    固定展示列（price/change/rs 等）来自 terminal_page 的 quote 投影，
    附加列来自 scanner 统一行；筛选和排序都在这里对合并后的行做一次，
    前端只渲染结果，不再二次排序或复制比较器或维护排序键别名。
    columns 是当前展示列集合：行内 extra 只保留这些列（含 fieldSources），
    不把未展示的 100+ 字段随列表下发；concept 等右键菜单所需的非展示列由前端显式请求。
    scope="concept" 时先按 terminal_scope 收窄基行（allCount 随范围），再走同一套 join/排序；
    concepts 下发股票页第二行可选概念（复用板块对比结果，按板块页默认 RS 顺序，缺 RS 末尾）。
    """
    ctx = ctx or _ctx()
    level = level or settings.default_level()
    requested = list(dict.fromkeys(c for c in (columns or [])
                                   if isinstance(c, str) and c))
    base = terminal_page("stocks", ctx=ctx)
    base_rows = base["rows"]
    if scope:
        member_set = set(terminal_scope(ctx, scope, concept))
        base_rows = [r for r in base_rows if r["symbol"] in member_set]
    symbols = [r["symbol"] for r in base_rows]
    scan = scanner_payload(ctx, expression=expression, level=level,
                           symbols=symbols)
    by = {r["symbol"]: r for r in scan.get("rows") or []}
    rows = []
    for r in base_rows:
        extra = by.get(r["symbol"])
        if expression and extra is None:
            continue
        rows.append(dict(r, extra=extra or {}))
    key = _stock_sort_display_key(
        sort_by or SCANNER_DEFAULT_SORT, ctx.scanner_config["fields"])
    desc = (sort_order or "desc") == "desc"
    rows.sort(key=lambda r: sort_key(_stock_list_sort_value(r, key), desc))
    rows = [dict(r, extra=_project_stock_extra(r.get("extra"), requested))
            for r in rows]
    scanner = {k: scan.get(k) for k in
               ("presets", "presetExpressions", "labels", "fields",
                "filterFields", "columnFields")}
    concept_rows, _, _ = _concept_board(ctx)
    return {
        "rows": rows,
        "allCount": len(base_rows),
        "concepts": _concept_names_by_rs(concept_rows),
        "levels": base.get("levels") or [],
        "levelLabels": base.get("levelLabels") or {},
        "buyPointLabels": base.get("buyPointLabels") or {},
        "scanner": scanner,
        "sortBy": key,
        "sortOrder": "desc" if desc else "asc",
    }
