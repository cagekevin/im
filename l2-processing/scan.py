"""L2 扫描器：Bar → Fact + Signal。只算数，不下结论（ADR-0001）。

职责边界（写死，别越界）：
- 只读 L1 的 K 线，不改、不补、不修正
- 只输出数值和布尔，不输出"该买/该卖"
- 不读 events.jsonl（谁持仓是阶段 2/3 的事）
- 不写任何文件（Fact/Signal 是派生数据，本阶段不落盘）

真相归属：
- 价格 → L1 l1-base/data/kline/{level}/
- 持仓/观察池 → events.jsonl（本模块无权推断）
- 结论 → L3（本模块无权产生）

用法：
    python scan.py --level daily
    python scan.py --level daily --symbols <代码1>,<代码2>
    python scan.py --level daily --json
"""
import argparse
import json
import os
import sys
from dataclasses import dataclass, asdict

import _boot_l2  # noqa: E402,F401  sys.path 只在这里设一次

import indicators
import l2_in
import paths
import periods
import timeutil

# 合法周期名（名字层，不等于"有数据"）。有数据用 l2_in.kline_levels() 探测。
LEVELS = periods.order(periods.KNOWN)

# 计算黄梯需要 89/90 根，少于这个数结果不可信
MIN_BARS = 90


@dataclass
class Fact:
    """某一根 Bar 上的客观计算结果。字段对齐架构 3.3。"""
    symbol: str
    level: str
    asOf: str          # 该 Bar 的收盘时刻，ISO8601 带时区
    close: float
    open: float
    high: float
    low: float
    blueUpper: float
    blueLower: float
    blueMid: float
    yellowUpper: float
    yellowLower: float
    yellowMid: float
    position: int      # 2 站上 / 1 带内 / 0 跌破
    blueOverYellow: bool
    bars: int          # 参与计算的根数
    rev: int = 1
    ageDays: int = None   # 该 Bar 距 observedAt 的自然日数（陈旧判定交给 L3，L2 只报数）
    # 距离类（页面要的，公式 owner 在 indicators；以前由 process.py 另算一份）
    chg20: float = None       # 20 日涨跌 %
    chg60: float = None       # 60 日涨跌 %
    distHigh: float = None    # 距 250 日高点 %
    pct250: float = None      # 自身 250 日价格分位 0-100
    distBlueUpper: float = None  # 收盘距蓝梯上沿 %（观察列表"距上沿"就是它）


@dataclass
class Signal:
    """客观信号。字段对齐架构 3.4。

    必须带 prevClose / prevLevelValue，否则事后无法复核"是不是真从下方穿上来"。
    """
    symbol: str
    level: str
    asOf: str
    kind: str          # cd_buy | cd_sell | cross_up | break_down
    prevClose: float
    curClose: float
    prevLevelValue: float
    curLevelValue: float
    observedAt: str
    ageDays: int = None  # 信号 Bar 距 observedAt 的自然日数；过期与否由 L3 按参数判


# ---------------------------------------------------------------------------
# 时间
# ---------------------------------------------------------------------------

def level_coverage():
    """每个周期**实际**有多少只标的有 K 线。

    配置只回答"允许哪些周期"，**不回答"有没有数据"**。
    这两件事混在一起，前端就会渲染五个按钮、点进去四个是空的——
    等于向 L1 要一个它没给的东西。有就是有，没有就是 0，别拿配置当成事实。

    数据来自 L1 的探测（`l2_in.kline_levels()`），不读配置、不看常量。
    """
    probe = l2_in.kline_levels()
    return {level: (probe.get(level) or {}).get("symbols", 0) for level in LEVELS}


