"""L2 扫描器：Bar → Fact + Signal。只算数，不下结论（ADR-0001）。

职责边界（写死，别越界）：
- 只读 L1 的 K 线，不改、不补、不修正
- 只输出数值和布尔，不输出"该买/该卖"
- 不读 events.jsonl（谁持仓是阶段 2/3 的事）
- 写事实表只经 `l2_out.append_facts`（自己不直接开文件写）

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
from dataclasses import dataclass, asdict

import _boot_l2  # noqa: E402,F401  sys.path 只在这里设一次

import bars as bar_io
import indicators
import l2_out
import metrics
import periods
import timeutil

# 预热长度：黄梯要 89/90 根才收敛。**不是准入门槛**——
# 历史不足这么多根时，用现有全部根预热、有多少算多少，不许整只票不出数。
MIN_BARS = 90


# Fact 定义在 l2_out——它是事实表 schema 的唯一来源（CORE_FIELDS 从它派生）。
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

def _fact_start(n_bars):
    """事实序列的起点下标：前 MIN_BARS-1 根是预热，短历史从 0 起。"""
    return MIN_BARS - 1 if n_bars >= MIN_BARS else 0


def compute_fact(symbol, level, bars, observed_at=None, lad=None, cd=None,
                 i=None, closes=None, metrics_row=None, on=None):
    """Bar 序列 → Fact。只算数。

    lad / cd: 已经算好的梯子和 CD。scan_one 传进来，避免同一只票的 746 根被算两遍。
              传 None 时自己算（只有单测会这样）。
    i / closes: **只算第 i 根**（默认最后一根），closes 是预先取好的收盘序列。
    metrics_row: 预先一次算好的第 i 根可选指标（`optional_metrics` 的一行）；
                传 None 时按截至 i 的事实前缀现算（单测/散调用）。
    """
    if observed_at is None:
        observed_at = timeutil.now_iso()
    if closes is None:
        closes = [b["close"] for b in bars]
    if i is None:
        i = len(bars) - 1
    if on is None:
        on = metrics.enabled()
    last = bars[i]

    if lad is None or cd is None:
        _, lad, cd = _prepare(bars, lad=lad, cd=cd)
    blue_upper = lad["blue_upper"][i]
    blue_lower = lad["blue_lower"][i]
    yellow_upper = lad["yellow_upper"][i]
    yellow_lower = lad["yellow_lower"][i]
    blue_mid = lad["blue_mid"][i]
    yellow_mid = lad["yellow_mid"][i]

    close = last["close"]
    position = ladder_position(close, blue_upper, blue_lower)

    if metrics_row is None:
        prefix = bars[:i + 1]
        metrics_row = optional_metrics(level, prefix, on)[-1]
    extra = dict(metrics_row)
    if "distBlueUpper" in on:
        extra["distBlueUpper"] = _value(
            "distBlueUpper",
            dist_blue_upper(close, blue_upper, blue_lower, position), i + 1,
            metrics.min_bars("distBlueUpper"), 2)

    tail = closes[max(0, i + 1 - 2):i + 1]
    return l2_out.Fact(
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
        bars=i + 1,
        cdBuy=bool(cd["buy"][i]),
        cdSell=bool(cd["sell"][i]),
        chg=_round(indicators.return_over_n(tail, 1)),
        **extra,
    )


def ladder_position(close, blue_upper, blue_lower):
    """价格在蓝梯的哪一段：2 站上 / 1 带内 / 0 跌破。

    公式只此一份：`compute_fact` 用收盘价算 Fact 调它，L3 的 `quote()` 用盘中价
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


def dist_blue_upper(close, blue_upper, blue_lower, position):
    """distBlueUpper 的口径：站上看上沿，其余看下沿，正负同距离方向。"""
    base = blue_upper if position == 2 else blue_lower
    return distance_pct(close, base)


