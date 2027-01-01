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

import decide     # noqa: E402
import chanlun    # noqa: E402,F401  L2 缠论适配器（唯一入口，只调用不重算）
import chanlun_screen  # noqa: E402   L2 缠论多周期选股判据（PLAN-32）
import executor   # noqa: E402
import l2_out     # noqa: E402
import paths_l3 as paths  # noqa: E402
import periods    # noqa: E402
import scan       # noqa: E402
import timeutil   # noqa: E402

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




def g3_passed(ctx=None):
    """影子运行（G-3）是否已通过。读盘归 `RoundContext`（同请求读一次）。

    文件缺失 = 未通过（False，不默认放行）；读失败 / 坏 JSON 原样抛错，不降级成 False。
    """
    return (ctx or _ctx()).g3_passed


def _main_level(level):
    """页面没指定周期时取 `settings.default_level()`（固定 daily，唯一 owner）。"""
    return level or settings.default_level()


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


def level_labels(levels):
    """页面周期中文名的唯一投影：翻译走 periods.cn()（周期语法 owner）。"""
    return {lv: periods.cn(lv) for lv in levels}


def levels_view(ctx=None):
    """给页面看的周期表：**名字合法 + 实际有多少只**。

    可用 = 事实表有数据（唯一判断口径，不读原始 K 线目录）。

    2026-12-07：遍历范围从 `KNOWN` 改为 `known_levels()`（含追加周期），
    否则收藏票的 15m 抓了也不会出现在页面上。
    """
    ctx = ctx or _ctx()
    facts = ctx.fact_levels
    out = []
    for key in known_levels(ctx):
        n = facts.get(key, 0)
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


