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

# 直接运行本文件时 sys.path[0] 是 server/，找不到上一级的 _boot_trading。
# 只加这一行（父目录），加完立刻交给 _boot_trading——路径规则仍只有一处。
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _boot_trading  # noqa: E402,F401  sys.path 只在这里设一次

import decide     # noqa: E402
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
    """给没传 ctx 的调用者现造一个。**一次请求内应该由调用方造好传进来。**"""
    import data_ctx
    return data_ctx.RoundContext(date)


# "被放弃的"三个原因码：钱不够 / 概念满 / 现金不足。
# 与 executor 的 SKIP_WRITE_REASONS 同一口径——那边是"要落盘留痕的放弃"，
# 这边是"要在快照上列名字的放弃"。改一处必须改两处，测试钉住它。
DECISION_REASONS = ("quota_insufficient", "concept_limit", "no_cash")


def _name(ctx, symbol, level):
    return ctx.symbol_name(level, symbol)


def _source(symbol, level):
    """这个数字从哪个文件来。验收 8 要的就是这一列。路径从 owner 取，不硬编码。

    统一成正斜杠：路径是**给人看/给前端用**的标识，不是本地文件句柄。
    Windows 上 os.path.relpath 给反斜杠，页面源码列会变成
    `l1-base\\data\\kline\\...`，同一份代码在两个平台产出不同的 JSON，
    前端拼 URL、日志比对、测试断言全得跟着平台变。
    """
    return paths.rel(l2_in.kline_path(symbol, level))


def _facts(ctx, level, symbol):
    """这只票这个周期的事实。**从 ctx 取，不自己读盘。**"""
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


def levels_view(ctx=None):
    """给页面看的周期表：**名字合法 + 实际有多少只**。

    可用 = L1 有原始 K 线 **或** L2 事实表有数据。
    2026-12-05 修正：周线是 L2 从日线聚合的，L1 根本没有周线文件，
    原来只看 l2_in.kline_levels() 就把它标成 symbols=0 →
    前端详情页把周线置灰、显示"未接入"，可事实表里明明有 86 只。
    能看的是事实表，不是原始文件——用事实表判可用才对。
    """
    ctx = ctx or _ctx()
    capable = ctx.capable_levels
    facts = ctx.fact_levels
    out = []
    for key in periods.order(periods.KNOWN):
        n = max((capable.get(key) or {}).get("symbols", 0), facts.get(key, 0))
        out.append({"key": key, "cn": periods.cn(key), "symbols": n})
    return out


# ---------------------------------------------------------------------------
# 由 build() 组装（今天，现算）
# ---------------------------------------------------------------------------

def _market(ctx, b):
    """大盘成员：默认日线 + 6 周期可切（卡片复用信号池样式）。

    成员来自清单的「大盘」概念，不是写死的四只。`byLevel` 的每个周期各有
    自己的行情和 spark（CD 日起点按该周期自己的命中行），前端只做展示切换。
    """
    import periods

    out = []
    res = b.get("resonance") or {}
    for sym in executor.indices(ctx):
        f = b["fact_index"].get((sym, "daily"))
        if not f:
            continue
        by_level = _card_by_level(ctx, b, sym)
        out.append({
            "symbol": sym, "level": "daily",
            "resonanceLevels": list(periods.order(periods.KNOWN)),
            "byLevel": by_level,
            "close": f.close,
            "chg": f.chg,
            "blueUp": f.blueUpper, "blueDn": f.blueLower,
            "yellowUp": f.yellowUpper, "yellowDn": f.yellowLower,
            "position": f.position,
            "blueOverYellow": bool(f.blueOverYellow),
            # 哪些周期在最近 5 日窗口内出过 CD（买/卖分开）——直接取 executor
            # 已算好的共振明细，这里不重新数。
            "cdBuyLevels": res.get((sym, "buy")) or [],
            "cdSellLevels": res.get((sym, "sell")) or [],
            "asOf": f.asOf, "source": _source(sym, "daily"), "bars": f.bars,
        })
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


