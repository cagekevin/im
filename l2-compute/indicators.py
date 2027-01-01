"""L2 指标库：只算数，不判断（ADR-0001 判断只在 L3）。

放这里的原因（ADR-0004 一个公式只有一份）：
- 梯子和 CD 是整套体系的核心指标，必须只有一份实现
- 之前临时写在 l3-analysis 的 mockup 目录里，那是越层

两个指标都来自用户提供的通达信公式（2026-12-04 验证与 Futu 一致）。

【梯子】
  蓝梯上沿 = EMA(High, 24)
  蓝梯下沿 = EMA(Low, 23)
  黄梯上沿 = EMA(High, 89)
  黄梯下沿 = EMA(Low, 90)
  注：通达信梯子公式里的 EMA40/EMA50 不参与梯子（用户确认无用）；
      EMA50 只作缠论图上的叠加均线（chanlun.ema50_series 调 ema()，不另写公式）。

【CD 指标】
  完整通达信公式实现，见 cd_signals() 的 docstring。
"""


def ema(values, n):
    """EMA：指数移动平均。首值取第一个样本（通达信同此约定）。"""
    if not values:
        return []
    k = 2.0 / (n + 1)
    out = [values[0]]
    for v in values[1:]:
        out.append(v * k + out[-1] * (1 - k))
    return out


def ladder(highs, lows):
    """梯子：用最高价算上沿、最低价算下沿的通道。

    返回 dict，六条序列与输入等长。

    `*_mid` 也在这里给出（上下沿中值 = 蜡烛与梯子 6 种排列的判定口径）。
    以前 scan 和 process 各算一遍 `(上+下)/2`——同一个定义两处实现，
    哪天判定口径改成加权中值就会只改一处。
    """
    blue_up, blue_dn = ema(highs, 24), ema(lows, 23)
    yellow_up, yellow_dn = ema(highs, 89), ema(lows, 90)
    return {
        "blue_upper": blue_up,     # 蓝梯上沿
        "blue_lower": blue_dn,     # 蓝梯下沿
        "blue_mid": [(a + b) / 2.0 for a, b in zip(blue_up, blue_dn)],
        "yellow_upper": yellow_up, # 黄梯上沿
        "yellow_lower": yellow_dn, # 黄梯下沿
        "yellow_mid": [(a + b) / 2.0 for a, b in zip(yellow_up, yellow_dn)],
    }


def _barslast(cond):
    """BARSLAST：距上一次条件成立的根数；从未成立返回大数（视为无穷）。"""
    out = []
    last = -1
    for i, c in enumerate(cond):
        if c:
            last = i
        out.append(i - last if last >= 0 else 10 ** 6)
    return out


def _ref_dyn(arr, offsets):
    """REF(arr, N)：N 逐根变化时的动态偏移。越界返回 None。"""
    return [arr[i - o] if (o is not None and o < 10 ** 5 and i - o >= 0) else None
            for i, o in enumerate(offsets)]


def _hhv(arr, n_arr):
    """HHV(arr, N)：N 根内最高。N 逐根变化。"""
    out = []
    for i in range(len(arr)):
        n = n_arr[i]
        if n is None or n >= 10 ** 5:
            out.append(None)
            continue
        out.append(max(arr[max(0, i - n + 1):i + 1]))
    return out


def _llv(arr, n_arr):
    """LLV(arr, N)：N 根内最低。N 逐根变化。"""
    out = []
    for i in range(len(arr)):
        n = n_arr[i]
        if n is None or n >= 10 ** 5:
            out.append(None)
            continue
        out.append(min(arr[max(0, i - n + 1):i + 1]))
    return out


def dif_series(closes):
    """DIF = EMA(12) - EMA(26)，逐 Bar 列（通达信 MACD 口径）。

    CD 公式的 D 与背驰比较（agents/scripts 的 price_action / sector_action）共用这一份。
    注意：缠论引擎（chanlun_core）的 MACD 走 TA-Lib、种子口径不同（原样搬运不改），
    不与这里合并。
    """
    return [a - b for a, b in zip(ema(closes, 12), ema(closes, 26))]