def _market_health_payload(raw, ctx):
    """外部大盘健康 → 屏幕可直接渲染的形状。

    原始英文值保留在 `ctx.market_health` / L1 快照；这里是唯一展示投影，
    直接把 stance/trend/components 翻成中文（词表 owner 是 `config/ui.json`，
    经 `ctx.market_health_labels` 同请求读一次），
    未收录的 key 原样回显不丢项，前端不再做 label 查表。`history` 全量下发。
    """
    if not raw:
        return None
    labels = ctx.market_health_labels
    stance = raw.get("stance")
    trend = raw.get("trend")
    components = raw.get("components") or {}
    comp_labels = labels.get("components") or {}
    return {
        "date": raw.get("date"),
        "benchmarkSymbol": raw.get("benchmark_symbol"),
        "exposureScore": raw.get("exposure_score"),
        "stance": (labels.get("stance") or {}).get(stance, stance) or "—",
        "distributionDays": raw.get("distribution_day_count"),
        "trend": (labels.get("trend") or {}).get(trend, trend) or "—",
        "cycleState": raw.get("cycle_state"),
        "rallyDay": raw.get("rally_day"),
        "followThroughDate": raw.get("follow_through_date"),
        "vix": raw.get("vix"),
        "breadthDivergence": raw.get("breadth_divergence"),
        "ftdQuality": raw.get("ftd_quality"),
        "components": [{"key": k, "label": comp_labels.get(k, k), "value": v}
                       for k, v in components.items()],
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
    大盘/指数/候选池身份全部来自 ctx，不另读盘、不编数。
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

    pool = _ctx_dict(getattr(ctx, "winner_pool", None))
    pool_by_sym = {}
    for row in (pool.get("stocks") if isinstance(pool.get("stocks"), list) else []):
        if not isinstance(row, dict):
            continue
        code = str(row.get("symbol") or "")
        if code:
            pool_by_sym[code if "." in code else "US." + code] = row
    try:
        intent = _ctx_dict(ctx.intent)
        market_concept = intent.get("marketConcept")
        members = ctx.members(market_concept) if market_concept else []
        broad_etfs = set(members) if isinstance(members, (list, tuple, set)) else set()
    except Exception:
        broad_etfs = set()

    id_parts = []
    for code in syms:
        row = pool_by_sym.get(code)
        if row:
            tracks = row.get("track") if isinstance(row.get("track"), list) else []
            identity = "留存" if "留存" in tracks else ("轨道 " + "+".join(str(x) for x in tracks) if tracks else "N/A")
        else:
            identity = "池外"
        if code in broad_etfs:
            concept = "宽基ETF"
        elif row and "B" in (row.get("track") if isinstance(row.get("track"), list) else []):
            concept = "真概念共振"
        else:
            concept = "N/A"
        if len(syms) == 1:
            id_parts.append("%s · 概念状态：%s" % (identity, concept))
        else:
            id_parts.append("%s %s/%s" % (code, identity, concept))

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
        "【前置上下文（由上游粗筛包/简报带入，缺项写 N/A）】",
        "- 大盘开关：%s" % _prompt_market_switch(mh, br),
        "- 标的身份：%s" % "；".join(id_parts),
        "- 大盘快照：%s" % snapshot,
    ]
    old = "\n".join([
        "【前置上下文（由上游粗筛包/简报带入，缺项写 N/A）】",
        "- 大盘开关：{休眠档 / 仅开主门 / 主副全开}",
        "- 标的身份：{候选池轨道 A/B/C/D/留存/池外} · 概念状态：{真概念共振 / 孤狼独涨 / 概念走弱 / 宽基ETF}",
    ])
    new = "\n".join(ctx_lines)
    return prompt.replace(old, new, 1) if old in prompt else (new + "\n\n" + prompt)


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
    row["company_name"] = full.get("company_name")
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
                    expression=None, level=None, symbols=None, meta_only=False):
    """股票筛选器按指定标的或交易清单读取指标与评级。

    数据源 = `ctx.rs`（rs/ 派生物，每票含 `full` 全部字段），不读盘、不碰全市场
    21MB 原始数据。筛选逻辑在 scanner_expr（照搬对方口径），本函数只组装。

    expression: 前端 canonical expression（对方 shape）。给了就整份替换
        preset_id/filters/groups 的筛选语义（唯一生效来源）。
    preset_id / filters / groups: 旧入口兼容（GET 预设快查、脚本调用）。
        preset_id 用预设 filters；filters 给了覆盖预设；两者都不给 → 全部清单票。
    preset_id 即使与 expression 同给，也只用于 presetName 与默认排序，不参与求值。
    meta_only: 只组装筛选器/列设置需要的元数据（fields 不带 available，
        不含 rows/total/evaluable/localAsOf），供弹窗取元数据时避免扫全部行。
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

    if meta_only:
        return {
            "asOf": (doc or {}).get("date"),   # 外部 RS 快照日期
            "level": level,                    # 当前选中周期（前端元信息条显示）
            "universe": (doc or {}).get("universe"),
            "labels": labels,                  # 展示文案唯一来源，前端零内嵌
            "defaultSort": SCANNER_DEFAULT_SORT,
            "presetId": preset_id or "custom",
            "presetName": (preset or {}).get("name") if preset else "自定义筛选",
            "presets": presets,
            "presetExpressions": preset_expressions,
            "expression": expression if use_expression else None,
            "fields": {name: dict(rec) for name, rec in fields.items()},
            "filterFields": filter_fields,
            "columnFields": column_fields,
            "scanned": len(members),
        }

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
        "defaultLevel": settings.default_level(),
        "ui": ctx.ui_text,
        "discipline": ctx.discipline_items,
        "g3Passed": ctx.g3_passed,
        "marketHealth": _market_health_payload(ctx.market_health, ctx),
        "rs": _rs_payload(ctx),
    }


# ---------------------------------------------------------------------------
# 由 build() 组装（今天，现算）
# ---------------------------------------------------------------------------

def _source(symbol, level):
    """这个数字从哪个文件来。路径从 owner 取，不硬编码。"""
    return paths.rel(l2_out.facts_path(level, symbol))


def _market(ctx, b):
    """大盘成员：默认日线 + 6 周期可切。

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
    `quote` + `_card_by_level`——概念成员和大盘共用同一份，
    这里不重算任何指标。没有事实表的票跳过，不填 0、不画假卡。
    """
    if not starred:
        return []
    view = fact_view(ctx, b)
    out = []
    watch = set(ctx.watch_symbols)
    for sym in starred:
        if sym not in watch:
            continue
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

    CD 标记由 `_cd_mark()` 逐根生成。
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


def starred_doc(ctx=None):
    """收藏清单的**原始文档**（`config/starred.json` 的完整内容）。

    读盘归 `RoundContext.starred_doc`（同请求读一次）；本函数只是组装层入口。
    条目有两种写法：

        "US.ISRG"                                   收藏，抓默认周期集
        {"code": "US.LITE", "extraPeriods": ["15m"]} 收藏 + 多看一层

    **写操作要拿这一份再存回去**，不能用 `starred_symbols()` 的结果写回——
    那会把对象条目压成纯字符串，`extraPeriods` 就丢了。
    """
    return (ctx or _ctx()).starred_doc


def starred_code(item):
    """收藏条目 → 代码。字符串直接返回，对象取 code，认不出返回 None。"""
    if isinstance(item, str):
        return item
    if isinstance(item, dict):
        code = item.get("code")
        return code if isinstance(code, str) else None
    return None


def starred_symbols(ctx=None):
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
    doc = ctx.starred_doc if ctx is not None else starred_doc()
    out = []
    for item in doc:
        code = starred_code(item)
        if code and code not in out:
            out.append(code)
    return out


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
        code = starred_code(item)
        extra = item.get("extraPeriods")
        if not code or not isinstance(extra, list):
            continue
        got = [p for p in extra if isinstance(p, str)]
        if got:
            out[code] = got
    return out


def starred_opend(ctx=None):
    """（**PLAN-13 专用**）要抓盘中 K 线的收藏票 code 列表（`useOpenD: true`）。

    跟 `starred_symbols()` / `starred_extra_periods()` 同一模具：收藏清单是唯一来源。
    只挂收藏——没收藏的票不许开 OpenD。

    PLAN-20 停掉了 K 线 tick 的调用，当前**没有消费者**；保留是因为 PLAN-13 实施时
    `_opend_kline_tick()` 要靠它决定抓哪些票。别当它已废弃。
    """
    doc = ctx.starred_doc if ctx is not None else starred_doc()
    out = []
    for item in doc:
        if not isinstance(item, dict) or not item.get("useOpenD"):
            continue
        code = starred_code(item)
        if code and code not in out:
            out.append(code)
    return out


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
    view = fact_view(ctx, {"fact_index": {}})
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

        rows = ctx.facts("daily", sym) or []
        if rows:
            have += 1
        chg = quote(view, sym, include_empty=True).chg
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

    # 只读的 dict 兼容：老代码可以继续 q["periods"]，但 q["x"] = ... 会直接报错。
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
        main_price, main_chg, price_as_of, price_source = live_price, snap.get("chgPct"), snap.get("asOf"), "futu_snapshot"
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
            "close": price,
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
        close=main_price,
        chg=main_chg,
        chg20=getattr(main, "chg20", None), chg60=getattr(main, "chg60", None),
        distHigh=getattr(main, "distHigh", None), pct250=getattr(main, "pct250", None),
        blueUpper=getattr(main, "blueUpper", None), blueLower=getattr(main, "blueLower", None),
        yellowUpper=getattr(main, "yellowUpper", None),
        yellowLower=getattr(main, "yellowLower", None),
        position=main_pos, distBlueUpper=main_dist,
        asOf=getattr(main, "asOf", None), periods=per,
        priceAsOf=price_as_of if price_source else None,
        priceSource=price_source,
        restClose=rest_close, restChg=rest_chg, restAsOf=rest_as_of,
        rs=rs, rsAsOf=(ctx.rs or {}).get("date") if rs_record else None,
        rs1m=rs_record.get("rs1m"), rs3m=rs_record.get("rs3m"), rs12m=rs_record.get("rs12m"),
    )


def brief(ctx, b, symbols=None):
    """观察台简表 = quote 的列表投影，只负责挑选和排序。

    **唯一列表投影**：全部标的摘要只从这里出；侧边栏/表格只做字段选择。
    保持传入成员顺序。排序由页面显式选择。
    """
    symbols = symbols if symbols is not None else ctx.watch_symbols
    view = fact_view(ctx, b)
    rows = [r for sym in symbols for r in [quote(view, sym)] if r]

    return [r.to_dict() for r in rows]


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
    starred = starred_symbols(ctx)
    return {
        "date": b["today"],
        "asOf": b["as_of"],
        # 这一屏是什么时候生成的（美东）。前端拿它显示"已刷新 HH:MM:SS"。
        "refreshedAt": b.get("observed_at"),
        "paramsVersion": b["version"],
        "runId": b["runId"],
        "scope": b["scope"],
        "archived": False,
        "g3Passed": ctx.g3_passed,
        "eventsCount": len(ctx.events),
        "market": _market(ctx, b),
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
    交易状态由事件还原（watch_add / watch_remove / open / close）。
    事件流已经按 `date` 记了每条，截断到某一天就能还原那天的状态，
    不需要再存一份快照。

    这里只做两件事：
      1. `events.derive(截断后的事件, as_of=date)` → 那天的观察池/持仓/账本
      2. 行情数字从**当前发布代的事实表**里取（历史 Bar 不会变，见下）

    **行情数字可以取当前发布代的**：事实表是"一根 Bar 一行、只收已收盘 Bar"，
    2026-12-01 那根日线的梯子今天算、明天算都一样。
    所以历史页不需要"当天的快照文件"，直接读事实表里 asOf <= date 的最后一行。
    本轮归档只认当前发布代，不承诺跨回收旧代/跨 schema 还原（PLAN-40 已明确边界）。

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
                    ctx=None)   # 归档页恒 REST，不给实时价或今日数据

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

    return {
        "date": date,
        "asOf": max((m["asOf"] for m in market), default=None),
        "paramsVersion": None,
        "runId": None,
        "scope": "archive",
        "archived": True,
        "g3Passed": ctx.g3_passed,
        "eventsCount": len(evs),
        "market": market,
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
    daily_facts = ctx.facts("daily", symbol) or []
    if not daily_facts:
        return {"lagging": False, "dailyAsOf": None}
    daily_as_of = daily_facts[-1].get("asOf")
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


def stock(symbol, level="daily", ctx=None, with_chanlun=True):
    """任意标的的序列。**唯一数据源是事实表**，不读 K 线、不重算。

    没有这只票任何周期的事实表 → unknown_symbol。
    某周期没有事实 → bars 为空 + reason=not_ingested，**不画假图**。
    """
    level = _main_level(level)
    ctx = ctx or _ctx()
    known = known_levels(ctx)
    if level not in known:
        raise ValueError("未知级别: %s（合法：%s）" % (level, ", ".join(known)))

    facts = ctx.facts(level, symbol) or []
    if not facts:
        if symbol not in ctx.watch_symbols and not any(
                ctx.facts(lv, symbol) for lv in known):
            raise KeyError(symbol)
        return {"symbol": symbol, "level": level, "bars": [],
                "reason": "not_ingested",
                "asOf": None, "lastBarAt": None,
                "lagging": False, "dailyAsOf": None}

    bars = [{"ts": f["asOf"], "o": f.get("open"), "h": f.get("high"),
             "l": f.get("low"), "c": f.get("close")}
            for f in facts if f.get("asOf")]
    as_of = facts[-1]["asOf"]
    lag = _lag_vs_daily(ctx, symbol, level, as_of)
    fact_by_time = {f["asOf"]: f for f in facts}
    aligned = [fact_by_time.get(b["ts"], {}) for b in bars]
    # 缠论引擎一次 process_klines：同一次计算既出 MACD 序列（图表副图恒带）也出结构
    # （with_chanlun 才随载荷带回，见 PLAN-31）。输入就是上面这份 bars 对象本身（不另拼一份），
    # 必须在下面的末根实时价叠加之前算——缠论结构认收盘 Bar，实时价只归画 K 线。
    # 算不出不静默：返回 {"error": ...}，前端不画并报「算不出」。
    chanlun_fields = {}
    chanlun_indicator = {}
    zs_detail = None
    try:
        chanlun_data, zs_detail, macd_data = chanlun.compute_with_zs(
            bars, ctx.chanlun_config)
    except Exception as exc:
        reason = "%s: %s" % (type(exc).__name__, exc)
        chanlun_data = {"error": reason}
        macd_data = {"error": reason}
    if with_chanlun:
        chanlun_fields = {"zsDetail": zs_detail}
        if not chanlun_data.get("error"):
            # 图上与缠论同开关的 EMA50 线（L2 算，公式 owner: indicators.ema）
            chanlun_data = dict(chanlun_data, ema50=chanlun.ema50_series(bars))
        chanlun_indicator = {"chanlun": chanlun_data}
    return {
        "symbol": symbol, "level": level,
        **chanlun_fields,
        "bars": bars,
        # 指标数据统一挂在 indicators 下，键 = 前端指标模块 id（PLAN-31）。
        # 拉模型不认识任何具体指标，只按 id 把数据交给对应模块。
        "indicators": {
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
        },
        "asOf": as_of,
        "lastBarAt": as_of,
        "lagging": lag["lagging"],
        "dailyAsOf": lag["dailyAsOf"],
        # 数据唯一来源是事实表；来源列如实指向事实表文件。
        "source": _source(symbol, level),
    }


def company_profile(symbol, ctx=None):
    """标的业务简介（静态知识，不进 quote 实体）。读盘归 `RoundContext`。"""
    return (ctx or _ctx()).company_profile(symbol)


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
    profile: object
    asOf: object
    reason: object
    factsCard: object
    recommendLevel: object = None
    factsPrompt: object = None


def recommend_level(zs_by_lv, atr14):
    """按展示优先级选择 L2 已计算的合格中枢周期。"""
    return next((lv for lv in ("daily", "4h", "2h")
                 if chanlun_screen.zs_qualified(zs_by_lv.get(lv), atr14)), None)


def stock_page(symbol, levels, ctx=None, with_facts_card=False, with_chanlun=False):
    """多周期序列：**一个 ctx、一次读盘、一次序列化**。

    原来是前端按周期各发一次 `/api/stock`，每个请求各造 ctx、各读一遍事实表。
    这里复用 `stock()` 做单周期组装（公式与来源只有一处），只把 ctx 提出来共用。

    响应包含当前票 quote、多周期 series、profile。导航列表由 overview 单独提供。
    缠论仅在显示图层或复制事实卡时计算。

    `with_facts_card` 默认 False：纯事实卡片要逐根回放缠论（~3~7 s），只给
    「复制缠论数据」按钮用，不能挂在每次打开个股页上；点按钮时才带
    `?factsCard=1` 走同一套组装算一次。
    """
    levels = list(levels or [])
    ctx = ctx or _ctx()
    # Watchlist 是页面标的的唯一来源。临时计算留下的 Fact 只说明有数据，
    # 不代表加入 Watchlist；页面不能据此开放个股详情。
    if symbol not in ctx.watch_symbols:
        raise KeyError(symbol)
    known = known_levels(ctx)
    for lv in levels:
        if lv not in known:
            raise ValueError("未知级别: %s（合法：%s）" % (lv, ", ".join(known)))

    # 事实表里完全没有这个标的 → 404；在清单里只是没数据 → 200 + reason=no_data。
    if not any(ctx.facts(lv, symbol) for lv in levels):
        if symbol not in terminal_scope(ctx):
            raise KeyError(symbol)
        empty = {lv: {"symbol": symbol, "level": lv, "bars": [],
                      "reason": "no_data", "asOf": None, "lastBarAt": None,
                      "lagging": False, "dailyAsOf": None}
                 for lv in levels}
        page = StockPage(symbol=symbol, levels=levels, series=empty,
                         quote=None,
                         profile=ctx.company_profile(symbol), asOf=None,
                         reason="no_data", factsCard=None)
        return asdict(page)

    series = {}
    as_of = None
    for lv in levels:
        data = stock(symbol, lv, ctx=ctx, with_chanlun=with_chanlun or with_facts_card)
        series[lv] = data
        if as_of is None and data.get("asOf"):
            as_of = data["asOf"]
    # 抬头卡共用本次 build。
    b = ctx.build()
    if symbol not in ctx.fact_index_by_symbol(b["fact_index"]):
        index = dict(b["fact_index"])
        for lv in known_levels(ctx):
            pairs, _ = ctx.latest_facts(lv, [symbol])
            if symbol in pairs:
                index[(symbol, lv)] = pairs[symbol][1]
        b = dict(b, fact_index=index)
    view = fact_view(ctx, b)
    q = quote(view, symbol, include_empty=True).to_dict()
    # 主波段周期推荐：各周期活跃中枢明细（stock() 已随 series 算出，不重算）+ ATR14 绝对值
    recommended_level = None
    daily_facts = ctx.facts("daily", symbol) or []
    daily_last = daily_facts[-1] if daily_facts else {}
    atr_pct = daily_last.get("se_atr14_pct")
    if with_chanlun or with_facts_card:
        atr14 = (daily_last["close"] * atr_pct / 100
                 if daily_facts and atr_pct is not None else None)
        zs_by_lv = {lv: (series.get(lv) or {}).get("zsDetail") for lv in series}
        recommended_level = recommend_level(zs_by_lv, atr14)
    facts_card = None
    facts_prompt = None
    if with_facts_card:
        # 纯事实卡片：只投影本请求已算好的 series，不重算、不读盘（L2 纯函数）。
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
    page = StockPage(symbol=symbol, levels=levels, series=series,
                     quote=q,
                     profile=ctx.company_profile(symbol), asOf=as_of,
                     reason=None, factsCard=facts_card,
                     recommendLevel=recommended_level, factsPrompt=facts_prompt)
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


def terminal_scope(ctx, scope=None, concept=None, sub=None):
    """股票页面的标的只取 Watchlist，不从事实表或本地 K 线扩充。

    临时计算可能在 Fact 中留下记录。Fact 的存在不改变 Watchlist，
    清单外标的的 Fact 生命周期不由股票页面管理。
    """
    if not scope:
        return list(ctx.watch_symbols)
    if scope == "sector":
        return list(dict.fromkeys(_resolve_concept_members(ctx, concept, sub)))
    raise ValueError("未知股票范围")


def _terminal_row(view, symbol):
    q = quote(view, symbol, include_empty=True)
    daily = view.ctx.facts("daily", symbol) or []
    last = daily[-1] if daily else {}
    return {"symbol": q.symbol, "name": q.name, "price": q.close, "change": q.chg,
            "chg20": last.get("chg20"),
            "asOf": q.priceAsOf or q.restAsOf, "priceSource": q.priceSource,
            "rs": q.rs, "rsAsOf": q.rsAsOf,
            "spark": [f["close"] for f in daily[-60:] if f.get("close") is not None]}


def terminal_page(view, scope=None, concept=None, sub=None, ctx=None):
    """四页的按需读模型。每次请求共享一个显示上下文。"""
    ctx = ctx or _ctx()
    view_of_quotes = fact_view(ctx, {"fact_index": {}}) if view in ("market", "stocks") else None
    if view == "market":
        indices = [_terminal_row(view_of_quotes, s) for s in ctx.members(ctx.intent["marketConcept"])]
        breadth = ctx.market_breadth
        benchmark = BENCHMARK
        spy = [{"date": f["asOf"][:10], "close": f.get("close")}
               for f in (ctx.facts("daily", benchmark) or []) if f.get("asOf")]
        return {"indices": indices, "health": _market_health_payload(ctx.market_health, ctx),
                "breadth": {"history": breadth.get("history_90d") or []},
                "benchmark": {"symbol": benchmark, "points": spy},
                "localBreadth": ctx.cd_breadth, "refreshedAt": ctx.observed_at}
    if view == "sectors":
        import sector_metrics
        market = ctx.intent["marketConcept"]
        # 大盘不参与板块比较（它会作为基准单独给出，见下方 benchmark）。
        groups = {name: ctx.members(name) for name in ctx.members_by_concept() if name != market}
        members = set().union(*(set(syms) for syms in groups.values()))
        facts = {s: ctx.facts("daily", s) or [] for s in members}
        benchmark_rows = ctx.facts("daily", BENCHMARK) or []
        rows = sector_metrics.compare(groups, ctx.rs_history, facts, benchmark_rows)
        return {"rows": rows, "subgroups": [
            {"concept": n, "sub": subname, "members": syms}
            for n, subname, syms in ctx.by_subconcept()],
            "benchmark": {"symbol": BENCHMARK,
                          **sector_metrics.benchmark_snapshot(facts, benchmark_rows)},
            "levelLabels": level_labels(known_levels(ctx)),
            "refreshedAt": ctx.observed_at}
    if view == "stocks":
        members = terminal_scope(ctx, scope, concept, sub)
        rows = [_terminal_row(view_of_quotes, s) for s in members]
        levels = known_levels(ctx)
        snaps = {}
        for lv in levels:
            snapshot = ctx.chanlun_screen(lv) or {}
            states = snapshot.get("symbols") or {}
            # 缠论快照是 L2 落盘产物，直接用其 symbols（与 scanner 单周期胶囊同一消费方式）；
            # 不再为校验 asOf 逐只周期读完整 K 线。
            snaps[lv] = {"symbols": states}
        buy_points = chanlun_screen.buy_points_by_level(snaps, members)
        for row in rows:
            row["clBuyPoints"] = buy_points[row["symbol"]]
        return {"rows": rows,
                "levels": levels,
                "levelLabels": level_labels(levels),
                "buyPointLabels": {m: chanlun_screen.mmd_cn(m)
                                   for m in chanlun_screen.BUY_MMDS},
                "refreshedAt": ctx.observed_at}
    if view == "ledger":
        return {"positions": [_with_text(p) for p in ctx.state["positions"]],
                "ledger": [_with_text(p) for p in ctx.state["ledger"]],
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
            kept_sources[col] = sources[col]
    if kept_sources:
        projected["fieldSources"] = kept_sources
    return projected


def stocks_list(level=None, expression=None, sort_by=None, sort_order="desc",
                columns=None, ctx=None):
    """股票列表页唯一读模型：基行 + 筛选器附加行 → 一次 join + 一次排序。

    固定展示列（price/change/rs 等）来自 terminal_page 的 quote 投影，
    附加列来自 scanner 统一行；筛选和排序都在这里对合并后的行做一次，
    前端只渲染结果，不再二次排序或复制比较器或维护排序键别名。
    columns 是当前展示列集合：行内 extra 只保留这些列（含 fieldSources），
    不把未展示的 100+ 字段随列表下发；concept 等右键菜单所需的非展示列由前端显式请求。
    """
    ctx = ctx or _ctx()
    level = level or settings.default_level()
    requested = list(dict.fromkeys(c for c in (columns or [])
                                   if isinstance(c, str) and c))
    base = terminal_page("stocks", ctx=ctx)
    members = [r["symbol"] for r in base["rows"]]
    scan = scanner_payload(ctx, expression=expression, level=level,
                           symbols=members)
    by = {r["symbol"]: r for r in scan.get("rows") or []}
    rows = []
    for r in base["rows"]:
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
    scan = {k: v for k, v in scan.items()
            if k not in ("rows", "filterFields", "columnFields")}
    return {
        "rows": rows,
        "allCount": len(base["rows"]),
        "levels": base.get("levels") or [],
        "levelLabels": base.get("levelLabels") or {},
        "buyPointLabels": base.get("buyPointLabels") or {},
        "scanner": scan,
        "evaluable": scan.get("evaluable"),
        "sortBy": key,
        "sortOrder": "desc" if desc else "asc",
        "refreshedAt": base.get("refreshedAt"),
    }