def _parse_ts(text):
    """ISO8601 → 带时区 datetime。解析不了返回 None，不猜。

    为什么必须有它（2026-12-05）：
    L1 的 `fetched_at` 是 `2026-12-04T06:41:18.383Z`（UTC），
    `bar_as_of` 产出的是 `2026-12-04T16:00:00-05:00`（美东）。
    **两种偏移的字符串直接比大小是错的**——"T16" > "T06" 只是碰巧
    这次结论对，换个时区/换个小时就反了。时间比较必须比时间。
    """
    import datetime
    if not text:
        return None
    try:
        dt = datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if dt.tzinfo is None:
        return None
    return dt


def bar_as_of(bar, level):
    """把 Futu 的 time_key（UTC 毫秒）转成"美东 ISO8601 带偏移"。

    ⚠️ 实测：日线的 time_key 是**当天 00:00 ET 的日期标记**，不是收盘时刻
    （12-03 那根的 time_key 落在 2026-12-03T00:00-05:00，不是 12-04）。
    所以日线要按收盘时刻修正为 16:00。
    分钟级的 time_key 语义待阶段 6 验证，暂直接使用。
    """
    ms = bar.get("time_key")
    if not ms:
        return None
    import datetime
    utc = datetime.datetime.fromtimestamp(ms / 1000.0, datetime.timezone.utc)
    offset = timeutil.et_offset_hours(utc.month)
    et = utc.astimezone(datetime.timezone(datetime.timedelta(hours=offset)))

    # 收盘时刻的规整：日线/周线的 time_key 是"日期标记"，不是收盘时刻。
    # 这是**抓数时的元数据口径**（L1 的事），不是可配置的策略，
    # 所以按周期名的语义判断，不读配置文件、也不做成可选项。
    if level in ("daily", "weekly"):
        et = et.replace(hour=16, minute=0, second=0, microsecond=0)

    return et.isoformat()





# ---------------------------------------------------------------------------
# 读取
# ---------------------------------------------------------------------------

def _disk_symbols(level):
    """磁盘上有 K 线文件的标的。由 L1 的探测回答（`l2_in.kline_symbols`）。"""
    return l2_in.kline_symbols(level)


def scope_info(level, codes):
    """对账：**L3 给的清单** vs 磁盘上实际有的文件。

    为什么清单必须由调用方传（2026-12-05 改）：
    这个函数以前自己读 `symbols.json`——那是 L3 的意图。L2 一旦读它，
    就拥有了"该算谁"的判断权：清单里加一只票，L2 的扫描范围就变了。
    而 L2 只该回答"给我这根 Bar，我算出多少"。

    所以这里不读任何配置，只做两件事：磁盘上有什么（事实）、清单要什么（入参），
    然后报差异。要扫谁由 L3 决定，L2 只负责"你点的这些，我这边有没有"。

    返回 (在范围内的标的, 清单外文件, 清单内缺文件)。

    **可派生周期不算缺文件**（2026-12-05 修）：
    `weekly/` 目录是空的，但 `_aggregate_weekly()` 能从日线算出来。
    只看磁盘会报"weekly 缺 81 只"，而真相是"weekly 能算，只是不在磁盘上"。
    这两件事混为一谈，`build_levels()` 就会把 weekly 的扫描范围算成 0 只——
    对账说"可用"，执行却扫 0 只，自相矛盾。

    判据：这个周期的 Bar 能不能从**日线**推出来。目前只有 weekly 是这种。
    """
    disk = _disk_symbols(level)
    disk_set = set(disk)

    # 可派生：磁盘没有，但 L2 能从日线算出来
    if level == "weekly":
        daily_set = set(_disk_symbols("daily"))
        derivable = [c for c in codes if c in daily_set]
        in_scope = derivable
        missing_file = [c for c in codes if c not in daily_set]
    else:
        in_scope = [c for c in codes if c in disk_set]
        missing_file = [c for c in codes if c not in disk_set]

    code_set = set(codes)
    out_of_scope = [s for s in disk if s not in code_set]
    return in_scope, out_of_scope, missing_file