def resonance_desc(b, symbol, n=None):
    """周期组合文案，供账本买入理由等纯文本处使用。"""
    hit = resonance_levels(b, symbol)
    return " + ".join(periods.cn(x) for x in hit) if hit else "—"


def _spark(ctx, level, symbol, since, upto=None, rows=None):
    """从 CD 那天到现在的收盘价序列，用于信号池的迷你折线图。

    周期由调用方给（= 这一行的入池周期），不在这里挑：
    同一只票的 30m 和日线走势本来就是两条线。
    最多 80 点，均匀抽稀——一只票 30m 有上千根，全塞进页面没意义。
    `rows` 是调用方已取过的事实行，避免同一个周期再问 ctx 一遍。
    """
    if not since:
        return []
    if rows is None:
        rows = ctx.facts(level, symbol)
    picks = [r for r in rows
             if r.get("asOf") and r["asOf"][:10] >= since
             and (upto is None or r["asOf"][:10] <= upto)
             and r.get("close") is not None]
    if not picks:
        return []
    if len(picks) > 80:
        step = (len(picks) - 1) / 79.0
        picks = [picks[int(i * step)] for i in range(80)]
    return [round(float(r["close"]), 4) for r in picks]


def _fact_slice_payload(lf, spark):
    """一张卡某个周期的行情切片。三处卡片共用这一份形状。"""
    return {
        "close": lf.close,
        "blueUpper": lf.blueUpper,
        "blueLower": lf.blueLower,
        "distBlueUpper": lf.distBlueUpper,
        "position": lf.position,
        "asOf": lf.asOf,
        "spark": spark,
    }


def _card_by_level(ctx, b, sym, levels=None):
    """卡片可切周期的行情切片：每周期自己的 close/梯子/位置/spark。

    大盘卡 / 信号池卡 / 概念页 CD 命中卡共用这一份构造——Fact 只来自
    fact_index，spark 只从该周期自己的 CD 日起点取（没有 CD 退到最近 60 根）。
    这里不重算任何指标；没有数据的周期直接跳过，不填 0、不补假走势。
    """
    levels = levels if levels is not None else periods.order(periods.KNOWN)
    out = {}
    for lv in levels:
        lf = b["fact_index"].get((sym, lv))
        if lf is None:
            continue
        rows = ctx.facts(lv, sym)
        buy_row, _ = ctx.window(lv, sym)
        cd_date = (buy_row.get("asOf") or "")[:10] if buy_row else None
        spark = _spark(ctx, lv, sym, cd_date, rows=rows)
        if not spark:
            spark = [round(float(r["close"]), 4) for r in rows[-60:]
                     if r.get("close") is not None]
        out[lv] = _fact_slice_payload(lf, spark)
    return out