def cd_signals(closes, highs, lows):
    """CD 指标（通达信原公式实现）。

    抄底 ▲（buy）：底背离 + 价格新低后，DIF 在零轴下首次收敛（abs 缩 >=1%）的当根，
                   即跌势衰竭的第一根——不是"加速下跌"（旧注释写反，公式为准）。
    卖出 ▼（sell）：顶背离 + 价格新高后，DIF 在零轴上首次收敛（缩 >=1%）的当根，
                   即涨势衰竭的第一根——不是"加速上涨"（同上）。

    用户确认的底层性质：
      抄底只出现在下跌段，卖出只出现在上涨段。SPY 长期上涨 → 抄底 0 次是对的。

    返回 dict，buy / sell 是与输入等长的布尔序列。
    """
    n = len(closes)
    if n < 30:
        return {"buy": [False] * n, "sell": [False] * n}

    D = dif_series(closes)
    A = ema(D, 9)
    M = [(d - a) * 2 for d, a in zip(D, A)]
    Mprev = [None] + M[:-1]
    Dprev = [None] + D[:-1]

    cond_n1 = [i > 0 and Mprev[i] >= 0 and M[i] < 0 for i in range(n)]
    cond_mm1 = [i > 0 and Mprev[i] <= 0 and M[i] > 0 for i in range(n)]
    N1p1 = [x + 1 for x in _barslast(cond_n1)]
    MM1p1 = [x + 1 for x in _barslast(cond_mm1)]

    CC1 = _llv(closes, N1p1)
    DIFL1 = _llv(D, N1p1)
    CH1 = _hhv(closes, MM1p1)
    DIFH1 = _hhv(D, MM1p1)

    CC2 = _ref_dyn(CC1, MM1p1)
    CC3 = _ref_dyn(CC2, MM1p1)
    DIFL2 = _ref_dyn(DIFL1, MM1p1)
    DIFL3 = _ref_dyn(DIFL2, MM1p1)
    CH2 = _ref_dyn(CH1, N1p1)
    CH3 = _ref_dyn(CH2, N1p1)
    DIFH2 = _ref_dyn(DIFH1, N1p1)
    DIFH3 = _ref_dyn(DIFH2, N1p1)

    def ok(*xs):
        return all(x is not None for x in xs)

    # ---- 抄底 ----
    AAA = [ok(CC1[i], CC2[i], DIFL1[i], DIFL2[i]) and CC1[i] < CC2[i]
           and DIFL1[i] > DIFL2[i] and Mprev[i] < 0 and D[i] < 0 for i in range(n)]
    BBB = [ok(CC1[i], CC3[i], DIFL1[i], DIFL2[i], DIFL3[i]) and CC1[i] < CC3[i]
           and DIFL1[i] < DIFL2[i] and DIFL1[i] > DIFL3[i]
           and Mprev[i] < 0 and D[i] < 0 for i in range(n)]
    CCC = [(AAA[i] or BBB[i]) and D[i] < 0 for i in range(n)]

    CCCprev = [False] + CCC[:-1]
    JJJ = [CCCprev[i] and ok(Dprev[i]) and abs(Dprev[i]) >= abs(D[i]) * 1.01
           for i in range(n)]
    JJJprev = [False] + JJJ[:-1]
    buy = [(not JJJprev[i]) and JJJ[i] for i in range(n)]

    # ---- 卖出 ----
    ZJDBL = [ok(CH1[i], CH2[i], DIFH1[i], DIFH2[i]) and CH1[i] > CH2[i]
             and DIFH1[i] < DIFH2[i] and Mprev[i] > 0 and D[i] > 0 for i in range(n)]
    GXDBL = [ok(CH1[i], CH3[i], DIFH1[i], DIFH2[i], DIFH3[i]) and CH1[i] > CH3[i]
             and DIFH1[i] > DIFH2[i] and DIFH1[i] < DIFH3[i]
             and Mprev[i] > 0 and D[i] > 0 for i in range(n)]
    DBBL = [(ZJDBL[i] or GXDBL[i]) and D[i] > 0 for i in range(n)]
    DBBLprev = [False] + DBBL[:-1]
    DBJG = [DBBLprev[i] and ok(Dprev[i]) and Dprev[i] >= D[i] * 1.01 for i in range(n)]
    DBJGprev = [False] + DBJG[:-1]
    sell = [(not DBJGprev[i]) and DBJG[i] for i in range(n)]

    return {"buy": buy, "sell": sell}