def _aggregate_weekly(symbol, drop_unclosed=True):
    """从日线聚合周线（L2 的加工，不是 L1 的元数据）。

    按自然周（ISO week）分组：O=周一那根的开，H/L=周内极值，C=周五那根的收。
    `asOf` 取该周最后一根日线的收盘时刻——**不是日历周末**，
    否则周五收盘会被标成周日的时刻，那是在编时间。

    两条都断（日线也没有）→ 返回 ( [], "aggregate_failed" )，
    异常清单里能看见，共振级显示"算不出"，不许假装 1 级。
    """
    import datetime

    daily, gap = load_bars(symbol, "daily", drop_unclosed)
    if gap or not daily:
        return [], "aggregate_failed"

    groups = {}
    for b in daily:
        ts = b.get("ts") or ""
        try:
            d = datetime.date.fromisoformat(ts[:10])
            iso = d.isocalendar()
            key = "%04d-W%02d" % (iso[0], iso[1])
        except (ValueError, TypeError):
            # 时间戳坏了就如实报，不把坏行悄悄丢掉
            return [], "aggregate_failed"
        groups.setdefault(key, []).append(b)

    out = []
    for key in sorted(groups):
        rows = groups[key]
        out.append({
            "ts": rows[-1]["ts"],          # 该周最后一根日线的收盘时刻
            "open": rows[0]["open"],
            "high": max(x["high"] for x in rows if x.get("high") is not None),
            "low": min(x["low"] for x in rows if x.get("low") is not None),
            "close": rows[-1]["close"],
        })
    if not out:
        return [], "aggregate_failed"
    return out, None


def load_bars(symbol, level, drop_unclosed=True):
    """读该标的该周期的 bars。

    drop_unclosed: 丢掉最后一根未收盘的（PRD 6.3.1 盘中插针不算）。
    返回 (bars, gap_reason)：bars 为空时 gap_reason 说明原因，不许静默返回空。
    """
    # 一律经 l2_in 读 L1。L2 不拼 L1 的路径——那是 L1 自己的事（l1_out）。
    raw = l2_in.kline_doc(symbol, level)

    # 周线：L1 没给时的兜底——**L2 从日线聚合**（Plan7 E6）。
    # "L1 没有"不是终点，L1 只有元数据；元数据不够时 L2 要用它算出来。
    # 只有日线也没有时才报 aggregate_failed，不许用 weekly_not_aggregated
    # 那种"没实现"的说法糊弄过去。
    if level == "weekly" and raw is None:
        return _aggregate_weekly(symbol, drop_unclosed)

    if raw is None:
        return [], "no_file"

    bars = raw.get("bars") or []
    if not bars:
        return [], "empty"

    # 统一成只有我们需要的小字段，避免把 pe_ratio 之类的噪音带进 L2
    now = timeutil.now_iso()
    # 抓取时刻。判断"这根 Bar 抓的时候收没收盘"必须用它，不能用当前时刻——
    # 见下面 drop_unclosed 的注释。
    fetched_at = _parse_ts(raw.get("fetched_at"))
    now_dt = _parse_ts(now)
    out = []
    for b in bars:
        ts = bar_as_of(b, level)
        if ts is None:
            continue
        ts_dt = _parse_ts(ts)
        # 丢掉未收盘的最后一根（PRD 6.3.1）。ISO8601 同偏移下字符串序=时间序。
        #
        # 为什么用 fetched_at 而不是 now（2026-12-05 修，真实事故）：
        # 铜/铂/银三只期货 12-04 凌晨 01:41 ET 抓过一次，当时 12-04 这个交易日
        # 才刚开始，抓到的是残缺 Bar。晚上 20:24 再跑，`ts > now` 早就不成立了
        # （16:00 < 20:24），那根残缺 Bar 被当成已收盘收下，asOf 顶到 12-04。
        # 于是全市场最新时刻被三只期货抬到 12-04，78 只美股全被判"落后"，
        # 9 条穿出信号全判过期——**整个交易系统当天一笔不开**。
        #
        # 正确的问法不是"现在收盘了吗"，而是"抓它的时候收盘了吗"：
        # 数据是那个时刻的快照，之后没重抓，它就永远是那个时刻的样子。
        if drop_unclosed and fetched_at and ts_dt and ts_dt > fetched_at:
            continue
        if drop_unclosed and ts_dt and now_dt and ts_dt > now_dt:
            continue
        out.append({
            "ts": ts,
            "open": b.get("open"),
            "high": b.get("high"),
            "low": b.get("low"),
            "close": b.get("close"),
        })

    if not out:
        return [], "no_closed_bar"

    return out, None


