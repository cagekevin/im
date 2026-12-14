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

# 预热长度：黄梯要 89/90 根才收敛。**不是准入门槛**——
# 历史不足这么多根时，用现有全部根预热、有多少算多少，不许整只票不出数。
MIN_BARS = bar_io.MIN_BARS


# Fact 定义在 l2_out——它是事实表 schema 的唯一来源（CORE_FIELDS 从它派生）。
# 这里只做 re-export：scan.Fact 和 l2_out.Fact 是同一个类，不维护第二份字段清单。
Fact = l2_out.Fact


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

def compute_fact(symbol, level, bars, observed_at=None, lad=None, cd=None,
                 i=None, closes=None):
    """Bar 序列 → Fact。只算数。

    lad / cd: 已经算好的梯子和 CD。scan_one 传进来，避免同一只票的 746 根被算两遍。
              传 None 时自己算（只有单测会这样）。
    i / closes: **只算第 i 根**（默认最后一根），closes 是预先取好的收盘序列。
              历史回填用这两个参数：梯子和 CD 是**因果序列**（第 i 项只依赖
              第 i 根及之前），所以 `lad[k][i]` 就是"截至第 i 根算出来的值"，
              不需要为每一根重新切片——那是 O(n²)（2026-12-05 修）。
    """
    if observed_at is None:
        observed_at = timeutil.now_iso()
    if closes is None:
        closes = [b["close"] for b in bars]
    if i is None:
        i = len(bars) - 1
    last = bars[i]

    if lad is None:
        lad = indicators.ladder([b["high"] for b in bars],
                                [b["low"] for b in bars])
    if cd is None:
        cd = indicators.cd_signals(closes,
                                   [b["high"] for b in bars],
                                   [b["low"] for b in bars])
    blue_upper = lad["blue_upper"][i]
    blue_lower = lad["blue_lower"][i]
    yellow_upper = lad["yellow_upper"][i]
    yellow_lower = lad["yellow_lower"][i]
    # 中心线：上下沿的中值（与"蜡烛和两梯 6 种排列"的判定口径一致）
    # 中值由 indicators.ladder 一并给出，这里不再自己算（唯一 owner）
    blue_mid = lad["blue_mid"][i]
    yellow_mid = lad["yellow_mid"][i]

    # 可选指标只看尾部窗口（N ≤ 250），所以只喂最后 250 根，
    # 不把整段前缀复制一遍——那正是历史回填 O(n²) 的来源。
    tail = closes[max(0, i + 1 - 250):i + 1]

    close = last["close"]
    position = ladder_position(close, blue_upper, blue_lower)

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
        # 参与计算的根数 = 截至这一根有多少根（不是整段长度）
        bars=i + 1,
        # CD 是这根 Bar 的事实，和梯子一起算出来、一起存下来
        cdBuy=bool(cd["buy"][i]),
        cdSell=bool(cd["sell"][i]),
        chg=_round(indicators.return_over_n(tail, 1)),
        **optional_metrics(tail, close, blue_upper, blue_lower, position),
    )


def ladder_position(close, blue_upper, blue_lower):
    """价格在蓝梯的哪一段：2 站上 / 1 带内 / 0 跌破。

    公式只此一份：`build_fact` 用收盘价算 Fact 调它，L3 的 `quote()` 用盘中价
    重算位置也调它——同一个判据，不另写一套。梯沿缺一个就答不出（None），
    调用方自己决定退回原值还是报缺，这里不猜。
    """
    if close is None or blue_upper is None or blue_lower is None:
        return None
    if close > blue_upper:
        return 2
    if close < blue_lower:
        return 0
    return 1


def distance_pct(close, base):
    """距某条梯沿 %：正=在沿上方，负=破沿。距离公式只此一份。"""
    return _round((close - base) / base * 100) if base else None


def project(fact, price):
    """一根已算好的 `Fact` + 一个价格 → (position, distBlueUpper)。

    **"价落在蓝梯哪一段"是 L2 的知识，L3 只调用、不自己拼。**
    盘中要显示实时位置时，L3 拿快照价调这个函数：公式和 `build_fact`
    用的是同一对 `ladder_position` / `distance_pct`，不存在第二套判据。

    梯沿缺失（None）就原样返回 `Fact` 里的值——算不出不编。
    价格传 None 同理（调用方本该在没快照时直接用 Fact 值，这里兜一层）。
    """
    pos = ladder_position(price, fact.blueUpper, fact.blueLower)
    if pos is None:
        return fact.position, fact.distBlueUpper
    base = fact.blueUpper if pos == 2 else fact.blueLower
    return pos, distance_pct(price, base)