def _group_watchlist_entries(raw_watchlist):
    """按 symbol 合并多周期入池记录，保留首次出现顺序。

    同一只票可能在多个周期各自入池（WDAY 有 4 条）。卡片网格 + 分段控制器
    已经能切周期，再按入池周期各出一张卡就是同一个票显示 4 遍。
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


def _build_watchlist_row(ctx, b, dec, sym, entries, starred):
    """观察池一行：判定取首个入池周期，行情各周期独立。"""
    w = entries[0]                 # 首个入池周期 = 判定/入池日/天数的口径
    entry = w["level"]
    f = b["fact_index"].get((sym, entry))
    # "今日涨跌"只认日线口径：Fact.chg 是"本根相对前一根"，
    # 30m 行的 chg 只是最后 30 分钟的变化，不是今天（2026-12-06 修）。
    day_f = b["fact_index"].get((sym, "daily"))
    d = dec.get((sym, entry))

    # 可切换周期 = 所有入池周期 ∪ 共振周期，按周期长短排序。
    levels = set(x["level"] for x in entries if x.get("level"))
    levels.update(resonance_levels(b, sym))
    levels = [lv for lv in periods.order(periods.KNOWN) if lv in levels]

    by_level = _card_by_level(ctx, b, sym, levels)
    # 入场周期缺事实表时，用它自己的入池日切一次，保证默认视图有数。
    if entry not in by_level and f is not None:
        by_level[entry] = _fact_slice_payload(
            f, _spark(ctx, entry, sym, w.get("cdDate")))

    return {
        "symbol": sym, "level": entry,
        "concepts": _concept_of(ctx, sym),
        "cdDate": w.get("cdDate"),
        "days": w.get("days"),
        "lifecycleUsed": bool(w.get("lifecycleUsed")),
        # 分段控制器可点的周期（全部入池周期 + 共振周期）
        "resonanceLevels": levels,
        "resonanceText": resonance_desc(b, sym),
        "byLevel": by_level,
        # 下面这些是默认视图（首个入池周期），前端切换后改用 byLevel。
        "spark": by_level.get(entry, {}).get("spark") or [],
        "close": f.close if f else None,
        "chg": day_f.chg if day_f else None,
        "blueUpper": f.blueUpper if f else None,
        "blueLower": f.blueLower if f else None,
        "distBlueUpper": f.distBlueUpper if f else None,
        "position": f.position if f else None,
        "asOf": f.asOf if f else None,
        "action": d.action if d else "none",
        "reason": d.reason if d else None,
        "reasonText": decide.REASONS.get(d.reason, "") if d else "仅观察",
        "canOpen": bool(d and d.action == "open"),
        "starred": sym in starred,
    }


def _watchlist(ctx, b):
    """观察池每一行 + 可切换的各周期行情。

    共振列列出的是「近 5 日窗口内出过同方向 CD」的周期。点某个周期切整行
    行情时，前端必须用**那个周期自己的数据**，不能拿入池周期的数字改个标签——
    所以这里把每个共振周期的行情一次给全（`byLevel`），前端只做展示切换。
    `byLevel` 只含有数据的周期：没有就是没有，不填 0、不补假数据。
    """
    ctx = ctx or _ctx()
    dec = {(d.symbol, d.level): d for d in b["decisions"]}

    # 星标是展示意图（config/starred.json），只影响页面排序，不进判定。
    starred = set()
    star_path = paths.starred_path()
    if os.path.exists(star_path):
        try:
            with open(star_path, encoding="utf-8") as f:
                doc = json.load(f)
            if isinstance(doc, list):
                starred = {s for s in doc if isinstance(s, str)}
        except (OSError, ValueError):
            starred = set()

    order, grouped = _group_watchlist_entries(b["state"]["watchlist"])
    out = [_build_watchlist_row(ctx, b, dec, sym, grouped[sym], starred)
           for sym in order]
    # 星标在前、组内保持原顺序（Python sort 稳定）。
    out.sort(key=lambda r: 0 if r["starred"] else 1)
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
    levels = periods.order(periods.KNOWN)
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

    `cdByLevel` 只有有命中的周期才有值；分母只数有数据的成员。
    窗口口径只有一份实现：`ctx.window_hits()`，这里不自己切窗口。
    """
    hits = {}
    have = 0
    chg_sum = 0.0
    chg_n = 0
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

        # 涨跌幅仍是日线口径（成员当日涨跌等权平均）
        rows = _facts(ctx, "daily", sym)
        if not rows:
            continue
        have += 1
        chg = rows[-1].get("chg")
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
      以 reason ∈ DECISION_REASONS（被放弃的那三个）为口径，PRD「放弃了哪几只」靠它。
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
            if d.reason in DECISION_REASONS:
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


class _LastFact(object):
    """把事实表的一行 dict 包成能用属性访问的对象。

    为什么需要：`_brief` 原来直接拿 `Fact` 数据类（`f.close`）。
    现在数据来源换成事实表的 dict（`f["close"]`）。
    加这层包装，下游代码一行都不用改——**改数据来源不改调用方**。
    """

    def __init__(self, row):
        self._row = row
        for k, v in row.items():
            setattr(self, k, v)

    def get(self, k, default=None):
        return self._row.get(k, default)