# ---------------------------------------------------------------------------
# 距离类指标：从 process.py 搬过来的，公式 owner 只留这里
# process.py 里的同名函数已改为转发，避免两份定义
# ---------------------------------------------------------------------------

def return_over_n(closes, n):
    """N 日涨跌(%)：取 `return_series` 最后一根（唯一公式）。"""
    return return_series(closes, n)[-1] if closes else None


def distance_from_high(closes, n=250):
    """距 N 日高点(%)：取 `distance_from_high_series` 最后一根（唯一公式）。"""
    return distance_from_high_series(closes, n)[-1] if closes else None


def wilder_mean(values, n):
    """Wilder 平滑，前 n 项均值为首值，输出与输入等长。"""
    if n < 1 or len(values) < n:
        return None
    out = [None] * len(values)
    value = sum(values[:n]) / n
    out[n - 1] = value
    for i in range(n, len(values)):
        value = (value * (n - 1) + values[i]) / n
        out[i] = value
    return out


def atr(highs, lows, closes, n=14):
    """Wilder ATR（真实波幅均值）。返回与输入等长列表，前 n-1 个为 None。

    出处：Wilder (1978) New Concepts in Technical Trading Systems。
    TR = max(high-low, |high-前收|, |low-前收|)；ATR = TR 的 Wilder RMA。
    长度不齐或 size < n 返回 None（不补 0）。
    """
    size = len(closes)
    if size != len(highs) or size != len(lows) or size < n:
        return None
    tr = [max(highs[i] - lows[i],
              abs(highs[i] - closes[i - 1]),
              abs(lows[i] - closes[i - 1])) if i else highs[i] - lows[i]
          for i in range(size)]
    return wilder_mean(tr, n)


# ---------------------------------------------------------------------------
# 逐 Bar 指标列（PLAN-40 I3）
#
# 输入都是按时间升序的「事实序列」（从事实表第一行起，而不是任取尾部 250 根）。
# 返回与输入等长、逐 Bar 因果的值：第 i 项只依赖 0..i。
# 每个公开函数只实现一次公式；旧「取最后一根」的函数是它的薄包装。
# ---------------------------------------------------------------------------

def return_series(closes, n):
    """N 根涨跌 % 的逐 Bar 列；不足 n+1 根的位置为 None。"""
    out = [None] * len(closes)
    for i in range(n, len(closes)):
        prev = closes[i - n]
        out[i] = (closes[i] / prev - 1) * 100 if prev else None
    return out


def ema_distance_series(closes, n):
    """距 EMA(n) % 的逐 Bar 列；先按整段序列算一次 EMA。"""
    out = [None] * len(closes)
    if len(closes) < n:
        return out
    e = ema(closes, n)
    for i in range(n - 1, len(closes)):
        out[i] = (closes[i] / e[i] - 1) * 100 if e[i] else None
    return out


def atr_pct_series(highs, lows, closes, n=14):
    """ATR(n) / close × 100 的逐 Bar 列；ATR 只算一次。"""
    out = [None] * len(closes)
    values = atr(highs, lows, closes, n)
    if values is None:
        return out
    for i in range(n - 1, len(closes)):
        a, c = values[i], closes[i]
        out[i] = a / c * 100 if a is not None and c else None
    return out


def high_low_distance_series(closes, n):
    """距最近 n 根最高/最低收盘的 % 列（负数=低于高点，正数=高于低点）。

    至少 n 根才出值，窗口取含当根的最近 n 根。
    用单调队列，O(n) 算完整列。
    """
    from collections import deque
    high = [None] * len(closes)
    low = [None] * len(closes)
    if len(closes) < n:
        return high, low
    dq_max, dq_min = deque(), deque()
    for i, c in enumerate(closes):
        while dq_max and closes[dq_max[-1]] <= c:
            dq_max.pop()
        dq_max.append(i)
        if dq_max[0] <= i - n:
            dq_max.popleft()
        while dq_min and closes[dq_min[-1]] >= c:
            dq_min.pop()
        dq_min.append(i)
        if dq_min[0] <= i - n:
            dq_min.popleft()
        if i >= n - 1:
            hi, lo = closes[dq_max[0]], closes[dq_min[0]]
            high[i] = (c / hi - 1) * 100 if hi else None
            low[i] = (c / lo - 1) * 100 if lo else None
    return high, low