# ---------------------------------------------------------------------------
# 计算（纯函数）
# ---------------------------------------------------------------------------

def symbol_name(symbol, level):
    """标的名称（K 线文件里的元数据）。读不到返回空串——页面显示空白，不编。"""
    doc = l2_in.kline_doc(symbol, level)
    return (doc or {}).get("name") or ""


def compute_fact(symbol, level, bars, observed_at=None, lad=None):
    """Bar 序列 → Fact。只算数。

    lad: 已经算好的梯子。scan_one 会传进来，避免同一只票的 746 根被算两遍。
         传 None 时自己算。
    """
    if observed_at is None:
        observed_at = timeutil.now_iso()
    closes = [b["close"] for b in bars]
    last = bars[-1]

    if lad is None:
        lad = indicators.ladder([b["high"] for b in bars],
                                [b["low"] for b in bars])
    blue_upper = lad["blue_upper"][-1]
    blue_lower = lad["blue_lower"][-1]
    yellow_upper = lad["yellow_upper"][-1]
    yellow_lower = lad["yellow_lower"][-1]
    # 中心线：上下沿的中值（与"蜡烛和两梯 6 种排列"的判定口径一致）
    # 中值由 indicators.ladder 一并给出，这里不再自己算（唯一 owner）
    blue_mid = lad["blue_mid"][-1]
    yellow_mid = lad["yellow_mid"][-1]

    close = last["close"]
    if close > blue_upper:
        position = 2
    elif close < blue_lower:
        position = 0
    else:
        position = 1

    return Fact(
        symbol=symbol,
        level=level,
        asOf=last["ts"],
        close=close,
        open=last["open"],
        high=last["high"],
        low=last["low"],
        blueUpper=round(blue_upper, 4),
        blueLower=round(blue_lower, 4),
        blueMid=round(blue_mid, 4),
        yellowUpper=round(yellow_upper, 4),
        yellowLower=round(yellow_lower, 4),
        yellowMid=round(yellow_mid, 4),
        position=position,
        blueOverYellow=blue_mid > yellow_mid,
        bars=len(bars),
        rev=1,
        ageDays=timeutil.age_days(last["ts"], observed_at),
        chg20=_round(indicators.return_over_n(closes, 20)),
        chg60=_round(indicators.return_over_n(closes, 60)),
        distHigh=_round(indicators.distance_from_high(closes, 250)),
        pct250=_round(indicators.price_percentile(closes, 250), 1),
        distBlueUpper=_round((close - blue_upper) / blue_upper * 100) if blue_upper else None,
    )


def _round(v, n=2):
    """None 原样返回，不把"算不出来"变成 0。"""
    return None if v is None else round(v, n)


