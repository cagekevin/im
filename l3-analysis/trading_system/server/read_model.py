"""读模型：页面/API 的唯一组装点。

**这里只调一次 `executor.build_levels()`。**

为什么是 build_levels 而不是 build（2026-12-05 改）：
`build("daily")` 只跑一个周期，**看不到别的周期**，所以共振级永远是 None
（页面显示"算不出"）。而共振是"几个周期在说同一件事"，
必须跨周期汇总——那是 `build_levels()` 的活。

单周期 `build()` 仍然保留，它是"跑一个周期"的原语，但**页面不许用它**。
服务里再拼一遍 `scan + derive + decide` 就是第三条链路——两个页面拿到的"能不能开"
可能不同，而错误不会报出来。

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

import store  # noqa: E402
import concepts
import decide
import events
import executor
import indicators
import l2_in
import l2_out
import paths_l3 as paths
import periods
import bars as bar_io
import scan
import timeutil

# 标的名是元数据，不常变。只缓存它，不缓存 bar 序列（架构 4.3 约束 3）
_NAME_CACHE = {}

# build_levels 的结果缓存。
#
# 为什么必须缓存（2026-12-05）：
# 一次 build_levels 要扫 5 个周期 × 82 只票、读 37 万行 JSON，实测 3-7 秒。
# 而页面一次加载会调 daily() 一次、anomalies() 一次、概念页再一次——
# 每次都全量重算，页面就要等十几秒。测试里更明显：123 个测试 94 秒。
#
# **缓存键里必须带事实表的修改时间**：事实表是只追加的，
# 新增一行 → mtime 变 → 缓存失效。这样"有新数据就重算，没新数据就用缓存"，
# 不会出现"页面显示的是昨天的判断"。
#
# 不缓存历史日（`_payload_from_archive`）：它读的是事件流截断，
# 本来就快，而且历史不会变，缓存它只是多一份要维护的东西。
_BUILD_CACHE = {"key": None, "value": None}


def _facts_stamp():
    """事实表的指纹：每层「文件数 + 总字节 + 最新 mtime」，三层拼起来。

    为什么不能只看目录 mtime：追加发生在文件里，目录的 mtime 不变，
    所以"新算了一根 Bar"目录看不出来。真正会变的是文件本身。

    为什么不是"取了目录 mtime 就不用遍历文件"（旧注释这么说，代码却不是）：
    那不成立——目录 mtime 对追加无感。要么看文件，要么缓存永不失效。

    为什么用 scandir 而不是 listdir + getsize：
    scandir 的 DirEntry 自带 stat 缓存，一次遍历就够；分开写要对每个文件
    再拼一次路径、再 stat 一次。516 个文件（6 周期 × 86 只）就是 516 次
    多余的系统调用，而**每次页面请求都会调一次这个函数**。

    为什么带上 mtime 而不是只有字节数：schema 升级会整文件原子替换，
    换了内容大小可能一模一样——只看字节数会拿旧缓存算出旧数字。
    """
    base = os.path.join(os.path.dirname(l2_out.facts_path("daily", "X")), "..")
    base = os.path.abspath(base)
    if not os.path.isdir(base):
        return None
    parts = []
    with os.scandir(base) as it:
        levels = sorted((e for e in it if e.is_dir()), key=lambda e: e.name)
    for lve in levels:
        n = size = newest = 0
        with os.scandir(lve.path) as it:
            for f in it:
                if not f.name.endswith(".jsonl"):
                    continue
                try:
                    st = f.stat()
                except OSError:
                    continue
                n += 1
                size += st.st_size
                if st.st_mtime_ns > newest:
                    newest = st.st_mtime_ns
        parts.append("%s:%d:%d:%d" % (lve.name, n, size, newest))
    return "|".join(parts)


def invalidate_cache():
    """让缓存失效。**任何写操作之后必须调这个。**

    否则页面还会显示写之前的判断——而人会以为"我点了按钮但没生效"。
    这是缓存唯一的接口，不要在别处直接改 _BUILD_CACHE。
    """
    _BUILD_CACHE["key"] = None
    _BUILD_CACHE["value"] = None


def build_cached(date=None):
    """带缓存地跑一轮。同一份事实表不重复算。

    **"今天"和"不传日期"是同一件事**（2026-12-05 修）：
    `build_levels(None, date)` 里 `today = date or 现在`，传今天的日期和不传
    得到的是同一轮结果。但缓存键里它们原本是两个不同的值，于是
    观察台走 `build_cached("2026-12-05")`、概念页走 `build_cached()`，
    **同一个页面加载把 6 个周期 × 85 只算了两遍**（实测快照生成 2.5 秒白烧）。
    键归一化之后只剩一轮。
    """
    key_date = None if (not date or date == timeutil.today()) else date
    key = (key_date, _facts_stamp())
    if _BUILD_CACHE["key"] == key:
        return _BUILD_CACHE["value"]
    b = executor.build_levels(None, key_date)
    _BUILD_CACHE["key"] = key
    _BUILD_CACHE["value"] = b
    return b

# "被放弃的"三个原因码：钱不够 / 概念满 / 现金不足。
# 与 executor 的 SKIP_WRITE_REASONS 同一口径——那边是"要落盘留痕的放弃"，
# 这边是"要在快照上列名字的放弃"。改一处必须改两处，测试钉住它。
DECISION_REASONS = ("quota_insufficient", "concept_limit", "no_cash")


def _name(symbol, level):
    key = (symbol, level)
    if key not in _NAME_CACHE:
        _NAME_CACHE[key] = bar_io.symbol_name(symbol, level)
    return _NAME_CACHE[key]


def _source(symbol, level):
    """这个数字从哪个文件来。验收 8 要的就是这一列。路径从 owner 取，不硬编码。

    统一成正斜杠：路径是**给人看/给前端用**的标识，不是本地文件句柄。
    Windows 上 os.path.relpath 给反斜杠，页面源码列会变成
    `l1-base\\data\\kline\\...`，同一份代码在两个平台产出不同的 JSON，
    前端拼 URL、日志比对、测试断言全得跟着平台变。
    """
    return paths.rel(l2_in.kline_path(symbol, level))


def _facts(level, symbol, memo=None):
    """取一只票一个周期的事实序列。`memo` 给了就在**同一次组装内**复用。

    `store.read_facts` 已经按 (mtime, size) 缓存了解析结果，但每次调用仍要做
    `exists` + `stat` 两次系统调用。观察台一次组装要问「6 个周期 × 84 只」，
    概念页再问一遍同样几只票的日线——同一份文件在一轮里被 stat 三五次。

    这里不重复实现缓存，只是把"这次请求已经问过了"记下来：
    事实在这一轮里不会变，问第二次没有任何新信息。
    """
    if memo is None:
        return store.read_facts(level, symbol)
    key = (level, symbol)
    if key not in memo:
        memo[key] = store.read_facts(level, symbol)
    return memo[key]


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


def levels_view():
    """给页面看的周期表：**名字合法 + 实际有多少只**。

    可用 = L1 有原始 K 线 **或** L2 事实表有数据。
    2026-12-05 修正：周线是 L2 从日线聚合的，L1 根本没有周线文件，
    原来只看 l2_in.kline_levels() 就把它标成 symbols=0 →
    前端详情页把周线置灰、显示"未接入"，可事实表里明明有 86 只。
    能看的是事实表，不是原始文件——用事实表判可用才对。
    """
    capable = l2_in.kline_levels()
    facts = l2_out.fact_levels()
    out = []
    for key in periods.order(periods.KNOWN):
        n = max((capable.get(key) or {}).get("symbols", 0), facts.get(key, 0))
        out.append({"key": key, "cn": periods.cn(key), "symbols": n})
    return out


# ---------------------------------------------------------------------------
# 由 build() 组装（今天，现算）
# ---------------------------------------------------------------------------

def _market(b):
    """大盘成员的当日状态。成员来自清单的「大盘」概念，不是写死的四只。"""
    out = []
    res = b.get("resonance") or {}
    for sym in executor.indices():
        f = b["fact_index"].get((sym, "daily"))
        if not f:
            continue
        out.append({
            "symbol": sym, "level": "daily",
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


def _concept_of(symbol):
    """这只票属于哪些概念。清单是人的意图、不常变，缓存一份反查表。"""
    global _CONCEPT_MAP
    if _CONCEPT_MAP is None:
        m = {}
        for cname, members in concepts.members_by_concept().items():
            if cname.startswith("_"):
                continue
            for sym in members:
                m.setdefault(sym, []).append(cname)
        _CONCEPT_MAP = m
    return _CONCEPT_MAP.get(symbol, [])


_CONCEPT_MAP = None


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


def _watchlist(b):
    dec = {(d.symbol, d.level): d for d in b["decisions"]}
    out = []
    for w in b["state"]["watchlist"]:
        f = b["fact_index"].get((w["symbol"], w["level"]))
        d = dec.get((w["symbol"], w["level"]))
        out.append({
            "symbol": w["symbol"], "level": w["level"],
            "concepts": _concept_of(w["symbol"]),
            "cdDate": w.get("cdDate"),
            "days": w.get("days"),
            "lifecycleUsed": bool(w.get("lifecycleUsed")),
            # 周期共振：有几个周期在各自 5 日窗口内出过同方向 CD。
            # None = 算不出（不许填 1）。前端显示"算不出"，不显示"1 级"。
            "resonanceLevels": resonance_levels(b, w["symbol"]),
            "resonanceText": resonance_desc(b, w["symbol"]),
            "close": f.close if f else None,
            "blueUpper": f.blueUpper if f else None,
            "blueLower": f.blueLower if f else None,
            "distBlueUpper": f.distBlueUpper if f else None,
            "asOf": f.asOf if f else None,
            "action": d.action if d else "none",
            "reason": d.reason if d else None,
            "reasonText": decide.REASONS.get(d.reason, "") if d else "仅观察",
            # 页面只看这个布尔值决定要不要给"模拟开仓"按钮。
            # 不给它，前端就得自己认 already_open / quota_insufficient 这些码——
            # 那就是把判据搬到页面，两套真相（Plan6 G-6a ⑧）。
            "canOpen": bool(d and d.action == "open"),
        })
    return out


def _concepts(memo=None):
    """按**子类**分行统计窗口内的 CD 命中。

    口径（2026-12-05，PRD 5.6）：
    1. 不跨子类合并。"比特币·挖矿"和"比特币·交易/持有"不是一件事。
    2. **窗口 = 5 个交易日**，不是"今天这一根"。
       CD 平均 65 根才出现一次，只看今天会漏掉 92%。
    3. 分母是**有数据的成员**，不是全部成员。
       缺数据会压低比例导致永不触发，所以分母要诚实。

    **数据从事实表数，不从 signals 反推。**
    signals 只含"今天这一根"的 CD，用它算窗口必然错。

    `memo` 是同一次装箱（`_payload`）里事实读取的复用表：
    概念成员和清单标的在 daily 上大面积重叠，各问一遍就是各 stat 一遍。
    """
    level = "daily"
    n = periods.bars_per_5_days(level)
    out = []
    for cname, sub, syms in concepts.by_subconcept():
        have = 0
        buy = sell = 0
        chg_sum = 0.0
        chg_n = 0
        for sym in syms:
            window = _facts(level, sym, memo)[-n:]
            if not window:
                continue
            have += 1
            if any(f.get("cdBuy") for f in window):
                buy += 1
            if any(f.get("cdSell") for f in window):
                sell += 1
            chg = window[-1].get("chg")
            if chg is not None:
                chg_sum += float(chg)
                chg_n += 1
        out.append({
            "concept": cname, "sub": sub, "level": level,
            "members": len(syms),
            "haveData": have,
            "buyHits": buy,
            "sellHits": sell,
            "chg": round(chg_sum / chg_n, 2) if chg_n else None,
            "windowBars": n,
        })
    return out


def _account(b):
    """账户快照。

    这三个数都是加总，不含判断（判断在 decide）。放在读模型里是因为
    账本页和观察台都要看，但谁都不该自己再算一遍。

    `openCost` 用成本不用市值：现金 = 本金 − 持仓成本 + 已实现，
    这样四个数能对上（用市值的话，"占用 + 现金 ≠ 本金"）。
    """
    params = b["params"]
    capital = params["capital"]
    open_cost = sum((p.get("qty") or 0) * (p.get("entry") or 0)
                    for p in b["state"]["positions"])
    # 持仓的买入佣金也算已花出去的钱，否则"现金 − 占用 = 本金"对不上
    open_fee = sum(p.get("fee") or 0 for p in b["state"]["positions"])
    realized = sum((r.get("pnl") or 0) for r in b["state"]["ledger"])
    # 已平仓那部分佣金已经含在 pnl 里，不重复扣
    fees = round(sum((r.get("fee") or 0) for r in b["state"]["ledger"]) + open_fee, 2)
    return {
        "capital": capital,
        "positionSize": params["positionSize"],
        "openCost": round(open_cost, 2),
        "openFee": round(open_fee, 2),
        "realized": round(realized, 2),
        "fees": fees,
        "cash": round(capital - open_cost - open_fee + realized, 2),
        "openCount": len(b["state"]["positions"]),
        "closedCount": len(b["state"]["ledger"]),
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


def _brief_for(symbols, use_watchlist_order=True, memo=None):
    """给定标的集合 → 多周期简表。观察台和概念页共用同一套口径。

    use_watchlist_order=True 时按 watchlist 概念顺序排（观察台）；
    False 时按传入 symbols 的顺序排（概念页——概念内部的成员顺序就是配置顺序）。
    """
    return _brief_impl(symbols, use_watchlist_order, memo)


def _brief(b, memo=None):
    """全量简表：一只票一行，各周期横向铺开。观察台用。"""
    return _brief_for(decide.watch_symbols(), use_watchlist_order=True, memo=memo)


def _brief_impl(symbols, use_watchlist_order, memo=None):
    """_brief_for 的实现：从给定标的算多周期简表。"""
    cd_by = {}
    by_sym = {}
    all_levels = [lv for lv in periods.order(periods.KNOWN)
                  if lv in l2_out.fact_levels()]
    for lv in all_levels:
        n = periods.bars_per_5_days(lv)
        for sym in symbols:
            rows = _facts(lv, sym, memo)
            if not rows:
                continue
            window = rows[-n:]
            has_buy = any(f.get("cdBuy") for f in window)
            has_sell = any(f.get("cdSell") for f in window)
            if has_buy or has_sell:
                cd_by[(sym, lv)] = "buy" if has_buy else "sell"
            row = dict(rows[-1])
            row["level"] = lv
            row["symbol"] = sym
            by_sym.setdefault(sym, {})[lv] = _LastFact(row)

    main_level = decide.default_level()
    if use_watchlist_order:
        ordered = []
        for _c, members in concepts.members_by_concept().items():
            for sym in members:
                if sym in by_sym and sym not in ordered:
                    ordered.append(sym)
        ordered += [s for s in sorted(by_sym) if s not in ordered]
    else:
        ordered = [s for s in symbols if s in by_sym]

    return _assemble_brief_rows(ordered, by_sym, cd_by, main_level)


def _assemble_brief_rows(ordered, by_sym, cd_by, main_level):
    order = periods.order(periods.KNOWN)   # 一次算好，不要在每只票里再问一遍
    rows = []
    for sym in ordered:
        levels = by_sym[sym]
        main = levels.get(main_level) or next(iter(levels.values()))
        row = {
            "symbol": sym,
            "name": _name(sym, main.level),
            "concepts": _concept_of(sym),
            "level": main.level,
            "close": main.close,
            "chg": main.get("chg"),
            "blueUp": main.blueUpper, "blueDn": main.blueLower,
            "position": main.position,
            "distBlueUpper": main.distBlueUpper,
            "chg20": main.chg20, "chg60": main.chg60,
            "distHigh": main.distHigh, "pct250": main.pct250,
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


def _payload(b):
    breach = b["breach"]
    # 一轮组装里概念表和简表问的是**同一批票的同一批文件**：
    # 概念页按概念成员数 5 日 CD，简表按清单标的数据 6 个周期。
    # 两者在 daily 上大面积重叠，共用一份 memo 就只 stat 一次。
    memo = {}
    return {
        "date": b["today"],
        "asOf": b["as_of"],
        "paramsVersion": b["version"],
        "runId": b["runId"],
        "scope": b["scope"],
        "archived": False,
        "g3Passed": g3_passed(),
        # 事件流按 (mtime, size) 缓存，这里不再是一轮一次全量重读
        "eventsCount": len(events.load_events()),
        "market": _market(b),
        "breachCount": breach["actual"],
        "breachEffective": breach["effective"],
        "breachMissing": breach["missing"],
        "quotaPct": round(decide.quota_ratio(breach["effective"], b["params"]) * 100, 4),
        "watchlist": _watchlist(b),
        "positions": [_with_text(p) for p in b["state"]["positions"]],
        "ledger": [_with_text(x) for x in b["state"]["ledger"]],
        "account": _account(b),
        "concepts": _concepts(memo),
        "actions": _actions(b),
        "anomalies": _anomalies(b["anomalies"]),
        "brief": _brief(b, memo),
        "gaps": _gaps(b),
        # 日期条：最近 10 个交易日（最新在前）。前端据此渲染"回看"按钮。
        "recentDates": recent_dates(10),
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

def _events_until(date):
    """截到某天（含）为止的事件。

    `derive()` 不会自己按日期过滤，它只是拿 as_of 当"多少天"的基准。
    要回看某天的持有状态，必须先把事件截断——这是"读当时的状态"，
    和"用今天的代码重算当时的判断"是两件事，PRD 3.5.1 只禁止后者。
    """
    return [e for e in events.load_events() if (e.get("date") or "") <= date]


def _watchlist_history(st, by_sym):
    """历史观察池：状态由事件流还原，判定（action/reason）当时没落盘就留空。"""
    out = []
    for w in st["watchlist"]:
        r = by_sym.get((w["symbol"], w["level"]))
        out.append({
            "symbol": w["symbol"], "level": w["level"],
            "concepts": _concept_of(w["symbol"]),
            "cdDate": w.get("cdDate"),
            "days": w.get("days"),
            "lifecycleUsed": bool(w.get("lifecycleUsed")),
            "close": r["close"] if r else None,
            "blueUpper": r["blueUpper"] if r else None,
            "blueLower": r["blueLower"] if r else None,
            "distBlueUpper": r["distBlueUpper"] if r else None,
            "asOf": r["asOf"] if r else None,
            "action": "none",
            "reason": None,
            "reasonText": "该日判定未落盘",
        })
    return out


def _payload_from_archive(date):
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
    evs = _events_until(date)
    st = events.derive(evs, as_of=date)

    # 每只票在 date 当天（或之前最近一根）的事实。
    # 记下结果而不是重算：指数在 market 里查过一遍，breachMissing 又要问一次，
    # 观察池的票也可能和指数重叠。None 也要记住（"确认没有"也是结论）。
    fact_at = {}

    def _fact_at(symbol, level):
        key = (symbol, level)
        if key in fact_at:
            return fact_at[key]
        rows = [r for r in store.read_facts(level, symbol)
                if (r.get("asOf") or "")[:10] <= date]
        fact_at[key] = rows[-1] if rows else None
        return fact_at[key]

    # 大盘：成员来自清单的「大盘」概念
    market = []
    for sym in executor.indices():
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
        watchlist.append({
            "symbol": w["symbol"], "level": w["level"],
            "concepts": _concept_of(w["symbol"]),
            "cdDate": w.get("cdDate"),
            "days": w.get("days"),
            "lifecycleUsed": bool(w.get("lifecycleUsed")),
            "resonance": w.get("resonance"),
            "close": f["close"] if f else None,
            "blueUpper": f["blueUpper"] if f else None,
            "blueLower": f["blueLower"] if f else None,
            "distBlueUpper": f.get("distBlueUpper") if f else None,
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
        "breachMissing": [s for s in executor.indices() if not _fact_at(s, "daily")],
        "quotaPct": None,
        "watchlist": watchlist,
        "positions": [_with_text(p) for p in st["positions"]],
        "ledger": [_with_text(x) for x in st["ledger"]],
        "account": {
            "capital": None, "positionSize": None,
            "openCost": round(sum((p.get("qty") or 0) * (p.get("entry") or 0)
                                  for p in st["positions"]), 2),
            "openFee": round(sum(p.get("fee") or 0 for p in st["positions"]), 2),
            "realized": round(sum((r.get("pnl") or 0) for r in st["ledger"]), 2),
            "fees": round(sum((r.get("fee") or 0) for r in st["ledger"]), 2),
            "cash": None,
            "openCount": len(st["positions"]),
            "closedCount": len(st["ledger"]),
        },
        "concepts": [],
        "actions": {"open": [], "close": [], "skipped": []},
        "anomalies": st.get("anomalies") or [],
        "brief": [],
        "gaps": ["历史页 = 截断到该日的事件流 + 事实表里 asOf ≤ 该日的最后一根",
                 "action/reason 当时未落盘，历史页留空，不补判"],
        "recentDates": recent_dates(10),
        "isToday": False,
    }


def concept_detail(name, sub=None, days=10):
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
    level = "daily"
    all_members = concepts.members(name)
    if sub:
        # 只取该子类的成员
        raw = concepts.load_raw().get(name) or {}
        all_members = list((raw.get("subs") or {}).get(sub) or [])

    if not all_members:
        raise KeyError(name)

    # CD 视图统一 5 日窗口、全周期，直接取 executor 已算好的 resonance_map。
    # 不再单独算 10 日 daily 矩阵——那是重复计算，且口径和共振不一致。
    b = build_cached()
    dec = {(d.symbol, d.level): d for d in b["decisions"]}
    pool = {(w["symbol"], w["level"]): w for w in b["state"]["watchlist"]}

    rows_out = []
    memo = {}
    for sym in all_members:
        facts = _facts(level, sym, memo)
        w = pool.get((sym, level)) or {}
        d = dec.get((sym, level))
        state = {
            "inPool": bool(w),
            "cdDate": w.get("cdDate"),
            "days": w.get("days"),
            "cdBuyLevels": resonance_levels(b, sym, "buy"),
            "cdSellLevels": resonance_levels(b, sym, "sell"),
            "action": d.action if d else "none",
            "reason": d.reason if d else None,
            "reasonText": decide.REASONS.get(d.reason, "") if d else "仅观察",
            "canOpen": bool(d and d.action == "open"),
        }
        if not facts:
            rows_out.append(dict({
                "symbol": sym, "name": _name(sym, level),
                "haveData": False,
                "position": None, "close": None,
                "blueUpper": None, "blueLower": None,
                "yellowUpper": None, "yellowLower": None,
                "distBlueUpper": None, "asOf": None,
            }, **state))
            continue
        last = facts[-1]
        rows_out.append(dict({
            "symbol": sym, "name": _name(sym, level),
            "haveData": True,
            "position": last.get("position"),
            "close": last.get("close"),
            "blueUpper": last.get("blueUpper"),
            "blueLower": last.get("blueLower"),
            "yellowUpper": last.get("yellowUpper"),
            "yellowLower": last.get("yellowLower"),
            "distBlueUpper": last.get("distBlueUpper"),
            "asOf": last.get("asOf"),
        }, **state))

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

    return {
        "concept": name, "sub": sub, "level": level,
        "summary": summary,
        "members": rows_out,
        "isToday": True,
    }


def recent_dates(n=10):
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
    idx = executor.indices()
    if not idx:
        return []
    rows = store.read_facts("daily", idx[0])
    ds = sorted({(r.get("asOf") or "")[:10] for r in rows if r.get("asOf")},
                reverse=True)
    return ds[:n]


# ---------------------------------------------------------------------------
# 对外
# ---------------------------------------------------------------------------

def daily(date=None):
    """今日读模型。date 早于今天 → 读落盘，缺就 not_archived。"""
    today = timeutil.today()
    if date and date < today:
        return _payload_from_archive(date)

    return _payload(build_cached(date))


def _lag_vs_daily(symbol, level, as_of):
    """这个周期的数据比日线落后多少。

    30m 停在 12-02、日线已经 12-03 时，图会少一天。asOf 本身是对的，
    但页面如果不标出来，人会以为"这天就这样"。
    """
    if level == "daily":
        return {"lagging": False, "dailyAsOf": as_of}
    dbars, gap = bar_io.load_bars(symbol, "daily")
    if gap or not dbars:
        return {"lagging": False, "dailyAsOf": None}
    daily_as_of = dbars[-1]["ts"]
    a, b = timeutil.parse(as_of), timeutil.parse(daily_as_of)
    return {"lagging": bool(a and b and a < b), "dailyAsOf": daily_as_of}


def _series_source(symbol, level):
    """这个周期的序列从哪个文件来（周线可能是 L2 从日线聚合的）。"""
    if level == "weekly" and not l2_in.kline_exists(symbol, level):
        return "derived:weekly<-daily（L2 从日线聚合）"
    return _source(symbol, level)


def stock_facts(symbol, level="daily"):
    """一根 Bar 的摘要 + 来源。**不铺整条序列。**

    快照页要对每只票写一行：最后一根的 OHLC、梯子位置、CD 命中次数。
    用 `stock()` 等于为每只票铺 6 条和全历史等长的数组，然后只取最后一个元素——
    85 只票 × 6 条 × 600 根，全是造出来就扔的列表。

    没有事实表就返回 None（"还没算"由调用方决定怎么显示，不在这里编）。
    """
    level = _main_level(level)
    facts = store.read_facts(level, symbol)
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
        "source": _series_source(symbol, level),
    }


def stock(symbol, level="daily"):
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
    facts = store.read_facts(level, symbol)
    if not facts:
        # 完全没有这个标的 → 404；只是这个周期没算 → 200 + not_ingested
        if not l2_in.kline_exists(symbol, "daily"):
            raise KeyError(symbol)
        return {"symbol": symbol, "level": level, "bars": [],
                "reason": "not_ingested", "asOf": None, "lastBarAt": None,
                "lagging": False, "dailyAsOf": None}

    lag = _lag_vs_daily(symbol, level, facts[-1]["asOf"])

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
        "source": _series_source(symbol, level),
    }


def anomalies():
    """异常清单。**直接取缓存里的那一份**，不为一个字段把整个 payload 拼一遍。

    以前是 `_payload(build_cached())["anomalies"]`：build 有缓存，
    但 `_market` / `_watchlist` / `_concepts` / `_brief` / `_account` / `_actions`
    全部白组装一次，只为拿最后那个数组。`/api/anomalies` 一次请求就是几万次函数调用。
    """
    return _anomalies(build_cached()["anomalies"])
