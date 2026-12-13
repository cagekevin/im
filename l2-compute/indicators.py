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
  注：通达信里的 EMA40/EMA50 用户确认无用，不实现。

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


def cd_signals(closes, highs, lows):
    """CD 指标（通达信原公式实现）。

    抄底 ▲（buy）：MACD 底背离 + 价格新低，确认后首次加速下跌的当根。
    卖出 ▼（sell）：MACD 顶背离 + 价格新高，确认后首次加速上涨的当根。

    用户确认的底层性质：
      抄底只出现在下跌段，卖出只出现在上涨段。SPY 长期上涨 → 抄底 0 次是对的。

    返回 dict，buy / sell 是与输入等长的布尔序列。
    """
    n = len(closes)
    if n < 30:
        return {"buy": [False] * n, "sell": [False] * n}

    D = [a - b for a, b in zip(ema(closes, 12), ema(closes, 26))]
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
    """N 日涨跌(%) = (今收 / N 日前收 - 1) × 100。历史不够返回 None。"""
    if len(closes) <= n:
        return None
    prev = closes[-n - 1]
    return (closes[-1] / prev - 1) * 100 if prev else None


def distance_from_high(closes, n=250):
    """距 N 日高点(%) = (今收 / N 日最高 - 1) × 100（负数 = 低于高点）。"""
    if len(closes) < 2:
        return None
    hi = max(closes[-n:])
    return (closes[-1] / hi - 1) * 100 if hi else None


def price_percentile(closes, n=250):
    """自身 N 日价格分位(0-100) = N 天里低于今收的天数 / N × 100。

    ⚠️ 这是「自己跟自己的过去比」，不是「跟别的标的比」。
    低波动标的的自身分位天然偏低，不能跨标的比较。
    """
    if len(closes) < n:
        return None
    w = closes[-n:]
    return sum(1 for x in w if x < w[-1]) / len(w) * 100


def fib_levels(highs, lows, closes, n=14, mult=5, lookback=250):
    """5ATR 反转认段，取最近波段算斐波那契回撤位与扩展位。

    ATR = TR 的 n 根滚动均值。逐 bar 跟踪极值，从极值反向走满 mult×ATR
    记一个转折点，未确认的当前极值也计入。从后往前取最近的低→高段；
    现价跌破该段起点则改取最后的高→低段；都取不到则退回窗口低高。
    0 为段终点、1 为段起点，各档位 = 终点 − r × (终点 − 起点)。

    返回 levels / extension / golden 及两端价格与下标；算不出返回 None。
    """
    size = len(closes)
    if size != len(highs) or size != len(lows) or size == 0:
        return None

    tr = [max(highs[i] - lows[i],
              abs(highs[i] - closes[i - 1]),
              abs(lows[i] - closes[i - 1])) if i else highs[i] - lows[i]
          for i in range(size)]
    atr = [sum(tr[:i + 1]) / (i + 1) if i < n else sum(tr[i - n + 1:i + 1]) / n
           for i in range(size)]

    first = max(0, size - lookback)
    j = min(5, size - 1)
    direction = 1 if closes[first + j] >= closes[first] else -1
    ch, ch_i = highs[first], first
    cl, cl_i = lows[first], first
    pivots = []
    for i in range(first, size):
        threshold = mult * atr[i] if atr[i] > 0 else 0
        if direction == 1:
            if highs[i] >= ch:
                ch, ch_i = highs[i], i
            elif threshold > 0 and lows[i] <= ch - threshold:
                pivots.append((1, ch_i, ch))
                direction, cl, cl_i = -1, lows[i], i
        else:
            if lows[i] <= cl:
                cl, cl_i = lows[i], i
            elif threshold > 0 and highs[i] >= cl + threshold:
                pivots.append((-1, cl_i, cl))
                direction, ch, ch_i = 1, highs[i], i
    pivots.append((1, ch_i, ch) if direction == 1 else (-1, cl_i, cl))

    up = None
    for i in range(len(pivots) - 1, 0, -1):
        k2, i2, p2 = pivots[i]
        k1, i1, p1 = pivots[i - 1]
        if k1 == -1 and k2 == 1 and p2 > p1:
            up = (i1, p1, i2, p2)
            break

    last = None
    if len(pivots) >= 2:
        k1, i1, p1 = pivots[-2]
        k2, i2, p2 = pivots[-1]
        if k1 == -1 and k2 == 1 and p2 > p1:
            last = (i1, p1, i2, p2)
        elif k1 == 1 and k2 == -1 and p1 > p2:
            last = (i1, p1, i2, p2)

    if up and closes[-1] < up[1] and last and pivots[-2][0] == 1:
        start_idx, start, end_idx, end = last
    elif up:
        start_idx, start, end_idx, end = up
    elif last:
        start_idx, start, end_idx, end = last
    else:
        lo_i = min(range(first, size), key=lambda i: lows[i])
        hi_i = max(range(lo_i, size), key=lambda i: highs[i])
        start_idx, start, end_idx, end = lo_i, lows[lo_i], hi_i, highs[hi_i]

    span = end - start
    levels = {"%.3f" % r: end - r * span
              for r in (0, 0.236, 0.382, 0.5, 0.618, 0.786)}
    extension = {"%.3f" % r: end - r * span for r in (1.272, 1.618)}
    g1, g2 = end - 0.618 * span, end - 0.65 * span
    return {
        "start": start, "end": end,
        "start_idx": start_idx, "end_idx": end_idx,
        "levels": levels,
        "extension": extension,
        "golden": [min(g1, g2), max(g1, g2)],
    }