def optional_metrics(closes, close, blue_upper, blue_lower=None, position=2):
    """按 `metrics.enabled()` 算可选指标。

    `closes` 只需要**末尾最多 250 根**：这些指标都只读尾部窗口，
    所以历史回填可以只传尾部，不必复制整段前缀。

    三态（2026-12-12，PLAN-25）：
      字段有值   = 算得出
      字段不存在 = 不该算：指标关着，或 len(closes) < min_bars（前提不足）
      null       = 算错了：前提够却算出 None——抛异常，不许静默落盘

    用户原则：要么算对、要么算错，不许拿"算不出"当偷懒的筐。
    所以这里用 **kwargs 只传"开了且前提够"的字段。
    """
    on = metrics.enabled()
    out = {}
    def ready(name):
        """开了，且根数够公式的最低前提——不够就不写字段（不是写 null）。"""
        return name in on and len(closes) >= metrics.min_bars(name)

    def value(name, v, digits=2):
        """前提够却返回 None = 算错，抛异常让上层知道；不许静默。"""
        if v is None:
            raise ValueError("指标 %s 前提已满足（%d 根 >= %d）却算不出"
                             % (name, len(closes), metrics.min_bars(name)))
        return _round(v, digits)

    if ready("chg20"):
        out["chg20"] = value("chg20", indicators.return_over_n(closes, 20))
    if ready("chg60"):
        out["chg60"] = value("chg60", indicators.return_over_n(closes, 60))
    if ready("distHigh"):
        out["distHigh"] = value("distHigh", indicators.distance_from_high(closes, 250))
    if ready("pct250"):
        out["pct250"] = value("pct250", indicators.price_percentile(closes, 250), 1)
    if ready("distBlueUpper"):
        # 站上（position=2）看上沿；带内/跌破都看下沿——数字正负也跟着变含义：
        # 正=在参考沿上方，负=破参考沿。字段名沿用，只是口径按位置选基准。
        base = blue_upper if position == 2 else blue_lower
        out["distBlueUpper"] = value("distBlueUpper", distance_pct(close, base))
    return out


def _round(v, n=2):
    """None 原样返回，不把"算不出来"变成 0。"""
    return None if v is None else round(v, n)


def signal_rules(prev, cur):
    """两根 Bar 的事实 → [(kind, 前一根的边, 这一根的边)]。**唯一的信号规则。**

    穿出：昨收 <= 昨上沿 且 今收 > 今上沿（必须"从下方来"）
    跌破：昨收 >= 昨下沿 且 今收 < 今下沿

    prev / cur 只要有 close / blueUpper / blueLower / cdBuy / cdSell 就行——
    可以是 `Fact`（读事实表），也可以是刚算出来的两根（scan_one）。
    规则只写这一处：改口径不会出现"K 线路径改了、表路径没改"。
    """
    out = []
    if prev.close <= prev.blueUpper and cur.close > cur.blueUpper:
        out.append(("cross_up", prev.blueUpper, cur.blueUpper))
    if prev.close >= prev.blueLower and cur.close < cur.blueLower:
        out.append(("break_down", prev.blueLower, cur.blueLower))
    if cur.cdBuy:
        out.append(("cd_buy", prev.blueUpper, cur.blueUpper))
    if cur.cdSell:
        out.append(("cd_sell", prev.blueLower, cur.blueLower))
    return out


def _signal(symbol, level, as_of, kind, prev, cur, prev_lv, cur_lv):
    return Signal(symbol, level, as_of, kind,
                  round(prev, 4), round(cur, 4),
                  round(prev_lv, 4), round(cur_lv, 4),
                  timeutil.now_iso())


def signals_between(symbol, level, prev, cur, observed_at=None):
    """两根 `Fact`（或任何带这几个字段的对象）→ 信号。**不读盘、不算公式。**"""
    out = []
    for kind, prev_lv, cur_lv in signal_rules(prev, cur):
        s = _signal(symbol, level, cur.asOf, kind, prev.close, cur.close,
                    prev_lv, cur_lv)
        s.observedAt = observed_at or s.observedAt
        out.append(s)
    return out


class _BarFace(object):
    """把 bars + 梯子 + CD 的第 i 项拼成"这根 Bar 的事实"，喂给 signal_rules。"""

    __slots__ = ("asOf", "close", "blueUpper", "blueLower", "cdBuy", "cdSell")

    def __init__(self, bars, lad, cd, i):
        self.asOf = bars[i]["ts"]
        self.close = bars[i]["close"]
        self.blueUpper = lad["blue_upper"][i]
        self.blueLower = lad["blue_lower"][i]
        self.cdBuy = bool(cd["buy"][i])
        self.cdSell = bool(cd["sell"][i])


