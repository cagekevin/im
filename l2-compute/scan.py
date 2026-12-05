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

import bars as bar_io
import indicators
import l2_in
import l2_out
import metrics
import paths
import periods
import timeutil

# 合法周期名（名字层，不等于"有数据"）。有数据用 l2_in.kline_levels() 探测。
LEVELS = periods.order(periods.KNOWN)

# 计算黄梯需要 89/90 根，少于这个数结果不可信
MIN_BARS = bar_io.MIN_BARS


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
    # CD：**这根 Bar 上**有没有。它是这根 Bar 的事实，不是"最近几天"的查询结果。
    # 要问"5 日内有没有"，数最后 N 行的这个字段，不要另存一份。
    cdBuy: bool = False
    cdSell: bool = False
    # 距离类（同一根 Bar 算出来的，也是事实）
    chg20: float = None       # 20 日涨跌 %
    chg60: float = None       # 60 日涨跌 %
    distHigh: float = None    # 距 250 日高点 %
    pct250: float = None      # 自身 250 日价格分位 0-100
    distBlueUpper: float = None  # 收盘距蓝梯上沿 %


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


# ---------------------------------------------------------------------------
# 时间
# ---------------------------------------------------------------------------

def compute_fact(symbol, level, bars, observed_at=None, lad=None, cd=None):
    """Bar 序列 → Fact。只算数。

    lad / cd: 已经算好的梯子和 CD。scan_one 传进来，避免同一只票的 746 根被算两遍。
              传 None 时自己算（只有单测会这样）。
    """
    if observed_at is None:
        observed_at = timeutil.now_iso()
    closes = [b["close"] for b in bars]
    last = bars[-1]

    if lad is None:
        lad = indicators.ladder([b["high"] for b in bars],
                                [b["low"] for b in bars])
    if cd is None:
        cd = indicators.cd_signals(closes,
                                   [b["high"] for b in bars],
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
        # CD 是这根 Bar 的事实，和梯子一起算出来、一起存下来
        cdBuy=bool(cd["buy"][-1]),
        cdSell=bool(cd["sell"][-1]),
        **optional_metrics(closes, close, blue_upper),
    )


def optional_metrics(closes, close, blue_upper):
    """按 `metrics.enabled()` 算可选指标。

    **关掉的指标不写进 Fact 的字段里**——不是写 None。
    区别：
      字段不存在 = 本来就没算（指标关着）
      字段是 None = 算了但算不出（数据不够）
    两者语义不同，不能混。

    所以这里用 **kwargs 的方式只传开启的字段。
    """
    on = metrics.enabled()
    out = {}
    if "chg20" in on:
        out["chg20"] = _round(indicators.return_over_n(closes, 20))
    if "chg60" in on:
        out["chg60"] = _round(indicators.return_over_n(closes, 60))
    if "distHigh" in on:
        out["distHigh"] = _round(indicators.distance_from_high(closes, 250))
    if "pct250" in on:
        out["pct250"] = _round(indicators.price_percentile(closes, 250), 1)
    if "distBlueUpper" in on:
        out["distBlueUpper"] = (_round((close - blue_upper) / blue_upper * 100)
                                if blue_upper else None)
    return out


def _round(v, n=2):
    """None 原样返回，不把"算不出来"变成 0。"""
    return None if v is None else round(v, n)


