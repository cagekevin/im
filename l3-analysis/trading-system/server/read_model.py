"""读模型：页面/API 的唯一组装点。

**这里只调一次 `executor.build()`。**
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

HERE = os.path.dirname(os.path.abspath(__file__))
# 读模型是 L3 的呈现层：组装 L3 判定 + L2 Fact 给页面。
_L2 = os.path.abspath(os.path.join(HERE, "..", "..", "..", "l2-processing"))
sys.path.insert(0, HERE)                     # server（store）
sys.path.insert(0, os.path.dirname(HERE))    # trading-system（L3）
sys.path.insert(0, _L2)                      # L2 根（scan / paths / indicators）
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "ledger"))  # L2 交易线（events / writer / money）

import store  # noqa: E402
import concepts
import constants
import decide
import events
import executor
import indicators
import l2_in
import l2_out
import paths_l3 as paths
import periods
import scan
import timeutil

# 标的名是元数据，不常变。只缓存它，不缓存 bar 序列（架构 4.3 约束 3）
_NAME_CACHE = {}

# "被放弃的"三个原因码：钱不够 / 概念满 / 现金不足。
# 与 executor 的 SKIP_WRITE_REASONS 同一口径——那边是"要落盘留痕的放弃"，
# 这边是"要在快照上列名字的放弃"。改一处必须改两处，测试钉住它。
DECISION_REASONS = ("quota_insufficient", "concept_limit", "no_cash")


def _name(symbol, level):
    key = (symbol, level)
    if key not in _NAME_CACHE:
        _NAME_CACHE[key] = scan.symbol_name(symbol, level)
    return _NAME_CACHE[key]


def _source(symbol, level):
    """这个数字从哪个文件来。验收 8 要的就是这一列。路径从 owner 取，不硬编码。

    统一成正斜杠：路径是**给人看/给前端用**的标识，不是本地文件句柄。
    Windows 上 os.path.relpath 给反斜杠，页面源码列会变成
    `l1-base\\data\\kline\\...`，同一份代码在两个平台产出不同的 JSON，
    前端拼 URL、日志比对、测试断言全得跟着平台变。
    """
    return paths.rel(l2_in.kline_path(symbol, level))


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

    两个来源分开，不许混：
      · 名字（weekly/daily/4h…）来自 `periods.KNOWN` —— 语法层
      · 有没有数据来自 `l2_in.kline_levels()` —— L1 的探测事实

    合并成一张表，前端才知道"这档存在但现在没有数据"，
    而不是渲染一个点进去空的按钮。
    """
    capable = l2_in.kline_levels()
    out = []
    for key in periods.order(periods.KNOWN):
        n = (capable.get(key) or {}).get("symbols", 0)
        out.append({"key": key, "cn": periods.cn(key), "symbols": n})
    return out


# ---------------------------------------------------------------------------
# 由 build() 组装（今天，现算）
# ---------------------------------------------------------------------------

def _market(b):
    out = []
    for sym in constants.INDICES:
        f = b["fact_index"].get((sym, "daily"))
        if not f:
            continue
        out.append({
            "symbol": sym, "level": "daily",
            "close": f.close,
            "blueUp": f.blueUpper, "blueDn": f.blueLower,
            "yellowUp": f.yellowUpper, "yellowDn": f.yellowLower,
            "position": f.position,
            "blueOverYellow": bool(f.blueOverYellow),
            "asOf": f.asOf, "source": _source(sym, "daily"), "bars": f.bars,
        })
    return out