def detect_signals(symbol, level, bars, observed_at=None, lad=None, cd=None):
    """只看最后一根 Bar 上发生了什么。历史信号不在这里补。

    lad / cd: 由 scan_one 算一次传进来，这里不重复算。
    规则本身在 `signal_rules()`——这条路径和"从事实表读"共用同一份。
    """
    if len(bars) < 2:
        return []

    if lad is None:
        lad = indicators.ladder([b["high"] for b in bars],
                                [b["low"] for b in bars])
    if cd is None:
        cd = indicators.cd_signals([b["close"] for b in bars],
                                   [b["high"] for b in bars],
                                   [b["low"] for b in bars])

    prev = _BarFace(bars, lad, cd, len(bars) - 2)
    cur = _BarFace(bars, lad, cd, len(bars) - 1)
    return signals_between(symbol, level, prev, cur, observed_at)


def scan_one(symbol, level, observed_at=None, bars=None):
    """单标的扫描。返回 (fact, signals, gap)。

    bars: 可选的**内部形状** bars（有 ts/open/high/low/close），由调用方传入。
          传了就不读盘——用于 OpenD 盘中 live Fact；不传照旧 load_bars。
          调用方负责把 L1 富 JSON 转成内部形状（复用 bars.bar_as_of），这里不重复转换。
    gap 不为空表示这只票没算出来，必须如实上报，不许静默跳过。
    """
    if bars is None:
        bars, gap = bar_io.load_bars(symbol, level)
        if gap:
            return None, [], gap
    if not bars:
        return None, [], "no_bars"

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
    if not bars:
        return [], "no_bars"

    highs = [b["high"] for b in bars]
    lows = [b["low"] for b in bars]
    closes = [b["close"] for b in bars]
    lad = indicators.ladder(highs, lows)
    cd = indicators.cd_signals(closes, highs, lows)

    out = []
    # 前 MIN_BARS-1 根不产 Fact：梯子和 CD 都还没稳定。
    # **历史不足 MIN_BARS 时整段都写**：没有"预热完"的起点可跳，
    # 再跳就只剩末尾一根（ANT 只有 11 根日线时，页面只画得出 1 根 K 线）。
    # 短历史用现有全部根预热，有多少写多少。
    start = MIN_BARS - 1 if len(bars) >= MIN_BARS else 0
    #
    # **不切片**：梯子和 CD 是因果序列（第 i 项只依赖第 i 根及之前），
    # 所以 `lad[k][i]` 就是"截至第 i 根算出来的值"。原来每根都切 6 条数组
    # （`{k: v[:i+1]}`）+ 切一次 bars，1000 根 × 6 周期 × 86 只 = O(n²)。
    # 可选指标需要"截至第 i 根"的收盘序列，`compute_fact` 内部只取末尾 250 根。
    for i in range(start, len(bars)):
        out.append(compute_fact(symbol, level, bars, None,
                                lad=lad, cd=cd, i=i, closes=closes))
    return out, None