def project(fact, price):
    """一根已算好的 `Fact` + 一个价格 → (position, distBlueUpper)。

    **"价落在蓝梯哪一段"是 L2 的知识，L3 只调用、不自己拼。**
    盘中要显示实时位置时，L3 拿快照价调这个函数：公式和 `compute_fact`
    用的是同一对 `ladder_position` / `distance_pct`，不存在第二套判据。

    梯沿缺失（None）就原样返回 `Fact` 里的值——算不出不编。
    价格传 None 同理（调用方本该在没快照时直接用 Fact 值，这里兜一层）。
    """
    pos = ladder_position(price, fact.blueUpper, fact.blueLower)
    if pos is None:
        return fact.position, fact.distBlueUpper
    base = fact.blueUpper if pos == 2 else fact.blueLower
    return pos, distance_pct(price, base)


def _value(name, v, rows, min_bars, digits=None):
    """前提满足却算出 None = 算错，抛异常；否则按位小数返回。"""
    if v is None:
        raise ValueError("指标 %s 前提已满足（%d 根 >= %d）却算不出"
                         % (name, rows, min_bars))
    return round(v, digits) if digits is not None else v


def optional_metrics(level, bars_slice, on=None):
    """按 `metrics.enabled()` **一次算整列**可选指标（PLAN-40 I3）。

    输入必须是**完整源 Bar 序列（从第 1 根起，含 `_fact_start` 之前的预热根）**；
    返回同长 list[dict]，第 i 项对应源第 i 根（`Fact.bars == i + 1`）。
    调用方按事实下标取用，**不得先切掉预热根再传入**——否则 `min_bars` 阈值整体
    右移 89 根，生成的事实表会被 `l2_out.facts_state()` 判成 `schema_old`。
    EMA/ATR 等只算一遍，不在每根 Bar 重跑整段前缀。

    三态：
      字段有值   = 算得出
      字段不存在 = 不该算：指标关着 / 前提不足（bars < min_bars） / 条件形态未命中
      null       = 算错了：前提够却得出 None → 抛异常，不静默落盘

    distBlueUpper 依赖当根梯沿，由 compute_fact 在取得 position 后补上。
    """
    n = len(bars_slice)
    out = [{} for _ in range(n)]
    if not n:
        return out
    on = metrics.enabled() if on is None else on
    closes = [b["close"] for b in bars_slice]
    opens = [b["open"] for b in bars_slice]
    highs = [b["high"] for b in bars_slice]
    lows = [b["low"] for b in bars_slice]

    def assign(name, col, digits=None):
        if name not in on:
            return
        mb = metrics.min_bars(name)
        for j in range(mb - 1, n):
            out[j][name] = _value(name, col[j], j + 1, mb, digits)

    def assign_if(name, col):
        """条件形态：有值才写，未命中/前提不足字段不存在。"""
        if name not in on:
            return
        mb = metrics.min_bars(name)
        for j in range(mb - 1, n):
            if col[j] is not None:
                out[j][name] = col[j]

    # 旧 5 个可选指标（除 distBlueUpper 外）
    if "chg20" in on:
        assign("chg20", indicators.return_series(closes, 20), 2)
    if "chg60" in on:
        assign("chg60", indicators.return_series(closes, 60), 2)
    if "distHigh" in on:
        assign("distHigh", indicators.distance_from_high_series(closes, 250), 2)
    if "pct250" in on:
        assign("pct250", indicators.price_percentile_series(closes, 250), 1)

    # 筛选器/个股页逐 Bar 指标（字段名 = scanner_fields.column）
    if "perf_week" in on:
        assign("perf_week", indicators.return_series(closes, 5))
    if "perf_month" in on:
        assign("perf_month", indicators.return_series(closes, 21))
    if "perf_3m" in on:
        assign("perf_3m", indicators.return_series(closes, 63))
    if "perf_6m" in on:
        assign("perf_6m", indicators.return_series(closes, 126))
    if "ema_10_distance" in on:
        assign("ema_10_distance", indicators.ema_distance_series(closes, 10))
    if "ema_20_distance" in on:
        assign("ema_20_distance", indicators.ema_distance_series(closes, 20))
    if "ema_50_distance" in on:
        assign("ema_50_distance", indicators.ema_distance_series(closes, 50))
    if "se_atr14_pct" in on:
        assign("se_atr14_pct",
               indicators.atr_pct_series(highs, lows, closes, 14))
    if "week_52_high_distance" in on or "week_52_low_distance" in on:
        hi52, lo52 = indicators.high_low_distance_series(closes, 252)
        if "week_52_high_distance" in on:
            assign("week_52_high_distance", hi52)
        if "week_52_low_distance" in on:
            assign("week_52_low_distance", lo52)
    if "gap_percent" in on:
        assign("gap_percent", indicators.gap_pct_series(opens, closes))

    retest_names = ("ema50_retest", "ema50_trigger", "ema50_pullback_atr",
                    "ema50_swing_high", "ema50_runup_atr")
    if any(name in on for name in retest_names):
        cols = indicators.ema50_retest_series(highs, lows, closes)
        for name, key in zip(retest_names,
                             ("hit", "trigger", "pullbackAtr",
                              "swingHigh", "runupAtr")):
            assign_if(name, cols[key])

    # 高开低走只对日线成立（用户 2026-12-20 定；非日线字段不存在 = 不适用）
    fade_names = ("gap_fade", "gap_fade_gap_pct", "gap_fade_close_pos")
    if level == "daily" and any(name in on for name in fade_names):
        cols = indicators.gap_fade_series(opens, highs, lows, closes)
        for name, key in zip(fade_names, ("hit", "gapPct", "closePos")):
            assign_if(name, cols[key])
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

    if lad is None or cd is None:
        _, lad, cd = _prepare(bars, lad=lad, cd=cd)

    prev = _BarFace(bars, lad, cd, len(bars) - 2)
    cur = _BarFace(bars, lad, cd, len(bars) - 1)
    return signals_between(symbol, level, prev, cur, observed_at)