def gap_pct_series(opens, closes):
    """今开相对昨收的跳空 % 逐 Bar 列；第一根或 open 缺失为 None。"""
    out = [None] * len(closes)
    for i in range(1, len(closes)):
        o, pc = opens[i], closes[i - 1]
        out[i] = (o / pc - 1) * 100 if o is not None and pc else None
    return out


def distance_from_high_series(closes, n=250):
    """距最近 n 根最高收盘 % 的逐 Bar 列；第 1 根起可用（窗口不足 n 用现有根）。"""
    from collections import deque
    out = [None] * len(closes)
    dq = deque()
    for i, c in enumerate(closes):
        while dq and closes[dq[-1]] <= c:
            dq.pop()
        dq.append(i)
        if dq[0] <= i - n:
            dq.popleft()
        if i >= 1:
            hi = closes[dq[0]]
            out[i] = (c / hi - 1) * 100 if hi else None
    return out


def price_percentile_series(closes, n=250):
    """自身 n 根价格分位（0-100）的逐 Bar 列；不足 n 根为 None。"""
    import bisect
    out = [None] * len(closes)
    window = []
    for i, c in enumerate(closes):
        bisect.insort(window, c)
        if len(window) > n:
            old = closes[i - n]
            window.pop(bisect.bisect_left(window, old))
        if len(window) == n:
            out[i] = bisect.bisect_left(window, c) / n * 100
    return out


def ema50_retest_series(highs, lows, closes, x_atr=1.0, pullback_atr=1.0,
                        ema_n=50, atr_n=14, window=20):
    """摆动高点回踩形态的逐 Bar 列；EMA/ATR 各只算一次（O(n)）。

    条件与旧 `ema50_retest()` 完全一致：
      趋势背景 close > EMA50；最近 window 根最高 high 为摆动高点；
      涨够 runup >= x_atr；回踩 pullback >= pullback_atr；
      命中时给出 hit/trigger/pullbackAtr/swingHigh/runupAtr，否则该位置全 None。
    """
    from collections import deque
    n = len(closes)
    out = {k: [None] * n for k in
           ("hit", "trigger", "pullbackAtr", "swingHigh", "runupAtr")}
    need = ema_n + atr_n + 2
    if n < need:
        return out
    e = ema(closes, ema_n)
    a = atr(highs, lows, closes, atr_n)
    if a is None:
        return out
    dq = deque()
    for i in range(n):
        while dq and highs[dq[-1]] <= highs[i]:
            dq.pop()
        dq.append(i)
        if dq[0] < i - window + 1:
            dq.popleft()
        if i < need - 1:
            continue
        e2, a2, cur = e[i], a[i], closes[i]
        if e2 is None or e2 <= 0 or a2 is None or a2 <= 0 or cur <= e2:
            continue
        swing = highs[dq[0]]
        runup = (swing - e2) / a2
        if runup < x_atr:
            continue
        pullback = (swing - cur) / a2
        if pullback < pullback_atr:
            continue
        out["hit"][i] = True
        out["trigger"][i] = highs[i]
        out["pullbackAtr"][i] = pullback
        out["swingHigh"][i] = swing
        out["runupAtr"][i] = runup
    return out


def gap_fade_series(opens, highs, lows, closes, close_pos=0.4):
    """高开低走形态的逐 Bar 列；条件与旧 `gap_fade()` 完全一致。

    仅用于日线；非日线由 scan 层不调用（字段不存在 = 不适用）。
    """
    n = len(closes)
    out = {k: [None] * n for k in ("hit", "gapPct", "closePos")}
    for i in range(1, n):
        o, h, l, c, pc = opens[i], highs[i], lows[i], closes[i], closes[i - 1]
        if None in (o, h, l, c, pc) or h <= l or pc <= 0 or o <= pc:
            continue
        pos = (c - l) / (h - l)
        if pos >= close_pos:
            continue
        out["hit"][i] = True
        out["gapPct"][i] = (o / pc - 1) * 100
        out["closePos"][i] = pos
    return out