def detect_signals(symbol, level, bars, observed_at=None, lad=None):
    """只看最后一根 Bar 上发生了什么。历史信号不在这里补。

    穿出：昨收 <= 昨上沿 且 今收 > 今上沿（必须"从下方来"）
    跌破：昨收 >= 昨下沿 且 今收 < 今下沿

    lad: 同 compute_fact，由 scan_one 算一次传进来，不重复算。
    """
    if len(bars) < 2:
        return []

    closes = [b["close"] for b in bars]
    highs = [b["high"] for b in bars]
    lows = [b["low"] for b in bars]
    last = bars[-1]
    prev = bars[-2]

    if lad is None:
        lad = indicators.ladder(highs, lows)
    bu, bu_prev = lad["blue_upper"][-1], lad["blue_upper"][-2]
    bl, bl_prev = lad["blue_lower"][-1], lad["blue_lower"][-2]

    if observed_at is None:
        observed_at = timeutil.now_iso()

    age = timeutil.age_days(last["ts"], observed_at)
    out = []
    cur_close, prev_close = last["close"], prev["close"]

    if prev_close <= bu_prev and cur_close > bu:
        out.append(Signal(symbol, level, last["ts"], "cross_up",
                          round(prev_close, 4), round(cur_close, 4),
                          round(bu_prev, 4), round(bu, 4), observed_at, age))
    if prev_close >= bl_prev and cur_close < bl:
        out.append(Signal(symbol, level, last["ts"], "break_down",
                          round(prev_close, 4), round(cur_close, 4),
                          round(bl_prev, 4), round(bl, 4), observed_at, age))

    cd = indicators.cd_signals(closes, highs, lows)
    if cd["buy"][-1]:
        out.append(Signal(symbol, level, last["ts"], "cd_buy",
                          round(prev_close, 4), round(cur_close, 4),
                          round(bu_prev, 4), round(bu, 4), observed_at, age))
    if cd["sell"][-1]:
        out.append(Signal(symbol, level, last["ts"], "cd_sell",
                          round(prev_close, 4), round(cur_close, 4),
                          round(bl_prev, 4), round(bl, 4), observed_at, age))

    return out


def cd_in_window(symbol, level, direction="buy", bars=None):
    """该标的该周期，**最近 bars_per_5_days(level) 根**里出过同方向 CD 吗。

    为什么需要"窗口"而不是"最后一根"（2026-12-05）：
    多周期共振要问"这个周期最近有没有在抄底"。只看最后一根太苛刻——
    30m 一天 13 根，日线一天 1 根，要求它们在同一时刻同时出 CD 几乎不可能。
    PRD 5.6 定死了窗口口径：该级别"5 个交易日"的根数（周1/日5/4h10/2h20/30m65）。

    返回 (hit, detail)
      hit     bool
      detail  {"window": N, "hits": 最近 N 根里 CD 出现的根数, "lastAt": 最近一次 CD 的 ts}
    """
    if bars is None:
        bars, gap = load_bars(symbol, level)
        if gap:
            return False, {"window": 0, "hits": 0, "lastAt": None, "gap": gap}

    n = periods.bars_per_5_days(level)
    if len(bars) < 2:
        return False, {"window": 0, "hits": 0, "lastAt": None, "gap": "low_bars"}

    # CD 是 MACD 背离类公式，**必须带预热**（2026-12-05 定）：
    #   只喂窗口 N 根 → 算出来的信号和全历史完全不同
    #     （实测 PLmain 全历史 19 次 CD，只喂最后 5 根算出 0 次）
    #   喂全历史 → 对，但浪费（日线 747 根，其中 500+ 根对结果没影响）
    #
    # 所以喂 `periods.cd_bars_needed(level)` 根 = 预热 150 + 窗口，再乘 1.5 预留。
    # 实测 123 只日线标的：喂 150 根与全历史完全一致。
    need = periods.cd_bars_needed(level)
    feed = bars[-need:] if len(bars) > need else bars

    closes = [b["close"] for b in feed]
    highs = [b["high"] for b in feed]
    lows = [b["low"] for b in feed]
    r = indicators.cd_signals(closes, highs, lows)
    flags = r["buy"] if direction == "buy" else r["sell"]

    # 从结果里取最近 n 根（窗口）
    take = max(1, n)
    recent = flags[-take:]
    base = len(flags) - take
    idx = [base + i for i, v in enumerate(recent) if v]
    return bool(idx), {
        "window": min(take, len(feed)),
        "fed": len(feed),          # 实际喂了多少根（调试用）
        "hits": len(idx),
        "lastAt": feed[idx[-1]]["ts"] if idx else None,
    }