def _brief_for(ctx, symbols, use_watchlist_order=True):
    """给定标的集合 → 多周期简表。观察台和概念页共用同一套口径。

    use_watchlist_order=True 时按 watchlist 概念顺序排（观察台）；
    False 时按传入 symbols 的顺序排（概念页——概念内部的成员顺序就是配置顺序）。
    """
    return _brief_impl(ctx, symbols, use_watchlist_order)


def _brief(ctx, b):
    """全量简表：一只票一行，各周期横向铺开。观察台用。"""
    return _brief_for(ctx, ctx.watch_symbols, use_watchlist_order=True)


def _brief_impl(ctx, symbols, use_watchlist_order):
    """_brief_for 的实现：从给定标的算多周期简表。"""
    cd_by = {}
    by_sym = {}
    all_levels = [lv for lv in periods.order(periods.KNOWN)
                  if lv in ctx.fact_levels]
    for lv in all_levels:
        for sym in symbols:
            rows = _facts(ctx, lv, sym)
            if not rows:
                continue
            has_buy, has_sell = ctx.window_hits(lv, sym)
            if has_buy or has_sell:
                cd_by[(sym, lv)] = "buy" if has_buy else "sell"
            row = dict(rows[-1])
            row["level"] = lv
            row["symbol"] = sym
            by_sym.setdefault(sym, {})[lv] = _LastFact(row)

    main_level = decide.default_level()
    if use_watchlist_order:
        ordered = []
        for _c, members in ctx.members_by_concept().items():
            for sym in members:
                if sym in by_sym and sym not in ordered:
                    ordered.append(sym)
        ordered += [s for s in sorted(by_sym) if s not in ordered]
    else:
        ordered = [s for s in symbols if s in by_sym]

    return _assemble_brief_rows(ctx, ordered, by_sym, cd_by, main_level)


def _assemble_brief_rows(ctx, ordered, by_sym, cd_by, main_level):
    order = periods.order(periods.KNOWN)   # 一次算好，不要在每只票里再问一遍
    rows = []
    for sym in ordered:
        levels = by_sym[sym]
        main = levels.get(main_level) or next(iter(levels.values()))
        row = {
            "symbol": sym,
            "name": _name(ctx, sym, main.level),
            "concepts": _concept_of(ctx, sym),
            "level": main.level,
            "close": main.close,
            "chg": main.get("chg"),
            "blueUp": main.get("blueUpper"), "blueDn": main.get("blueLower"),
            "position": main.get("position"),
            "distBlueUpper": main.get("distBlueUpper"),
            "chg20": main.get("chg20"), "chg60": main.get("chg60"),
            "distHigh": main.get("distHigh"), "pct250": main.get("pct250"),
            "asOf": main.asOf,
            "periods": {},
        }
        for lv in order:
            f = levels.get(lv)
            row["periods"][lv] = ({
                "pos": f.position, "dist": f.distBlueUpper,
                "cd": cd_by.get((sym, lv)), "asOf": f.asOf,
            } if f else None)
        rows.append(row)
    return rows


def _anomalies(rows):
    """补上 id / resolved。P4-a 只显示，不处理。"""
    out = []
    for i, a in enumerate(rows):
        out.append({
            "id": "an-%03d" % (i + 1),
            "kind": a.get("kind"),
            "symbol": a.get("symbol"),
            "level": a.get("level"),
            "detail": a.get("detail"),
            "resolved": False,
        })
    return out


