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