def ema50_retest(facts, x_atr=1.0, pullback_atr=1.0, ema_n=50, atr_n=14,
                 window=20):
    """单点兼容入口：对 facts 的最后一根求 `ema50_retest_series`。"""
    none = {"hit": None, "trigger": None, "pullbackAtr": None,
            "swingHigh": None, "runupAtr": None}
    if not facts:
        return none
    try:
        highs = [float(f["high"]) for f in facts]
        lows = [float(f["low"]) for f in facts]
        closes = [float(f["close"]) for f in facts]
    except (KeyError, TypeError, ValueError):
        return none
    cols = ema50_retest_series(highs, lows, closes, x_atr, pullback_atr,
                               ema_n, atr_n, window)
    return {k: v[-1] for k, v in cols.items()}


def gap_fade(facts, close_pos=0.4):
    """单点兼容入口：对 facts 的最后一根求 `gap_fade_series`。"""
    none = {"hit": None, "gapPct": None, "closePos": None}
    if not facts or len(facts) < 2:
        return none
    try:
        o = float(facts[-1]["open"])
        h = float(facts[-1]["high"])
        l = float(facts[-1]["low"])
        c = float(facts[-1]["close"])
        pc = float(facts[-2]["close"])
    except (KeyError, TypeError, ValueError):
        return none
    # 序列函数只看当根 OHLC 与昨收，前一根的 open/high/low 不参与判定。
    cols = gap_fade_series([0, o], [0, h], [0, l], [pc, c], close_pos)
    return {k: v[-1] for k, v in cols.items()}


def swing_pivots(highs, lows, closes, n=14, mult=5):
    """5ATR 反转确认的转折点，返回 [(direction, index, price, confirm_i), ...]。

    direction=1 高点、-1 低点；index 是转折点下标，confirm_i 是确认下标
    （价格反向走满 mult×ATR 的那根）。confirm_i 供回测避免未来函数——
    用它之前必须 confirm_i < 当前考察点。
    fib_levels 和回测共用这段识别，避免两处实现。
    """
    size = len(closes)
    if size != len(highs) or size != len(lows) or size <= n:
        return []
    atr_vals = atr(highs, lows, closes, n)
    if atr_vals is None:
        return []
    pivots = []
    direction = 1
    ext, ext_i = highs[0], 0
    for i in range(n, size):
        threshold = mult * atr_vals[i]
        if direction == 1:
            if highs[i] > ext:
                ext, ext_i = highs[i], i
            elif ext - lows[i] >= threshold:
                pivots.append((1, ext_i, ext, i))
                direction, ext, ext_i = -1, lows[i], i
        else:
            if lows[i] < ext:
                ext, ext_i = lows[i], i
            elif highs[i] - ext >= threshold:
                pivots.append((-1, ext_i, ext, i))
                direction, ext, ext_i = 1, highs[i], i
    return pivots