def _prepare(bars, lad=None, cd=None):
    highs = [b["high"] for b in bars]
    lows = [b["low"] for b in bars]
    closes = [b["close"] for b in bars]
    if lad is None:
        lad = indicators.ladder(highs, lows)
    if cd is None:
        cd = indicators.cd_signals(closes, highs, lows)
    return closes, lad, cd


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
    closes, lad, cd = _prepare(bars)
    on = metrics.enabled()
    metric_rows = optional_metrics(level, bars, on)

    fact = compute_fact(symbol, level, bars, observed_at, lad=lad, cd=cd,
                        closes=closes, metrics_row=metric_rows[-1], on=on)
    signals = detect_signals(symbol, level, bars, observed_at, lad=lad, cd=cd)
    return fact, signals, None


def scan_history(symbol, level, bars=None):
    """把这只票**全部历史 Bar** 算成 Fact 列表。

    为什么需要它（2026-12-05）：
    事实表是"一根 Bar 一行"，要问"5 日内有没有 CD"得往前读几行。
    但 `scan_one` 只算最后一根——历史从哪来？

    **不是逐根重算**：`ladder()` 和 `cd_signals()` 本来就返回与 bars 等长的序列。
    算一次整段，取每一根即可。这就是"公式算一次"。

    返回 (facts, gap)。gap 非空表示这只票算不了。
    """
    if bars is None:
        bars, gap = bar_io.load_bars(symbol, level)
        if gap:
            return [], gap
    if not bars:
        return [], "no_bars"

    closes, lad, cd = _prepare(bars)
    on = metrics.enabled()

    out = []
    # 前 MIN_BARS-1 根不产 Fact：梯子和 CD 都还没稳定。
    # **历史不足 MIN_BARS 时整段都写**：没有"预热完"的起点可跳。
    start = _fact_start(len(bars))
    # 可选指标按完整源 Bar 列一次算整列（EMA/ATR/滚动窗口都只算一遍）。
    metric_rows = optional_metrics(level, bars, on)
    for i in range(start, len(bars)):
        out.append(compute_fact(symbol, level, bars, None,
                                lad=lad, cd=cd, i=i, closes=closes,
                                metrics_row=metric_rows[i], on=on))
    return out, None