def _payload(ctx, b):
    breach = b["breach"]
    return {
        "date": b["today"],
        "asOf": b["as_of"],
        "paramsVersion": b["version"],
        "runId": b["runId"],
        "scope": b["scope"],
        "archived": False,
        "g3Passed": g3_passed(),
        "eventsCount": len(ctx.events),
        "market": _market(ctx, b),
        "breachCount": breach["actual"],
        "breachEffective": breach["effective"],
        "breachMissing": breach["missing"],
        "quotaPct": round(decide.quota_ratio(breach["effective"], b["params"]) * 100, 4),
        "watchlist": _watchlist(ctx, b),
        "positions": [_with_text(p) for p in b["state"]["positions"]],
        "ledger": [_with_text(x) for x in b["state"]["ledger"]],
        "account": _account(b),
        "concepts": _concepts(ctx),
        "actions": _actions(b),
        "anomalies": _anomalies(b["anomalies"]),
        "brief": _brief(ctx, b),
        "gaps": _gaps(b),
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
    if b["marketStale"]:
        out.append("全市场数据停在 %s，本轮不开不平" % (b["latest"] or "?")[:10])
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
    # 记下结果而不是重算：指数在 market 里查过一遍，breachMissing 又要问一次，
    # 观察池的票也可能和指数重叠。None 也要记住（"确认没有"也是结论）。
    fact_at = {}

    def _fact_at(symbol, level):
        key = (symbol, level)
        if key in fact_at:
            return fact_at[key]
        rows = [r for r in ctx.facts(level, symbol)
                if (r.get("asOf") or "")[:10] <= date]
        fact_at[key] = rows[-1] if rows else None
        return fact_at[key]

    # 大盘：成员来自清单的「大盘」概念
    market = []
    for sym in executor.indices(ctx):
        f = _fact_at(sym, "daily")
        if not f:
            continue
        market.append({
            "symbol": sym, "level": "daily",
            "close": f["close"],
            "blueUp": f["blueUpper"], "blueDn": f["blueLower"],
            "yellowUp": f["yellowUpper"], "yellowDn": f["yellowLower"],
            "position": f["position"],
            "blueOverYellow": bool(f["blueOverYellow"]),
            # 历史页当时没落盘 CD 周期明细，留空不编。
            "cdBuyLevels": [], "cdSellLevels": [],
            "asOf": f["asOf"], "source": _source(sym, "daily"),
            "bars": f.get("bars"),
        })

    watchlist = []
    for w in st["watchlist"]:
        f = _fact_at(w["symbol"], w["level"])
        # 今日涨跌取日线，和观察台当天口径一致（历史页取该日的日线）。
        day_f = _fact_at(w["symbol"], "daily")
        watchlist.append({
            "symbol": w["symbol"], "level": w["level"],
            "concepts": _concept_of(ctx, w["symbol"]),
            "cdDate": w.get("cdDate"),
            "days": w.get("days"),
            "lifecycleUsed": bool(w.get("lifecycleUsed")),
            "resonance": w.get("resonance"),
            "spark": _spark(ctx, w["level"], w["symbol"], w.get("cdDate"), upto=date),
            "close": f["close"] if f else None,
            "chg": day_f.get("chg") if day_f else None,
            "blueUpper": f["blueUpper"] if f else None,
            "blueLower": f["blueLower"] if f else None,
            "distBlueUpper": f.get("distBlueUpper") if f else None,
            "position": f.get("position") if f else None,
            "asOf": f["asOf"] if f else None,
            # 判定当时没落盘 → 留空，不补
            "action": "none",
            "reason": None,
            "reasonText": "该日判定未落盘",
            "canOpen": False,
        })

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
        "breachCount": sum(1 for m in market if m["position"] == 0),
        "breachEffective": sum(1 for m in market if m["position"] == 0),
        "breachMissing": [s for s in executor.indices(ctx) if not _fact_at(s, "daily")],
        "quotaPct": None,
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
        "gaps": ["历史页 = 截断到该日的事件流 + 事实表里 asOf ≤ 该日的最后一根",
                 "action/reason 当时未落盘，历史页留空，不补判"],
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


def _build_concept_member_row(ctx, b, dec, pool, sym, level):
    """概念页一行成员：梯子位置 + 近 5 日全周期 CD 命中 + 入池状态。"""
    facts = _facts(ctx, level, sym)
    w = pool.get((sym, level)) or {}
    d = dec.get((sym, level))
    # CD 命中卡复用大盘/信号池卡片：需要各周期行情切片 + 今日涨跌。
    # byLevel 只含有数据的周期；分段可点周期就是这几种，不列空周期。
    # chg 统一日线口径（Fact.chg 是本根相对前一根），不随卡片切周期变。
    by_level = _card_by_level(ctx, b, sym)
    day_f = b["fact_index"].get((sym, "daily"))

    last = facts[-1] if facts else {}
    return {
        "symbol": sym, "name": _name(ctx, sym, level),
        "haveData": bool(facts),
        "position": last.get("position"),
        "close": last.get("close"),
        "blueUpper": last.get("blueUpper"),
        "blueLower": last.get("blueLower"),
        "yellowUpper": last.get("yellowUpper"),
        "yellowLower": last.get("yellowLower"),
        "distBlueUpper": last.get("distBlueUpper"),
        "asOf": last.get("asOf"),
        "inPool": bool(w),
        "cdDate": w.get("cdDate"),
        "days": w.get("days"),
        "cdBuyLevels": resonance_levels(b, sym, "buy"),
        "cdSellLevels": resonance_levels(b, sym, "sell"),
        "resonanceLevels": [lv for lv in periods.order(periods.KNOWN) if lv in by_level],
        "byLevel": by_level,
        "chg": day_f.chg if day_f else None,
        "action": d.action if d else "none",
        "reason": d.reason if d else None,
        "reasonText": decide.REASONS.get(d.reason, "") if d else "仅观察",
        "canOpen": bool(d and d.action == "open"),
    }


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
    dec = {(d.symbol, d.level): d for d in b["decisions"]}
    pool = {(w["symbol"], w["level"]): w for w in b["state"]["watchlist"]}
    rows_out = [_build_concept_member_row(ctx, b, dec, pool, sym, level)
                for sym in all_members]

    have = [r for r in rows_out if r["haveData"]]
    # 板块整体：只数有数据的成员，分母诚实。
    # buyHits/sellHits = 有 CD 的成员数（口径和共振一致，5日窗口全周期）。
    summary = {
        "members": len(all_members),
        "haveData": len(have),
        "above": sum(1 for r in have if r["position"] == 2),
        "inside": sum(1 for r in have if r["position"] == 1),
        "below": sum(1 for r in have if r["position"] == 0),
        "buyHits": sum(1 for r in have if r["cdBuyLevels"]),
        "sellHits": sum(1 for r in have if r["cdSellLevels"]),
    }

    # 板块成员多周期表 + CD 命中的周期并集都在服务端算好（前端只格式化）。
    # brief_rows 由 overview 把 daily 里已算好的那份传进来，不重复算第二遍。
    if brief_rows is None:
        brief_rows = _brief_for(ctx, all_members, use_watchlist_order=False)
    member_set = set(all_members)
    brief = [r for r in brief_rows if r.get("symbol") in member_set]
    hit_levels = []
    for r in rows_out:
        for lv in r.get("resonanceLevels") or []:
            if lv not in hit_levels:
                hit_levels.append(lv)

    return {
        "concept": name, "sub": sub, "level": level,
        "summary": summary,
        "members": rows_out,
        "brief": brief,
        "hitLevels": hit_levels,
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

    return _payload(ctx, ctx.build())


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


def _series_source(ctx, symbol, level):
    """这个周期的序列从哪个文件来（周线可能是 L2 从日线聚合的）。"""
    if level == "weekly" and not ctx.has_kline(symbol, level):
        return "derived:weekly<-daily（L2 从日线聚合）"
    return _source(symbol, level)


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
        "blueUp": last.get("blueUpper"), "blueDn": last.get("blueLower"),
        # CD 次数要扫全序列，但只扫一遍、只累加，不另存数组
        "cdBuyCount": sum(1 for f in facts if f.get("cdBuy")),
        "cdSellCount": sum(1 for f in facts if f.get("cdSell")),
        "asOf": last.get("asOf"),
        "source": _series_source(ctx, symbol, level),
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

    return {
        "symbol": symbol, "level": level,
        "bars": [{"ts": f["asOf"], "o": f["open"], "h": f["high"],
                  "l": f["low"], "c": f["close"], "chg": f.get("chg")}
                 for f in facts],
        "blueUpper": [f["blueUpper"] for f in facts],
        "blueLower": [f["blueLower"] for f in facts],
        "yellowUpper": [f["yellowUpper"] for f in facts],
        "yellowLower": [f["yellowLower"] for f in facts],
        "cdBuy": [f["asOf"] for f in facts if f.get("cdBuy")],
        "cdSell": [f["asOf"] for f in facts if f.get("cdSell")],
        "asOf": facts[-1]["asOf"],
        "lastBarAt": facts[-1]["asOf"],
        "lagging": lag["lagging"],
        "dailyAsOf": lag["dailyAsOf"],
        # 周线若 L1 没给，就是 L2 从日线聚合出来的——来源必须说清，
        # 否则三个月后没人知道这张图是哪来的。
        "source": _series_source(ctx, symbol, level),
    }


def stock_multi(symbol, levels, ctx=None):
    """多周期序列：**一个 ctx、一次读盘、一次序列化**。

    原来是前端按周期各发一次 `/api/stock`，每个请求各造 ctx、各读一遍事实表。
    这里复用 `stock()` 做单周期组装（公式与来源只有一处），只把 ctx 提出来共用。
    """
    levels = list(levels or [])
    for lv in levels:
        if lv not in scan.LEVELS:
            raise ValueError("未知级别: %s（合法：%s）" % (lv, ", ".join(scan.LEVELS)))

    ctx = ctx or _ctx()
    # 完全没有这个标的 → 404；只是一次判断，不为每个周期重复问。
    if not ctx.has_kline(symbol, "daily"):
        raise KeyError(symbol)

    series = {}
    as_of = None
    for lv in levels:
        data = stock(symbol, lv, ctx=ctx)
        series[lv] = data
        if as_of is None and data.get("asOf"):
            as_of = data["asOf"]
    return {"symbol": symbol, "levels": levels, "series": series, "asOf": as_of}


def overview(date=None, concept=None, sub=None, anomalies=False):
    """**一次页面加载 = 一次请求 = 一轮 build。**

    概念页原来发两个请求：一个概念详情、一个观察台。两个请求各自造 ctx、
    各自 build 一轮，同一屏把 6 个周期 × 85 只算两遍。
    这不是"缓存没加"，是**边界挂错了层**——ctx 的寿命应该是"这次请求"，
    而页面要的两块数据应该在同一次请求里出。

    返回 {"daily": ..., "concept": ...}；概念不存在就抛 KeyError，
    由 app 层翻成 404（判断留在这里，不搬到路由里）。
    带 `concept` 时 daily 只保留概念页真正用的字段（asOf / g3Passed），
    不再整份 brief 传下来。
    """
    ctx = _ctx(date)
    daily_payload = daily(date, ctx)
    out = {}
    if concept:
        out["concept"] = concept_detail(concept, sub, ctx=ctx,
                                        brief_rows=daily_payload.get("brief"))
        out["daily"] = {"asOf": daily_payload.get("asOf"),
                        "g3Passed": daily_payload.get("g3Passed")}
    else:
        out["daily"] = daily_payload
    if anomalies:
        # 异常本来就在 daily 里；单独取一次只是为了不逼调用方从 daily 里挖，
        # **复用同一个 ctx**，不会再算一轮。
        out["anomalies"] = daily_payload["anomalies"]
    return out
