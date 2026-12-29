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


def price_metric(facts, metric):
    """从本地日线事实计算指定价格指标，历史不足时返回 None。"""
    if not facts:
        return None
    closes = [f.get("close") for f in facts]
    if any(v is None or v <= 0 for v in closes):
        return None
    kind, size = metric
    if kind == "return":
        return return_over_n(closes, size)
    if kind == "ema_distance":
        if len(closes) < size:
            return None
        return (closes[-1] / ema(closes, size)[-1] - 1) * 100
    if kind == "atr_pct":
        highs = [f.get("high") for f in facts]
        lows = [f.get("low") for f in facts]
        if any(v is None for v in highs + lows):
            return None
        values = atr(highs, lows, closes, size)
        return values[-1] / closes[-1] * 100 if values else None
    if kind in ("high_distance", "low_distance"):
        if len(facts) < size:
            return None
        key = "high" if kind == "high_distance" else "low"
        values = [f.get(key) for f in facts[-size:]]
        if any(v is None or v <= 0 for v in values):
            return None
        if kind == "high_distance":
            return (1 - closes[-1] / max(values)) * 100
        return (closes[-1] / min(values) - 1) * 100
    if kind == "gap_pct":
        opening = facts[-1].get("open")
        return ((opening / closes[-2] - 1) * 100
                if len(closes) >= 2 and opening is not None else None)
    raise ValueError("未知价格指标 %s" % (kind,))


def ema50_retest(facts, x_atr=1.0, pullback_atr=1.0, ema_n=50, atr_n=14,
                 window=20):
    """摆动高点回踩形态（筛选器派生列）：趋势健康 → 涨够 → 从高点回落 → 待突破。

    不使用"上穿 EMA50"事件（一次性、牛市集中爆发后长期失效）。EMA50 只做
    **趋势背景**：现价在 EMA50 上方 = 趋势没坏；回踩从摆动高点量，与 EMA50 距离无关。

    输入 facts = 一段按时间升序的 Fact dict（含 high/low/close）。
    输出 dict：{hit, trigger, pullbackAtr, swingHigh, runupAtr}；算不出返回全 None。
    判定（全在最新一根上，无窗口歧义）：
    - 趋势背景：现价 close[-1] > EMA50[-1]
    - 摆动高点 = 最近 window 根的最高 high
    - 涨够：摆动高点距 EMA50 ≥ x_atr×ATR（证明涨上去过，不是横盘）
    - 回踩：现价从摆动高点回落 ≥ pullback_atr×ATR
    - trigger = 最新根 high（突破它即买点）
    纯函数，不读盘、不下买卖结论。公式只用本文件的 ema()/atr()。
    """
    none = {"hit": None, "trigger": None, "pullbackAtr": None,
            "swingHigh": None, "runupAtr": None}
    need = ema_n + atr_n + 2
    if not facts or len(facts) < need:
        return none
    try:
        highs = [float(f["high"]) for f in facts]
        lows = [float(f["low"]) for f in facts]
        closes = [float(f["close"]) for f in facts]
    except (KeyError, TypeError, ValueError):
        return none
    e = ema(closes, ema_n)
    a = atr(highs, lows, closes, atr_n)
    if a is None:
        return none
    d2 = len(facts) - 1
    e2, a2 = e[d2], a[d2]
    if e2 is None or e2 <= 0 or a2 is None or a2 <= 0:
        return none
    cur = closes[d2]
    if cur <= e2:                              # 趋势背景：现价在 EMA50 上方
        return none
    swing = max(highs[max(0, d2 - window + 1):d2 + 1])   # 最近 window 根摆动高点
    runup = (swing - e2) / a2
    if runup < x_atr:                          # 涨够，排除横盘
        return none
    pullback = (swing - cur) / a2
    if pullback < pullback_atr:                # 回踩够
        return none
    return {"hit": True, "trigger": highs[d2], "pullbackAtr": pullback,
            "swingHigh": swing, "runupAtr": runup}


def gap_fade(facts, close_pos=0.4):
    """高开低走形态（筛选器派生列，仅日线）：今日高开 + 收盘落在当日区间下部。

    输入 facts = 一段按时间升序的 Fact dict（含 open/high/low/close）。
    输出 dict：{hit, gapPct, closePos}；算不出返回全 None。
    - 高开：今日 open > 昨日 close
    - 收盘位置：(close-low)/(high-low) < close_pos（默认 0.4 = 贴当日低点收，用户 C 档）
    比 backtest.py 的 CLOSE_POS=0.6 更严；本函数只出事实，不下结论。
    """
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
    if h <= l or pc <= 0:
        return none
    if o <= pc:                              # 必须高开
        return none
    pos = (c - l) / (h - l)
    if pos >= close_pos:                     # 收盘位置不够低
        return none
    return {"hit": True, "gapPct": (o / pc - 1) * 100, "closePos": pos}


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