def live_facts(symbol, level, raw_bars):
    """OpenD seed/push → 临时 facts；正式原始历史只用于预热，不写表。

    只有窗口实际重合，才可衔接正式历史和 seed；缺口不会被当成连续走势。
    """
    incoming = {b["ts"]: b for b in bar_io.normalize_bars(raw_bars, level)}
    if not incoming:
        return [], "no_live_bars"
    base, _ = bar_io.load_bars(symbol, level)
    official = {b["ts"]: b for b in base}
    if official and official.keys() & incoming.keys():
        # 正式历史覆盖优先；未收盘 OpenD bar 不进入正式源。
        merged = {**incoming, **official}
    else:
        merged = incoming
    rows = sorted(merged.values(), key=lambda b: b["ts"])[-370:]
    facts, gap = scan_history(symbol, level, bars=rows)
    coverage = gap or ("seed 与正式历史未重合" if official and not official.keys() & incoming.keys() else None)
    return [f for f in facts if f.asOf in incoming], coverage


def scan_fill(symbol, level, existing=None):
    """**缺历史 / 有新 Bar / 缺字段报缺**，自己判断。返回 (facts, mode, gap)。

    判据只有一条：**看事实表本身**，不看日期、不看配置。

    | 事实表状态 | 走哪条 | 为什么 |
    |---|---|---|
    | 缺 CORE_FIELDS 或启用中的无条件可选指标 | 报缺 `schema_old`，不改写 | 历史位置不可改，运行时没有重建/覆盖通道 |
    | 不存在 / 空 | 全量 `scan_history` | 没历史就只能整段算 |
    | 有历史，最新一根 < 最新 Bar | 增量逐根补 | **算 `latest` 之后的每一根** |
    | 有历史，最新一根 == 最新 Bar | 跳过 | 同 asOf 不重算、不覆盖 |
    | 周线最新一根 > 最新已收盘 Bar | 报缺 `weekly_fact_ahead_of_source` | 旧规则可能把进行中周线写进过去位置；保留原行并报缺，不自动重建 |
    | 短历史残表：表行数 < 源 Bar 数 | 报缺 `short_history_incomplete` | 缺的前几根无法只追加补回，也不覆盖旧行 |
    | 非周线最新一根 > 最新 Bar | 跳过 | K 线回退了，不许把事实表写回去 |

    **schema 检测放最前面**：老表即使 asOf 已经是最新，也缺字段；只报缺，
    不自动重建，也不静默把缺字段当成无信号。

    检测不认具体字段名——`l2_out.facts_state()` 拿 `CORE_FIELDS` 比对。
    以后往 `l2_out.Fact` 加任何 core 字段，这里会报缺；
    schema 升级如确需处理，离开运行时作为一次性离线治理单独决定。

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

    # 先把当前表读进来一次（facts_state / 起点定位共用这一份）。
    if existing is None:
        existing = l2_out.read_fact_rows(level, symbol)

    newest = bars[-1]["ts"]
    latest, missing, count = l2_out.facts_state(level, symbol, rows=existing)
    # schema 旧（缺 core 或缺启用中的无条件可选指标）→ 报缺，不改写、不重建。
    if missing:
        return [], "none", "schema_old:%s" % ",".join(sorted(missing)[:3])
    if latest is None:
        facts, gap = scan_history(symbol, level, bars=bars)
        return (facts or []), "full", gap

    # 旧规则把进行中的周线写成了过去 asOf（周一）。源里已收完的周线最新只到
    # 上一周时，表里的行比源还新——不覆盖、不重建，保留原样并显式报缺。
    if level == "weekly" and latest > newest:
        return [], "none", "weekly_fact_ahead_of_source"

    # 短历史旧规则只落过末尾一根：缺的前几根无法用"只追加"补回，也不重建。
    # 先于 newest <= latest 判断：这种表的最新行已经等于源末根，但行数是残的。
    if len(bars) < MIN_BARS and count < len(bars):
        return [], "none", "short_history_incomplete"

    # 事实表只追加：newest <= latest 幂等跳过（同 asOf 不再重算覆盖）。
    if newest <= latest:
        return [], "skip", None

    # 只补 latest 之后的每一根已收盘 Bar（关机一次补回 8 根时中间 7 根也要补）。
    pending = [i for i, b in enumerate(bars) if b["ts"] > latest]
    if not pending:
        return [], "skip", None

    # 可选指标按完整源 Bar 列一次算整列（与整段 scan_history 同一套种子和阈值），
    # 增量追加出来的第 i 根与全量重算的第 i 根完全一致。
    on = metrics.enabled()
    metric_rows = optional_metrics(level, bars, on)
    closes, lad, cd = _prepare(bars)
    facts = [compute_fact(symbol, level, bars, None,
                          lad=lad, cd=cd, i=i, closes=closes,
                          metrics_row=metric_rows[i], on=on)
             for i in pending]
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
    """把一批标的补进事实表。**自己判断全量/增量/跳过/报缺。**

    这是**唯一**该被日常调用的入口。`scan_all` 只算最新一根，
    `scan_history` 只算全历史——两个都是原语，选哪个是这里的事。

    只追加：先全部算完，再经 `l2_out.append_facts()` 唯一写入口逐文件原子写入；
    中途写失败则本次任务报错，下次按 asOf 补齐剩余票，不保证跨文件原子。
    没有 rebuild，不覆盖旧行；缺字段/残表/周线旧行进 `gap`，文件原样不动。

    返回 {"full": [...], "incr": [...], "skip": [...], "gap": {...}, "written": n}
    """
    out = {"full": [], "incr": [], "skip": [], "gap": {}, "written": 0}
    pending = []
    for sym in symbols:
        existing = l2_out.read_fact_rows(level, sym)
        facts, mode, gap = scan_fill(sym, level, existing=existing)
        if gap:
            out["gap"][sym] = gap
            continue
        if mode == "skip":
            out["skip"].append(sym)
            continue
        out[mode].append(sym)
        pending.extend(facts)
    if pending:
        out["written"] = l2_out.append_facts(pending)
    return out


def main():
    ap = argparse.ArgumentParser(description="L2 扫描：Bar → Fact/Signal（只算数，不写盘）")
    ap.add_argument("--level", default="daily", choices=periods.order(periods.KNOWN))
    ap.add_argument("--symbols", default=None, help="逗号分隔的标的代码")
    ap.add_argument("--json", action="store_true", help="输出 JSON 而不是统计")
    ap.add_argument("--limit", type=int, default=5, help="每个信号最多列几个例子")
    ap.add_argument("--fill", action="store_true",
                    help="回填事实表（自动判断全量/增量）。不给则只算不写。")
    args = ap.parse_args()

    symbols = None
    if args.symbols:
        symbols = [s.strip() for s in args.symbols.split(",") if s.strip()]

    if not symbols:
        ap.error("请指定 --symbols；日常扫描由执行扫描入口传入 Watchlist")

    if args.fill:
        r = fill(args.level, symbols)
        print("=== %s 回填 ===" % args.level)
        print("全量 %d 只 · 增量 %d 只 · 已最新 %d 只 · 缺口 %d 只 · 写入 %d 行"
              % (len(r["full"]), len(r["incr"]),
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