def scan_one(symbol, level, observed_at=None):
    """单标的扫描。返回 (fact, signals, gap)。

    gap 不为空表示这只票没算出来，必须如实上报，不许静默跳过。
    """
    bars, gap = load_bars(symbol, level)
    if gap:
        return None, [], gap
    if len(bars) < MIN_BARS:
        return None, [], "low_bars:%d" % len(bars)

    # 梯子只算一次，Fact 和 Signal 共用（原来各算一遍，等于给"只改一处"留了口子）
    lad = indicators.ladder([b["high"] for b in bars], [b["low"] for b in bars])
    fact = compute_fact(symbol, level, bars, observed_at, lad=lad)
    signals = detect_signals(symbol, level, bars, observed_at, lad=lad)
    return fact, signals, None


def scan_all(level, symbols, observed_at=None):
    """全量扫描。返回 (facts, signals, gaps)。

    `symbols` 必须显式给：扫谁是 L3 的决定，L2 不猜、不兜底。
    """
    facts, signals, gaps = [], [], {}
    for sym in symbols:
        fact, sigs, gap = scan_one(sym, level, observed_at)
        if gap:
            gaps[sym] = gap
            continue
        facts.append(fact)
        signals.extend(sigs)
    return facts, signals, gaps


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

KIND_LABEL = {
    "cross_up": "穿出上沿",
    "break_down": "跌破下沿",
    "cd_buy": "CD 抄底",
    "cd_sell": "CD 卖出",
}


def main():
    ap = argparse.ArgumentParser(description="L2 扫描：Bar → Fact/Signal（只算数，不写盘）")
    ap.add_argument("--level", default="daily", choices=LEVELS)
    ap.add_argument("--symbols", default=None, help="逗号分隔；不给则扫该周期全部")
    ap.add_argument("--json", action="store_true", help="输出 JSON 而不是统计")
    ap.add_argument("--limit", type=int, default=5, help="每个信号最多列几个例子")
    args = ap.parse_args()

    symbols = None
    if args.symbols:
        symbols = [s.strip() for s in args.symbols.split(",") if s.strip()]

    facts, signals, gaps = scan_all(args.level, symbols)

    if args.json:
        print(json.dumps({
            "level": args.level,
            "facts": [asdict(f) for f in facts],
            "signals": [asdict(s) for s in signals],
            "gaps": gaps,
        }, ensure_ascii=False, indent=2))
        return

    if not facts:
        if args.level == "weekly":
            print("周线未实现：PRD 要求由日线聚合，本阶段只跑日线。")
            print("这不是数据缺口，是功能还没做。")
        else:
            print("没有算出任何标的。缺口：%s" % (gaps or "该周期目录为空"))
        return

    as_of = max(f.asOf for f in facts)
    print("级别 %s · 数据截止 %s" % (args.level, as_of))
    print("扫描 %d 只（有数据 %d，缺口 %d）" % (len(facts) + len(gaps), len(facts), len(gaps)))
    print()

    for kind in ("cross_up", "break_down", "cd_buy", "cd_sell"):
        hit = [s for s in signals if s.kind == kind]
        head = "%-10s: %d 只" % (KIND_LABEL[kind], len(hit))
        if hit:
            sample = "  ".join("%s(%s)" % (s.symbol, s.asOf[:10]) for s in hit[:args.limit])
            head += "   " + sample
        print(head)

    print()
    if gaps:
        print("缺口（如实上报，未参与统计）：")
        buckets = {}
        for sym, why in gaps.items():
            buckets.setdefault(why, []).append(sym)
        for why, syms in sorted(buckets.items()):
            show = "、".join(syms[:5]) + (" 等" if len(syms) > 5 else "")
            print("  %-16s %d 只  %s" % (why, len(syms), show))
    else:
        print("缺口：无")


if __name__ == "__main__":
    main()