def _watchlist(b):
    dec = {(d.symbol, d.level): d for d in b["decisions"]}
    out = []
    for w in b["state"]["watchlist"]:
        f = b["fact_index"].get((w["symbol"], w["level"]))
        d = dec.get((w["symbol"], w["level"]))
        out.append({
            "symbol": w["symbol"], "level": w["level"],
            "cdDate": w.get("cdDate"),
            "days": w.get("days"),
            "lifecycleUsed": bool(w.get("lifecycleUsed")),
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


def _concepts(b):
    """按**子类**分行统计"今天这一根"的 CD 命中。

    两个刻意的口径：
    1. 不跨子类合并（PRD 5.6）。"比特币·挖矿"和"比特币·交易/持有"不是一件事。
    2. 命中数只代表**今天这一根 Bar**，不是 5 个交易日窗口。所以前端表头写"今日 CD"，
       不写"共振"——叫共振而算的是单根，就是撒谎。

    `haveData` 是分母：成员不在扫描范围内时它会是 0，那时命中数必然 0，
    页面必须把这件事说出来，而不是显示一行 0 让人以为"今天没共振"。
    """
    cd_buy = {s.symbol for s in b["signals"] if s.kind == "cd_buy"}
    cd_sell = {s.symbol for s in b["signals"] if s.kind == "cd_sell"}
    have = set(b["fact_index"])
    out = []
    for cname, sub, syms in concepts.by_subconcept():
        out.append({
            "concept": cname, "sub": sub, "level": "daily",
            "members": len(syms),
            "haveData": sum(1 for s in syms if (s, "daily") in have),
            "buyHits": sum(1 for s in syms if s in cd_buy),
            "sellHits": sum(1 for s in syms if s in cd_sell),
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


def _brief(b):
    """全量简表：前端搜索、跳详情页用。只放展示字段。"""
    cd_buy = {s.symbol for s in b["signals"] if s.kind == "cd_buy"}
    cd_sell = {s.symbol for s in b["signals"] if s.kind == "cd_sell"}
    rows = []
    for f in sorted(b["facts"], key=lambda x: x.symbol):
        rows.append({
            "symbol": f.symbol, "name": _name(f.symbol, f.level),
            "close": f.close,
            "blueUp": f.blueUpper, "blueDn": f.blueLower,
            "position": f.position,
            "distBlueUpper": f.distBlueUpper,
            "chg20": f.chg20, "chg60": f.chg60,
            "distHigh": f.distHigh, "pct250": f.pct250,
            "cdBuy": 1 if f.symbol in cd_buy else 0,
            "cdSell": 1 if f.symbol in cd_sell else 0,
            "asOf": f.asOf, "source": _source(f.symbol, f.level),
        })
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
    return {
        "date": b["today"],
        "asOf": b["as_of"],
        "paramsVersion": b["version"],
        "runId": b["runId"],
        "scope": b["scope"],
        "archived": False,
        "g3Passed": g3_passed(),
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
        "concepts": _concepts(b),
        "actions": _actions(b),
        "anomalies": _anomalies(b["anomalies"]),
        "brief": _brief(b),
        "gaps": _gaps(b),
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
    out = ["共振级算不出：周线等周期 L1 未提供，L2 尚无跨周期联算；账本显示「算不出」而非 1 级"]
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


def _payload_from_archive(date, rows):
    """历史读模型：持仓/账本/观察池由事件流还原到该日。

    ⚠️ 不许返回空数组。事件是 0 条时返回空是"真的没有"，
    有持仓时返回空就是假话——页面会显示"无持仓、无账本"，而人信了。
    只有**判定**（action/reason）可以留空：那东西当时没落盘，补就是编。
    """
    by_sym = {(r["symbol"], r["level"]): r for r in rows}
    st = events.derive(_events_until(date), as_of=date)
    market = []
    for sym in constants.INDICES:
        r = by_sym.get((sym, "daily"))
        if not r:
            continue
        market.append({
            "symbol": sym, "level": "daily",
            "close": r["close"],
            "blueUp": r["blueUpper"], "blueDn": r["blueLower"],
            "yellowUp": r["yellowUpper"], "yellowDn": r["yellowLower"],
            "position": r["position"],
            "blueOverYellow": bool(r["blueOverYellow"]),
            "asOf": r["asOf"], "source": _source(sym, "daily"), "bars": r["bars"],
        })

    return {
        "date": date,
        "asOf": max((r["asOf"] for r in rows), default=None),
        "paramsVersion": None,
        "runId": rows[0].get("runId") if rows else None,
        "scope": "archive",
        "archived": True,
        "g3Passed": g3_passed(),
        "eventsCount": len(_events_until(date)),
        "market": market,
        "breachCount": sum(1 for m in market if m["position"] == 0),
        "breachEffective": sum(1 for m in market if m["position"] == 0),
        "breachMissing": [s for s in constants.INDICES if (s, "daily") not in by_sym],
        "quotaPct": None,
        "watchlist": _watchlist_history(st, by_sym),
        "positions": [_with_text(p) for p in st["positions"]],
        "ledger": [_with_text(x) for x in st["ledger"]],
        "account": {
            "capital": None, "positionSize": None,
            "openCost": round(sum((p.get("qty") or 0) * (p.get("entry") or 0)
                                  for p in st["positions"]), 2),
            "openFee": round(sum(p.get("fee") or 0 for p in st["positions"]), 2),
            "realized": round(sum((r.get("pnl") or 0) for r in st["ledger"]), 2),
            "fees": round(sum((r.get("fee") or 0) for r in st["ledger"]), 2),
            "cash": None,      # 历史日没有当时的参数版本，不推算现金
            "openCount": len(st["positions"]),
            "closedCount": len(st["ledger"]),
        },
        "concepts": [],
        "actions": {"open": [], "close": [], "skipped": []},
        "anomalies": st.get("anomalies") or [],
        "brief": [],
        "gaps": ["历史读模型 = 当日落盘 Fact + 截断到当日的事件流",
                 "action/reason 当时未落盘，历史页留空，不补判"],
    }


# ---------------------------------------------------------------------------
# 对外
# ---------------------------------------------------------------------------

def daily(date=None):
    """今日读模型。date 早于今天 → 读落盘，缺就 not_archived。"""
    today = timeutil.today()
    if date and date < today:
        rows = store.load_facts(date)
        if rows is None:
            return {"date": date, "error": {
                "code": "not_archived",
                "message": "该日没有落盘 Fact，不重算历史（PRD 3.5.1）",
                "detail": {"path": l2_out.rel(l2_out.facts_path(date))},
            }}
        return _payload_from_archive(date, rows)

    return _payload(executor.build("daily", date))


def _lag_vs_daily(symbol, level, as_of):
    """这个周期的数据比日线落后多少。

    30m 停在 12-02、日线已经 12-03 时，图会少一天。asOf 本身是对的，
    但页面如果不标出来，人会以为"这天就这样"。
    """
    if level == "daily":
        return {"lagging": False, "dailyAsOf": as_of}
    dbars, gap = scan.load_bars(symbol, "daily")
    if gap or not dbars:
        return {"lagging": False, "dailyAsOf": None}
    daily_as_of = dbars[-1]["ts"]
    a, b = timeutil.parse(as_of), timeutil.parse(daily_as_of)
    return {"lagging": bool(a and b and a < b), "dailyAsOf": daily_as_of}


def stock(symbol, level="daily"):
    """任意标的的序列。现算，不缓存。

    不预置档案：磁盘有 K 线就画，没有就 unknown_symbol。
    某周期没接 → bars 为空 + reason=not_ingested，**不画假图**。
    """
    level = _main_level(level)
    if level not in scan.LEVELS:
        raise ValueError("未知级别: %s（合法：%s）" % (level, ", ".join(scan.LEVELS)))

    bars, gap = scan.load_bars(symbol, level)
    if gap == "no_file":
        # 完全没有这个标的 → 404；只是这个周期没接 → 200 + not_ingested
        if not l2_in.kline_exists(symbol, "daily"):
            raise KeyError(symbol)
        return {"symbol": symbol, "level": level, "bars": [],
                "reason": "not_ingested", "asOf": None, "lastBarAt": None,
                "lagging": False, "dailyAsOf": None}
    if gap:
        return {"symbol": symbol, "level": level, "bars": [],
                "reason": gap, "asOf": None, "lastBarAt": None,
                "lagging": False, "dailyAsOf": None}

    closes = [b["close"] for b in bars]
    lad = indicators.ladder([b["high"] for b in bars],
                            [b["low"] for b in bars])
    cd = indicators.cd_signals(closes, [b["high"] for b in bars],
                               [b["low"] for b in bars])

    def hits(flags):
        return [bars[i]["ts"] for i, v in enumerate(flags) if v]

    lag = _lag_vs_daily(symbol, level, bars[-1]["ts"])

    return {
        "symbol": symbol, "level": level,
        "bars": [{"ts": b["ts"], "o": b["open"], "h": b["high"],
                  "l": b["low"], "c": b["close"]} for b in bars],
        "blueUpper": lad["blue_upper"],
        "blueLower": lad["blue_lower"],
        "yellowUpper": lad["yellow_upper"],
        "yellowLower": lad["yellow_lower"],
        "cdBuy": hits(cd["buy"]),
        "cdSell": hits(cd["sell"]),
        "asOf": bars[-1]["ts"],
        "lastBarAt": bars[-1]["ts"],
        "lagging": lag["lagging"],
        "dailyAsOf": lag["dailyAsOf"],
        # 周线若 L1 没给，就是 L2 从日线聚合出来的——来源必须说清，
        # 否则三个月后没人知道这张图是哪来的。
        "source": ("derived:weekly<-daily（L2 从日线聚合）"
                   if level == "weekly"
                   and not l2_in.kline_exists(symbol, level)
                   else _source(symbol, level)),
    }


def anomalies():
    return _payload(executor.build("daily"))["anomalies"]