def fib_levels(highs, lows, closes, n=14, mult=5):
    """5ATR 反转认段，取最后一段算斐波那契回撤位与扩展位。

    ATR = TR 的 Wilder RMA（n 根，见 atr()）。从极值反向走满 mult×ATR 确认转折点；
    起点取最后两个转折点中的第一个，终点取它之后的最新极值。
    0 为段终点、1 为段起点，各档位 = 终点 − r × (终点 − 起点)；
    黄金带 = 0.618~0.65。算不出返回 None。
    """
    size = len(closes)
    pivots = swing_pivots(highs, lows, closes, n, mult)
    if len(pivots) < 2:
        return None

    k1, i1, p1, _c1 = pivots[-2]
    k2, i2, p2, _c2 = pivots[-1]
    after = range(i2, size)
    if k2 == 1:
        li = min(after, key=lambda i: lows[i])
        if lows[li] < p1:
            start_idx, start, end_idx, end = i2, p2, li, lows[li]
        else:
            start_idx, start, end_idx, end = i1, p1, i2, p2
    else:
        hi = max(after, key=lambda i: highs[i])
        if highs[hi] > p1:
            start_idx, start, end_idx, end = i2, p2, hi, highs[hi]
        else:
            start_idx, start, end_idx, end = i1, p1, i2, p2

    span = end - start
    levels = {"%.3f" % r: end - r * span
              for r in (0, 0.236, 0.382, 0.5, 0.618, 0.786)}
    extension = {"%.3f" % r: start + r * span for r in (1.272, 1.618)}
    g1, g2 = end - 0.618 * span, end - 0.65 * span
    return {
        "start": start, "end": end,
        "start_idx": start_idx, "end_idx": end_idx,
        "levels": levels,
        "extension": extension,
        "golden": [min(g1, g2), max(g1, g2)],
    }


# ---------------------------------------------------------------------------
# 相对SPY（个股收盘 / 基准 SPY 收盘）与蓝点（口径对齐外部 stock-screener）
# ---------------------------------------------------------------------------

RELSPY_LOOKBACK = 252
_NEW_HIGH_EPS = 1e-12


def _rolling_at_new_high(values, window):
    out = []
    for i, value in enumerate(values):
        start = max(0, i - window + 1)
        roll_max = max(values[start:i + 1])
        out.append(value >= roll_max - _NEW_HIGH_EPS)
    return out


def relspy(stock_dates, stock_closes, benchmark_dates, benchmark_closes,
           normalize=True, lookback=RELSPY_LOOKBACK):
    """相对SPY线与蓝点（外部 stock-screener 口径）。

    基准按时间戳对齐到个股 bar，基准为 0 / 缺失记 None；normalize=True 时除以
    第一个有效比值（只影响显示，不影响新高判断）。蓝点 = RS 创 lookback 日新高
    且股价未创 lookback 日新高；历史不足时 min_periods=1 按已有根数算。
    返回 {"line": [...与个股等长...], "blue_dot_indexes": [...]}。
    """
    if lookback < 1:
        raise ValueError("lookback must be >= 1")
    bench = {}
    for d, c in zip(benchmark_dates, benchmark_closes):
        if d is None or c is None:
            continue
        try:
            value = float(c)
        except (TypeError, ValueError):
            continue
        if value == 0.0:
            continue
        bench[str(d)] = value

    ratios = []
    prices = []
    for d, c in zip(stock_dates, stock_closes):
        if c is None:
            ratios.append(None)
            prices.append(None)
            continue
        try:
            price = float(c)
        except (TypeError, ValueError):
            ratios.append(None)
            prices.append(None)
            continue
        prices.append(price)
        if d is None:
            ratios.append(None)
            continue
        base = bench.get(str(d))
        if base is None:
            ratios.append(None)
            continue
        ratios.append(price / base)

    valid_idx = [i for i, value in enumerate(ratios) if value is not None]
    raw_valid = [ratios[i] for i in valid_idx]
    first_valid = raw_valid[0] if raw_valid else None
    if normalize and first_valid not in (None, 0.0):
        line = [None if value is None else value / first_valid for value in ratios]
    else:
        line = list(ratios)

    blue_dot_indexes = []
    if valid_idx:
        rs_new_high = _rolling_at_new_high(raw_valid, lookback)
        # 股价新高按完整个股序列算，再对齐到有基准的日期（外部
        # rolling_at_new_high(price).reindex(frame.index) 的顺序）。
        price_new_high_all = []
        for i, value in enumerate(prices):
            if value is None:
                price_new_high_all.append(False)
                continue
            start = max(0, i - lookback + 1)
            window = [prices[j] for j in range(start, i + 1) if prices[j] is not None]
            price_new_high_all.append(value >= max(window) - _NEW_HIGH_EPS)
        blue_dot_indexes = [
            valid_idx[j] for j in range(len(valid_idx))
            if rs_new_high[j] and not price_new_high_all[valid_idx[j]]
        ]
    return {"line": line, "blue_dot_indexes": blue_dot_indexes}