def scan_fill(symbol, level):
    """**缺历史 / 缺字段 / 有新 Bar 三条路，自己判断。** 返回 (facts, mode, gap)。

    为什么需要它（2026-12-05 用户定）：
    没数据时要全量回填，日常只补新增的那几根。这个判断不能靠人记、
    也不能靠临时脚本——否则第一次部署忘了回填，系统就永远是空的；
    或者每天全量重算，白烧 CPU。

    判据只有一条：**看事实表本身**，不看日期、不看配置。

    | 事实表状态 | 走哪条 | 为什么 |
    |---|---|---|
    | 缺 CORE_FIELDS 里的任何字段 | 全量**重建** `scan_history` | 老表是旧 schema，补一个字段没用，要整表重算 |
    | 不存在 / 空 | 全量 `scan_history` | 没历史就只能整段算 |
    | 有历史，最新一根 < 最新 Bar | 增量逐根补 | **算 `latest` 之后的每一根** |
    | 有历史，最新一根 == 最新 Bar | **重算最后一根，覆盖** | 同一周期内源 Bar 还会变（周线 asOf 固定在周一，OHLC 随日线走）；拉最新的就一定对，重算一轮只是白跑一轮，不值得为它加内容对比判据 |
    | 有历史，最新一根 > 最新 Bar | 什么都不做 | K 线回退了，不许把事实表写回去 |

    **schema 检测放最前面**：老表即使 asOf 已经是最新，也是旧格式；
    只看 asOf 会把它判成 skip，新字段永远补不上（2026-12-05 chg 踩过）。

    检测不认具体字段名——`l2_out.facts_state()` 拿 `CORE_FIELDS` 比对。
    以后往 `l2_out.Fact` 加任何 core 字段，这里自动重建整张表，
    不需要为那个字段写补丁、也不需要改这段判断。

    为什么增量要算 `latest` 之后的**全部**：
    `scan_history` 是按"截至第 i 根"取的，所以第 i 根的 CD 只依赖它自己及之前的数据，
    **已经算过的根不会变**——于是只需要补 `latest` 之后那些。
    注意是"之后那些"，不是"最后一根"：关机一次补回 8 根时，中间 7 根也必须补，
    否则 5 日窗口和 CD 序列都会断在缺口上，而且因为"最新一根"是对的，全程不报错。
    """
    bars, gap = bar_io.load_bars(symbol, level)
    if gap:
        return [], "none", gap
    if not bars:
        return [], "none", "no_bars"

    newest = bars[-1]["ts"]
    latest, missing, count = l2_out.facts_state(level, symbol)
    if missing:
        facts, gap = scan_history(symbol, level)
        return (facts or []), "rebuild", gap
    if latest is None:
        facts, gap = scan_history(symbol, level)
        return (facts or []), "full", gap

    # K 线回退（事实表比源还新）时不能写回去，否则数据倒退。
    if latest > newest:
        return [], "skip", None

    # 短历史没有"预热完"的起点：每根都该在表里。
    # 旧规则可能只落过末尾一根（ANT 日线 11 根 → 1 行），这里整段重算，
    # `append_facts` 同 asOf 覆盖，只会补缺、不会重复写——不用手动删表重建。
    if len(bars) < MIN_BARS and count < len(bars):
        facts, gap = scan_history(symbol, level)
        return (facts or []), "incr", gap

    # asOf 相同 = 最后一根还在同一周期内（周线固定在周一，盘中日线也可能重抓），
    # 无条件重算这一根并覆盖。判据只有 asOf，不比 OHLC：重算一轮的代价是白跑一轮，
    # 比它为每次 fill 加一套内容对比、还得处理"哪些根跟着变"便宜得多。
    #
    # asOf 更新 = 增量补 `latest` 之后的**每一根**，不是只算最后一根。
    # 为什么不能只算最后一根（2026-12-06 修，关机 4 小时的场景）：
    # 机器关机 4 小时会一次补回 8 根，只算第 8 根的话前 7 根永久缺失：
    # 5 日窗口少算、CD 序列断开——而且全程不报错，因为"最新一根"是对的。
    pending = ([len(bars) - 1] if latest == newest
               else [i for i, b in enumerate(bars) if b["ts"] > latest])
    if not pending:
        return [], "skip", None

    # 梯子和 CD 各算一次，按下标取每一根（和 scan_history 同一套依据：
    # 它们是因果序列，第 i 项只依赖第 i 根及之前，所以 lad[k][i] 就是截至第 i 根的值）。
    highs = [b["high"] for b in bars]
    lows = [b["low"] for b in bars]
    closes = [b["close"] for b in bars]
    lad = indicators.ladder(highs, lows)
    cd = indicators.cd_signals(closes, highs, lows)
    facts = [compute_fact(symbol, level, bars, None,
                          lad=lad, cd=cd, i=i, closes=closes) for i in pending]
    return facts, "incr", None


def scan_all(level, symbols, observed_at=None):
    """全量扫描。返回 (facts, signals, gaps)。

    ⚠️ **诊断入口，不是数据源。**
    L3 的判定只读事实表（`data_ctx.latest_facts`）。谁要是从这里给页面供数，
    同一根 Bar 就又有了两个来源——列表显示现场值、详情显示表值（2026-12-05
    修过一次，别修回去）。日常补表走 `scan.fill()`。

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
    """把一批标的补进事实表。**自己判断全量/重建/增量。**

    这是**唯一**该被日常调用的入口。`scan_all` 只算最新一根，
    `scan_history` 只算全历史——两个都是原语，选哪个是这里的事。

    rebuild 与 full 的区别只在写入方式：rebuild 整表替换（老行要被换掉），
    full 追加（还没有表）。两者都调用同一个 `append_facts`。

    返回 {"full": [...], "rebuild": [...], "incr": [...], "skip": [...],
          "gap": {...}, "written": n}
    """
    out = {"full": [], "rebuild": [], "incr": [], "skip": [],
           "gap": {}, "written": 0}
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
            out["written"] += l2_out.append_facts(
                facts, replace=(mode == "rebuild"))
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
        print("全量 %d 只 · 重建 %d 只 · 增量 %d 只 · 已最新 %d 只 · 缺口 %d 只 · 写入 %d 行"
              % (len(r["full"]), len(r["rebuild"]), len(r["incr"]),
                 len(r["skip"]), len(r["gap"]), r["written"]))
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