def detect_signals(symbol, level, bars, observed_at=None, lad=None, cd=None):
    """只看最后一根 Bar 上发生了什么。历史信号不在这里补。

    穿出：昨收 <= 昨上沿 且 今收 > 今上沿（必须"从下方来"）
    跌破：昨收 >= 昨下沿 且 今收 < 今下沿

    lad / cd: 由 scan_one 算一次传进来，这里不重复算。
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

    out = []
    cur_close, prev_close = last["close"], prev["close"]

    if prev_close <= bu_prev and cur_close > bu:
        out.append(Signal(symbol, level, last["ts"], "cross_up",
                          round(prev_close, 4), round(cur_close, 4),
                          round(bu_prev, 4), round(bu, 4), observed_at))
    if prev_close >= bl_prev and cur_close < bl:
        out.append(Signal(symbol, level, last["ts"], "break_down",
                          round(prev_close, 4), round(cur_close, 4),
                          round(bl_prev, 4), round(bl, 4), observed_at))

    # CD 由 scan_one 传进来，这里只读结果，不再算
    if cd["buy"][-1]:
        out.append(Signal(symbol, level, last["ts"], "cd_buy",
                          round(prev_close, 4), round(cur_close, 4),
                          round(bu_prev, 4), round(bu, 4), observed_at))
    if cd["sell"][-1]:
        out.append(Signal(symbol, level, last["ts"], "cd_sell",
                          round(prev_close, 4), round(cur_close, 4),
                          round(bl_prev, 4), round(bl, 4), observed_at))

    return out


def scan_one(symbol, level, observed_at=None):
    """单标的扫描。返回 (fact, signals, gap)。

    gap 不为空表示这只票没算出来，必须如实上报，不许静默跳过。
    """
    bars, gap = bar_io.load_bars(symbol, level)
    if gap:
        return None, [], gap
    if len(bars) < MIN_BARS:
        return None, [], "low_bars:%d" % len(bars)

    # **梯子和 CD 各算一次，都进 Fact。之后谁都不许再算。**
    # 这是整个系统的唯一计算点：
    #   grep "indicators.ladder\|indicators.cd_signals" 只应命中 scan.py
    highs = [b["high"] for b in bars]
    lows = [b["low"] for b in bars]
    closes = [b["close"] for b in bars]
    lad = indicators.ladder(highs, lows)
    cd = indicators.cd_signals(closes, highs, lows)

    fact = compute_fact(symbol, level, bars, observed_at, lad=lad, cd=cd)
    signals = detect_signals(symbol, level, bars, observed_at, lad=lad, cd=cd)
    return fact, signals, None


def scan_history(symbol, level):
    """把这只票**全部历史 Bar** 算成 Fact 列表。

    为什么需要它（2026-12-05）：
    事实表是"一根 Bar 一行"，要问"5 日内有没有 CD"得往前读几行。
    但 `scan_one` 只算最后一根——历史从哪来？

    **不是逐根重算**：`ladder()` 和 `cd_signals()` 本来就返回与 bars 等长的序列。
    算一次整段，取每一根即可。这就是"公式算一次"。

    返回 (facts, gap)。gap 非空表示这只票算不了。
    """
    bars, gap = bar_io.load_bars(symbol, level)
    if gap:
        return [], gap
    if len(bars) < MIN_BARS:
        return [], "low_bars:%d" % len(bars)

    highs = [b["high"] for b in bars]
    lows = [b["low"] for b in bars]
    closes = [b["close"] for b in bars]
    lad = indicators.ladder(highs, lows)
    cd = indicators.cd_signals(closes, highs, lows)

    out = []
    # 前 MIN_BARS-1 根不产 Fact：梯子和 CD 都还没稳定。
    # 从 MIN_BARS 开始，每一根都是一个完整的事实。
    for i in range(MIN_BARS - 1, len(bars)):
        # 每根只用"截至这根"的序列切片，保证第 i 根的值就是当天算出来的值
        seg = bars[:i + 1]
        seg_lad = {k: v[:i + 1] for k, v in lad.items()}
        seg_cd = {k: v[:i + 1] for k, v in cd.items()}
        out.append(compute_fact(symbol, level, seg, None,
                                lad=seg_lad, cd=seg_cd))
    return out, None


def scan_fill(symbol, level):
    """**回填/增量二选一，自己判断。** 返回 (facts, mode, gap)。

    为什么需要它（2026-12-05 用户定）：
    没数据时要全量回填，日常只补新增的那几根。这个判断不能靠人记、
    也不能靠临时脚本——否则第一次部署忘了回填，系统就永远是空的；
    或者每天全量重算，白烧 CPU。

    判据只有一条：**这只票在这个周期的事实表有没有历史**。

    | 事实表状态 | 走哪条 | 为什么 |
    |---|---|---|
    | 不存在 / 空 | 全量 `scan_history` | 没历史就只能整段算 |
    | 有历史，最后一根 < 最新 Bar | 增量 `scan_one` | 只算最新那根 |
    | 有历史，最后一根 == 最新 Bar | 什么都不做 | 已经算过，重算是浪费 |

    **不按日期猜**（"文件是今天建的就当新"）：文件被 touch 过就判断错。
    看事实表里真实存在的最后一根 Bar，这是唯一可靠的信号。

    为什么增量只算最后一根就够：
    `scan_history` 是按"截至第 i 根"切片算的，所以第 i 根的 CD 只依赖
    它自己及之前的数据。新增一根 Bar 时，之前那些根的结果不会变——
    这就是"已经发生过的事情怎么算都不会改变"。
    """
    bars, gap = bar_io.load_bars(symbol, level)
    if gap:
        return [], "none", gap
    if not bars:
        return [], "none", "no_bars"
    if len(bars) < MIN_BARS:
        return [], "none", "low_bars:%d" % len(bars)

    newest = bars[-1]["ts"]
    have = l2_out.last_asof(level, symbol)
    if have is None:
        facts, gap = scan_history(symbol, level)
        return (facts or []), "full", gap
    if have >= newest:
        return [], "skip", None
    fact, _sigs, gap = scan_one(symbol, level)
    if gap:
        return [], "incr", gap
    return [fact], "incr", None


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


def fill(level, symbols):
    """把一批标的补进事实表。**自己判断全量还是增量。**

    这是**唯一**该被日常调用的入口。`scan_all` 只算最新一根，
    `scan_history` 只算全历史——两个都是原语，选哪个是这里的事。

    返回 {"full": [...], "incr": [...], "skip": [...], "gap": {...}, "written": n}
    """
    out = {"full": [], "incr": [], "skip": [], "gap": {}, "written": 0}
    for sym in symbols:
        facts, mode, gap = scan_fill(sym, level)
        if gap:
            out["gap"][sym] = gap
            continue
        if mode == "skip":
            out["skip"].append(sym)
            continue
        out[mode].append(sym)
        if facts:
            out["written"] += l2_out.append_facts(facts)
    return out


def main():
    ap = argparse.ArgumentParser(description="L2 扫描：Bar → Fact/Signal（只算数，不写盘）")
    ap.add_argument("--level", default="daily", choices=LEVELS)
    ap.add_argument("--symbols", default=None, help="逗号分隔；不给则扫该周期全部")
    ap.add_argument("--json", action="store_true", help="输出 JSON 而不是统计")
    ap.add_argument("--limit", type=int, default=5, help="每个信号最多列几个例子")
    ap.add_argument("--fill", action="store_true",
                    help="回填事实表（自动判断全量/增量）。不给则只算不写。")
    args = ap.parse_args()

    symbols = None
    if args.symbols:
        symbols = [s.strip() for s in args.symbols.split(",") if s.strip()]

    if args.fill:
        syms = symbols or l2_in.kline_symbols(args.level)
        if not syms:
            print("%s 磁盘上没有 K 线。先跑 kline.mjs --list <清单> --period %s"
                  % (args.level, args.level))
            return 2
        r = fill(args.level, syms)
        print("=== %s 回填 ===" % args.level)
        print("全量 %d 只 · 增量 %d 只 · 已最新 %d 只 · 缺口 %d 只 · 写入 %d 行"
              % (len(r["full"]), len(r["incr"]), len(r["skip"]),
                 len(r["gap"]), r["written"]))
        if r["gap"]:
            for sym, why in list(r["gap"].items())[:10]:
                print("  缺口 %-12s %s" % (sym, why))
        return 0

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
