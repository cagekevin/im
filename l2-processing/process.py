"""L2 数据加工层：只算数，不判断。每个指标名字必须说清算法（ADR-0006）。

指标分两类：

【逐标的指标】每个标的独立算，互不影响
  MA200的5日变化率(%)   = (MA200今 / MA200(5日前) - 1) × 100
  价格相对MA200的Z分数   = (最新价 - MA200) / σ200
  N日涨跌(%)            = (今收 / N日前收 - 1) × 100
  距250日高点(%)        = (今收 / 250日最高 - 1) × 100
  250日价格百分位(0-100) = 250天内低于今收的天数 / 250 × 100
  当日收益率/20日收益率σ = 当日涨跌 / 最近20日日收益率标准差

【横截面指标】必须全池一起算，先有池才有名次
  池内N日涨幅百分位(0-100) = 池内涨幅低于该标的的标的数 / (池内标的数 - 1) × 100
    池 = 本次需求单的全部标的（不含 SKHY/WATS 这类历史不足的）
    100 = 池内最强，0 = 池内最弱
    同一天算，不同日期的涨幅不排名（否则是拿不同日子比）
"""
import sys
import os
import json
import argparse

import paths
import indicators

ROOT = paths.ROOT
# L2 读 L1 的产出（8字段 jsonl），不直接读数据源原始产物（ADR-0001 分层）
L1_OUTPUT = paths.L1_BASE_DATA
# 标的类型来自 L1 查回的注册表（不硬编码、不靠代码前缀猜）
SYMBOL_TYPES = paths.symbol_types()
FIELDS = ["symbol", "name", "value", "unit", "ts", "source", "field", "raw"]


def load_bars(symbol, days):
    """从 L1 的 8 字段产出读 OHLC 序列。这是唯一入口。

    返回 (name, [(ts, open, high, low, close), ...])，按日期排序。
    只保留四字段齐全的 bar——梯子要 high/low，缺一个就算不出。

    days=None 表示取全部历史。需要"历史分位"这类指标的标的必须用全部历史，
    截断会把分位压缩到截断窗口内，不同标的会算出相同值（真实 bug，2026-11-25 出现过）。

    ⚠️ 2026-12-04 改：原来只读 close，梯子上下沿会重合、带宽为零。"""
    path = paths.l1_kline_jsonl()
    if not os.path.exists(path):
        return "", []
    name = symbol
    by_ts = {}
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        r = json.loads(line)
        if r["symbol"] != symbol:
            continue
        if r["field"] in ("open", "high", "low", "close"):
            by_ts.setdefault(r["ts"], {})[r["field"]] = r["value"]
            name = r["name"]
    rows = []
    for ts in sorted(by_ts):
        d = by_ts[ts]
        if all(k in d for k in ("open", "high", "low", "close")):
            rows.append((ts, d["open"], d["high"], d["low"], d["close"]))
    return name, (rows if days is None else rows[-days:])


# ---------- 梯子与 CD：通达信公式（实现唯一来源 indicators.py） ----------

def ladder_values(bars):
    """一次算出四条梯子线的最新值，供多个加工项复用。

    bars = [(ts, o, h, l, c), ...]，返回 dict。
    ADR-0004：梯子只算一份，7 个加工项共用这次计算的结果。
    """
    highs = [r[2] for r in bars]
    lows = [r[3] for r in bars]
    L = indicators.ladder(highs, lows)
    return {
        "blue_upper": L["blue_upper"][-1],
        "blue_lower": L["blue_lower"][-1],
        "yellow_upper": L["yellow_upper"][-1],
        "yellow_lower": L["yellow_lower"][-1],
        "blue_center": (L["blue_upper"][-1] + L["blue_lower"][-1]) / 2,
        "yellow_center": (L["yellow_upper"][-1] + L["yellow_lower"][-1]) / 2,
        "close": bars[-1][4],
    }


def cd_values(bars):
    """一次算出 CD 抄底/卖出信号的最新状态，供两个加工项复用。

    ADR-0004：CD 只算一份。
    """
    closes = [r[4] for r in bars]
    highs = [r[2] for r in bars]
    lows = [r[3] for r in bars]
    r = indicators.cd_signals(closes, highs, lows)
    return {
        "buy": 1.0 if r["buy"][-1] else 0.0,
        "sell": 1.0 if r["sell"][-1] else 0.0,
    }


# ---------- 逐标的指标：名字就是算法 ----------

def moving_average_200_change_5day(bars):
    """MA200的5日变化率(%) = (MA200今 / MA200(5日前) - 1) × 100
    单位：百分比。可跨标的比较（都是相对变化）。"""
    closes = [r[4] for r in bars]
    if len(closes) < 205:
        return None
    ma_now = sum(closes[-200:]) / 200
    ma_5ago = sum(closes[-205:-5]) / 200
    return (ma_now / ma_5ago - 1) * 100 if ma_5ago else None


def price_zscore_against_200day_average(bars):
    """价格相对MA200的Z分数 = (最新价 - MA200) / σ200
    单位：标准差倍数。可跨标的比较。"""
    closes = [r[4] for r in bars]
    if len(closes) < 200:
        return None
    w = closes[-200:]
    ma = sum(w) / 200
    sd = (sum((x - ma) ** 2 for x in w) / 200) ** 0.5
    return (closes[-1] - ma) / sd if sd else None


def return_over_n_days(bars, n):
    """N日涨跌(%) = (今收 / N日前收 - 1) × 100"""
    closes = [r[4] for r in bars]
    if len(closes) <= n:
        return None
    return (closes[-1] / closes[-n - 1] - 1) * 100


def distance_from_250day_high(bars):
    """距250日高点(%) = (今收 / 250日最高 - 1) × 100（负数=低于高点）"""
    closes = [r[4] for r in bars]
    if len(closes) < 2:
        return None
    hi = max(closes[-250:])
    return (closes[-1] / hi - 1) * 100 if hi else None


def own_250day_price_percentile(bars):
    """自身250日价格分位(0-100) = 250天内低于今收的天数 / 250 × 100

    ⚠️ 这是「自己跟自己的过去比」，不是「跟别的标的比」。
    和「池内250日涨幅排名」完全是两个东西，别混：
      - 自身250日价格分位：HYG 区间只宽 4.1%，跌 2.91% 就是 9.6 分位
      - 池内250日涨幅排名：HYG 在池里排第几
    低波动标的的「自身分位」天然偏低，不能跨标的比。
    只输出数字，不做"是否有效"的判断（判断归 L3）。"""
    closes = [r[4] for r in bars]
    if len(closes) < 250:
        return None
    w = closes[-250:]
    return sum(1 for x in w if x < w[-1]) / len(w) * 100


def daily_return_over_20day_std(bars):
    """当日收益率/20日收益率σ = 当日涨跌 / 最近20日日收益率标准差

    分母是「最近20日的σ」，会随当前波动率一起变大。
    同一天的同一个跌幅，分母变大时这个比值会变小。
    2026-11-24 SOXX 当日 -9.0768%：用当前20日σ得 -1.3561，用历史中位σ得 -3.8251。
    两个数都输出，读哪个由 L3 决定。"""
    closes = [r[4] for r in bars]
    if len(closes) < 22:
        return None
    rets = [(closes[i] / closes[i - 1] - 1) for i in range(len(closes) - 20, len(closes))]
    mean = sum(rets) / len(rets)
    sd = (sum((r - mean) ** 2 for r in rets) / len(rets)) ** 0.5
    return ((closes[-1] / closes[-2] - 1) / sd) if sd else None


def _stdev(xs):
    m = sum(xs) / len(xs)
    return (sum((x - m) ** 2 for x in xs) / len(xs)) ** 0.5


def _median(xs):
    s = sorted(xs)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def daily_return_over_historical_std(bars):
    """当日收益率/历史中位20日σ = 当日涨跌 / 历史上所有20日σ的中位数

    和 daily_return_over_20day_std 的区别在分母：这里用「历史中位σ」而不是「当前20日σ」。
    当前波动率膨胀时，当前σ会把冲击除小；历史中位σ不会。
    这是"这次冲击相对常态有多极端"的度量。"""
    closes = [r[4] for r in bars]
    if len(closes) < 260:
        return None
    rets = [(closes[i] / closes[i - 1] - 1) for i in range(1, len(closes))]
    hist = [_stdev(rets[i - 20:i]) for i in range(20, len(rets) + 1)]
    hist = [x for x in hist if x > 0]
    if not hist:
        return None
    base = _median(hist)
    return ((closes[-1] / closes[-2] - 1) / base) if base else None


def current_20day_volatility_multiple(bars):
    """当前20日波动率是历史中位的几倍 = 当前20日σ / 历史20日σ中位数

    1.0 = 当前波动率等于自身历史中位；2.0 = 当前是历史中位的两倍。
    纯比值，不含阈值判断。"""
    closes = [r[4] for r in bars]
    if len(closes) < 260:
        return None
    rets = [(closes[i] / closes[i - 1] - 1) for i in range(1, len(closes))]
    hist = [_stdev(rets[i - 20:i]) for i in range(20, len(rets) + 1)]
    hist = [x for x in hist if x > 0]
    if not hist:
        return None
    cur = _stdev(rets[-20:])
    base = _median(hist)
    return (cur / base) if base else None


def twenty_day_return_historical_strength_percentile(bars):
    """20日涨跌历史强度分位(0-100)：0 = 历史上最惨，100 = 历史上最强

    算法：历史上「20日涨跌比当前更差（更负）」的窗口占比。
        0 = 没有窗口比现在更惨 → 现在是历史上最惨的一天（如 SOXX 0.5556）
      100 = 所有历史窗口都比现在更惨 → 现在是历史上最强的一天（如 VXX 95.97）

    方向：值越低 = 当前20日涨跌在自身历史上越差（0 = 最差）。
    值越高 = 越好（100 = 最好）。字段名里的「强度」指的是涨跌强弱，不是极端程度。

    ⚠️ 曾用名「当前20日涨跌的历史分位」，实现是「涨幅比现在更高的占比」，
    和文档写的「更惨的占比」正好相反（2026-11-25 修）。
    改名 + 改实现，让名字、文档、代码三者一致（ADR-0006）。"""
    closes = [r[4] for r in bars]
    if len(closes) < 280:
        return None
    cur = (closes[-1] / closes[-21] - 1) * 100
    hist = []
    for end in range(20, len(closes)):
        hist.append((closes[end] / closes[end - 20] - 1) * 100)
    if not hist:
        return None
    # 「比现在更惨」= 历史窗口的涨幅比当前更小（更负）
    worse = sum(1 for x in hist if x < cur)
    return worse / len(hist) * 100


def ma200_slope_historical_zscore(bars):
    """200日均线5日变化率相对自身历史的Z分数

    = (当前斜率 - 历史斜率均值) / 历史斜率σ
    输出是标准差倍数，按标的自身历史分布标准化。
    2026-11-24 HYG 斜率 -0.0227，相对自身 535 天历史 z=-2.7563。"""
    closes = [r[4] for r in bars]
    if len(closes) < 260:
        return None
    vals = []
    for i in range(205, len(closes)):
        w = closes[:i + 1]
        ma_now = sum(w[-200:]) / 200
        ma_prev = sum(w[-205:-5]) / 200
        if ma_prev:
            vals.append((ma_now / ma_prev - 1) * 100)
    if len(vals) < 30:
        return None
    cur = vals[-1]
    mu = sum(vals) / len(vals)
    sd = (sum((x - mu) ** 2 for x in vals) / len(vals)) ** 0.5
    return (cur - mu) / sd if sd else None


def ma200_slope_historical_percentile(bars):
    """200日均线5日变化率在自身历史上的分位(0-100)

    = 历史上「斜率比当前更低」的窗口占比。0 = 历史最低，100 = 历史最高。
    0 分位 = 这个斜率是它自己历史上最负的一天。"""
    closes = [r[4] for r in bars]
    if len(closes) < 260:
        return None
    vals = []
    for i in range(205, len(closes)):
        w = closes[:i + 1]
        ma_now = sum(w[-200:]) / 200
        ma_prev = sum(w[-205:-5]) / 200
        if ma_prev:
            vals.append((ma_now / ma_prev - 1) * 100)
    if len(vals) < 30:
        return None
    cur = vals[-1]
    return sum(1 for x in vals if x < cur) / len(vals) * 100


# 注册表：加工项名 → (函数, 输出字段, 需要参数?)
ITEM_REGISTRY = {
    "200日均线的5日变化率": ("moving_average_200_change_5day", "200日均线的5日变化率", None),
    "价格相对200日均线的Z分数": ("price_zscore_against_200day_average", "价格相对200日均线的Z分数", None),
    # 单日涨跌：和 N日涨跌 同一个函数（N=1），不另写一份公式（ADR-0004）
    "当日涨跌": ("return_over_n_days", "当日涨跌百分比", 1),
    "5日涨跌": ("return_over_n_days", "5日涨跌百分比", 5),
    "20日涨跌": ("return_over_n_days", "20日涨跌百分比", 20),
    "60日涨跌": ("return_over_n_days", "60日涨跌百分比", 60),
    "距250日高点": ("distance_from_250day_high", "距250日高点百分比", None),
    # 改名：原名「250日价格百分位」容易被读成"池内排名"，实际是"自己跟自己比"
    "自身250日价格分位": ("own_250day_price_percentile", "自身250日价格分位", None),
    # 保留旧名指向同一个函数（老需求单还能跑），但输出字段用新名
    "250日价格百分位": ("own_250day_price_percentile", "自身250日价格分位", None),
    "当日收益率相对20日收益率标准差的倍数": ("daily_return_over_20day_std", "当日收益率标准差倍数", None),
    # 新增：修正分母膨胀问题
    "当日收益率相对历史中位波动率的倍数": ("daily_return_over_historical_std", "当日收益率相对历史中位波动率倍数", None),
    "当前20日波动率相对历史中位的倍数": ("current_20day_volatility_multiple", "当前20日波动率相对历史中位倍数", None),
    # 历史强度分位：0=自身历史上最差，100=最好
    "20日涨跌历史强度分位": ("twenty_day_return_historical_strength_percentile", "20日涨跌历史强度分位", None),
    # 斜率按自身历史分布标准化（标准差倍数 + 分位）
    "200日均线斜率历史Z分数": ("ma200_slope_historical_zscore", "200日均线斜率历史Z分数", None),
    "200日均线斜率历史分位": ("ma200_slope_historical_percentile", "200日均线斜率历史分位", None),
    # 旧名保留，指向同一函数（老需求单还能跑），输出用新名
    "当前20日涨跌的历史分位": ("twenty_day_return_historical_strength_percentile", "20日涨跌历史强度分位", None),
}

# 梯子与 CD：来自用户提供的通达信公式。
# 这几项不各自算——ladder_values() / cd_values() 各算一次，多个字段共用（ADR-0004）。
# 值形如 ("<shared组名>", "<输出字段>", "<取值键>")，main 里按组名复用。
SHARED_REGISTRY = {
    "蓝梯上沿": ("ladder", "蓝梯上沿", "blue_upper"),
    "蓝梯下沿": ("ladder", "蓝梯下沿", "blue_lower"),
    "黄梯上沿": ("ladder", "黄梯上沿", "yellow_upper"),
    "黄梯下沿": ("ladder", "黄梯下沿", "yellow_lower"),
    "蓝梯中心": ("ladder", "蓝梯中心", "blue_center"),
    "黄梯中心": ("ladder", "黄梯中心", "yellow_center"),
    "CD抄底信号": ("cd", "CD抄底信号", "buy"),
    "CD卖出信号": ("cd", "CD卖出信号", "sell"),
}

# 横截面注册表：加工项名 → (输出字段, 周期N)
# 名字里不带 RPS/RS 这类缩写（ADR-0006 禁止缩写名），把算法直接写出来
CROSS_SECTIONAL_REGISTRY = {
    "池内5日涨幅百分位": ("池内5日涨幅百分位", 5),
    "池内20日涨幅百分位": ("池内20日涨幅百分位", 20),
    "池内60日涨幅百分位": ("池内60日涨幅百分位", 60),
    "池内120日涨幅百分位": ("池内120日涨幅百分位", 120),
    "池内250日涨幅百分位": ("池内250日涨幅百分位", 250),
}

# 广度指标：不是"某个标的排第几"，是"整个池子有多少比例在某个状态"。
# 每个标的值都一样（池级事实），但挂在每个标的上输出，方便按天 diff 和看趋势。
# 名字必须说清算法（ADR-0006），不能用"广度"这种含糊词。
BREADTH_REGISTRY = {
    "池内N日下跌标的占比": 20,
    "池内价格在MA200之上标的占比": None,
    "池内beta中位数": None,          # 相对 SPY，近 250 日
    "池内beta大于1.2标的占比": None,
}


def load_symbol_types():
    """读 L1 查回的标的类型注册表。读不到就返回空——不猜。"""
    if not os.path.exists(SYMBOL_TYPES):
        return {}
    return json.load(open(SYMBOL_TYPES, encoding="utf-8")).get("types", {})


def emit(symbol, name, field, value, ts, req, unit="数值", raw="计算值"):
    rec = {"symbol": symbol, "name": name,
           "value": round(value, 4) if value is not None else None,
           "unit": unit, "ts": ts, "source": "l2_processed",
           "field": field, "raw": raw, "request": req}
    print(json.dumps(rec, ensure_ascii=False))


# ---------- 横截面：全池同一天排名 ----------

def common_as_of(bars_by_symbol):
    """全池共同的最新交易日。不同标的最后一天可能不同（期货有夜盘、新股历史短），
    横截面必须落在同一个日子上，否则是拿不同日期的涨幅互相比。"""
    date_sets = [set(r[0] for r in bars) for bars in bars_by_symbol.values() if bars]
    if not date_sets:
        return None
    return max(set.intersection(*date_sets))


def return_ending_at(bars, as_of, n):
    """从 as_of 往前数第 n 个交易日的涨幅(%)。as_of 不在序列里或历史不足则返回 None。"""
    idx = None
    for i, r in enumerate(bars):
        if r[0] == as_of:
            idx = i
            break
    if idx is None or idx < n:
        return None
    base = bars[idx - n][4]
    if not base:
        return None
    return (bars[idx][1] / base - 1) * 100


def cross_sectional_percentile_rank(values_by_symbol):
    """池内百分位(0-100) = 低于该标的的标的数 / (池内标的数 - 1) × 100
    并列同名次（都按"严格低于"计数）。池内不足 2 个则无意义，返回空。"""
    vals = [(s, v) for s, v in values_by_symbol.items() if v is not None]
    n = len(vals)
    if n < 2:
        return {}, n
    out = {}
    for s, v in vals:
        less = sum(1 for _, x in vals if x < v)
        out[s] = less / (n - 1) * 100
    return out, n


def breadth_down_ratio(bars_by_symbol, as_of, n):
    """池内N日下跌标的占比(%) = N日涨跌为负的标的数 / 能算出N日涨跌的标的数 × 100"""
    rets = {s: return_ending_at(b, as_of, n) for s, b in bars_by_symbol.items()}
    rets = {s: v for s, v in rets.items() if v is not None}
    if not rets:
        return None, 0, 0
    down = sum(1 for v in rets.values() if v < 0)
    return down / len(rets) * 100, down, len(rets)


def breadth_above_ma200_ratio(bars_by_symbol, as_of):
    """池内价格在MA200之上标的占比(%) = 收盘>MA200 的标的数 / 能算MA200的标的数 × 100"""
    above = 0
    total = 0
    for s, b in bars_by_symbol.items():
        idx = None
        for i, r in enumerate(b):
            if r[0] == as_of:
                idx = i
                break
        if idx is None or idx < 199:
            continue
        w = [r[4] for r in b[idx - 199:idx + 1]]
        ma = sum(w) / 200
        total += 1
        if b[idx][4] > ma:
            above += 1
    if not total:
        return None, 0, 0
    return above / total * 100, above, total


# 需要全历史才能算的指标（截断会失真）
NEEDS_FULL_HISTORY = {
    "20日涨跌历史强度分位",
    "当前20日涨跌的历史分位",
    "200日均线斜率历史Z分数",
    "200日均线斜率历史分位",
    "当日收益率相对历史中位波动率的倍数",
    "当前20日波动率相对历史中位的倍数",
}


def _daily_returns(values, n):
    """最近 n 个日收益率"""
    if len(values) <= n:
        return None
    return [(values[i] / values[i - 1] - 1) for i in range(len(values) - n, len(values))]


def symbol_beta_vs_benchmark(bars_by_symbol, symbol, benchmark="US.SPY", n=250):
    """标的相对基准的 beta = cov(标的日收益, 基准日收益) / var(基准日收益)

    用最近 n 个交易日。两个序列必须等长且日期对齐，这里按尾部对齐（同一天数）。"""
    if symbol not in bars_by_symbol or benchmark not in bars_by_symbol:
        return None
    a = _daily_returns([r[4] for r in bars_by_symbol[symbol]], n)
    b = _daily_returns([r[4] for r in bars_by_symbol[benchmark]], n)
    if not a or not b:
        return None
    k = min(len(a), len(b))
    a, b = a[-k:], b[-k:]
    ma = sum(a) / k
    mb = sum(b) / k
    cov = sum((a[i] - ma) * (b[i] - mb) for i in range(k)) / k
    var = sum((b[i] - mb) ** 2 for i in range(k)) / k
    return cov / var if var else None


def pool_beta_median(bars_by_symbol, as_of):
    """池内 beta 中位数（相对 SPY，近250日）。返回 (中位数, 参与数)"""
    vals = []
    for s in bars_by_symbol:
        if s == "US.SPY":
            continue
        b = symbol_beta_vs_benchmark(bars_by_symbol, s)
        if b is not None:
            vals.append(b)
    if not vals:
        return None, 0
    return _median(vals), len(vals)


def pool_beta_above_1_2_ratio(bars_by_symbol, as_of):
    """池内 beta > 1.2 的标的占比(%)。返回 (占比, 个数, 参与数)"""
    vals = []
    for s in bars_by_symbol:
        if s == "US.SPY":
            continue
        b = symbol_beta_vs_benchmark(bars_by_symbol, s)
        if b is not None:
            vals.append(b)
    if not vals:
        return None, 0, 0
    hi = sum(1 for v in vals if v > 1.2)
    return hi / len(vals) * 100, hi, len(vals)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--request", default="manual")
    ap.add_argument("--days", type=int, default=250)
    ap.add_argument("--items", default="")
    ap.add_argument("--symbols", default="")
    args = ap.parse_args()

    if args.symbols:
        syms = [x.strip() for x in args.symbols.split(",") if x.strip()]
    else:
        wl = os.path.join(ROOT, "data", "watchlist", "symbols.json")
        syms = [s["code"] for s in json.load(open(wl, encoding="utf-8"))["symbols"]]

    wanted = [x.strip() for x in args.items.split(",") if x.strip()] if args.items else (
        list(ITEM_REGISTRY.keys()) + list(CROSS_SECTIONAL_REGISTRY.keys()) + list(BREADTH_REGISTRY.keys()))

    per_symbol = [x for x in wanted if x in ITEM_REGISTRY]
    shared = [x for x in wanted if x in SHARED_REGISTRY]
    cross = [x for x in wanted if x in CROSS_SECTIONAL_REGISTRY]
    breadth = [x for x in wanted if x in BREADTH_REGISTRY]
    unknown = [x for x in wanted if x not in ITEM_REGISTRY
               and x not in SHARED_REGISTRY
               and x not in CROSS_SECTIONAL_REGISTRY and x not in BREADTH_REGISTRY]

    print("[L2] 标的数: %d | 逐标的: %d | 共享组(梯子/CD): %d | 横截面: %d | 广度: %d"
          % (len(syms), len(per_symbol), len(shared), len(cross), len(breadth)), file=sys.stderr)
    for u in unknown:
        print("[L2] 未知加工项: %s" % u, file=sys.stderr)

    # 读全部标的的 K线（横截面要全池，先全部读进来）
    max_n = max([CROSS_SECTIONAL_REGISTRY[c][1] for c in cross], default=0)
    if breadth:
        max_n = max(max_n, 250)   # 广度要用 MA200 和 250日窗口
    need_days = max(args.days, max_n + 1)
    # 有需要全历史的指标时，读全部；否则按窗口读
    use_full = any(x in NEEDS_FULL_HISTORY for x in per_symbol)
    bars_by_symbol = {}
    names = {}
    for sym in syms:
        name, bars = load_bars(sym, None if use_full else need_days)
        names[sym] = name
        if not bars:
            print("[L2缺口] %s 无K线数据" % sym, file=sys.stderr)
            continue
        bars_by_symbol[sym] = bars

    # ---- 逐标的指标 ----
    for sym in syms:
        bars = bars_by_symbol.get(sym)
        if not bars:
            continue
        ts = bars[-1][0]
        for item in per_symbol:
            fn_name, out_field, param = ITEM_REGISTRY[item]
            fn = globals()[fn_name]
            val = fn(bars, param) if param is not None else fn(bars)
            if val is None:
                print("[L2缺口] %s %s 算不出（数据不足）" % (sym, out_field), file=sys.stderr)
                continue
            emit(sym, names[sym], out_field, val, ts, args.request)
        # 梯子 / CD：同组只算一次，多个字段共用（ADR-0004）
        if shared:
            cache = {}
            for item in shared:
                group, out_field, key = SHARED_REGISTRY[item]
                if group not in cache:
                    if group == "ladder":
                        cache[group] = ladder_values(bars)
                    elif group == "cd":
                        cache[group] = cd_values(bars)
                val = cache[group].get(key)
                if val is None:
                    print("[L2缺口] %s %s 算不出（数据不足）" % (sym, out_field), file=sys.stderr)
                    continue
                emit(sym, names[sym], out_field, val, ts, args.request)

    # ---- 横截面指标 ----
    if cross:
        # 期货不进横截面池：主连合约会换月，价格序列在换月处不连续，
        # 拿它跟 ETF/股票比涨幅是比两个不同东西（用户 2026-11-25 定：期货跳过）
        types = load_symbol_types()
        excluded_futures = [s for s in bars_by_symbol if types.get(s, {}).get("stock_type") == "FUTURE"]
        for s in excluded_futures:
            del bars_by_symbol[s]
        if excluded_futures:
            print("[L2] 横截面排除期货 %d 个: %s" % (len(excluded_futures), ",".join(sorted(excluded_futures))), file=sys.stderr)

        as_of = common_as_of(bars_by_symbol)
        if as_of is None:
            print("[L2缺口] 横截面指标全部算不出：没有共同交易日", file=sys.stderr)
        else:
            print("[L2] 横截面基准日: %s" % as_of, file=sys.stderr)
            for item in cross:
                out_field, n = CROSS_SECTIONAL_REGISTRY[item]
                rets = {s: return_ending_at(b, as_of, n) for s, b in bars_by_symbol.items()}
                short = [s for s, v in rets.items() if v is None]
                ranks, pool = cross_sectional_percentile_rank(rets)
                if not ranks:
                    print("[L2缺口] %s 算不出：可用标的只有 %d 个" % (out_field, pool), file=sys.stderr)
                    continue
                for s in short:
                    print("[L2缺口] %s %s 历史不足 %d 个交易日，未进池（池内实际 %d 个）"
                          % (s, out_field, n + 1, pool), file=sys.stderr)
                meta = "计算值;池内标的数=%d;基准日=%s" % (pool, as_of)
                for s, v in ranks.items():
                    emit(s, names[s], out_field, v, as_of, args.request,
                         unit="百分位(0-100)", raw=meta)

    # ---- 广度指标（池级事实，每个标的值相同，方便按天 diff）----
    if breadth:
        as_of_b = common_as_of(bars_by_symbol)
        if as_of_b is None:
            print("[L2缺口] 广度指标全部算不出：没有共同交易日", file=sys.stderr)
        else:
            for item in breadth:
                if item == "池内N日下跌标的占比":
                    n = BREADTH_REGISTRY[item]
                    val, down, total = breadth_down_ratio(bars_by_symbol, as_of_b, n)
                    field = "池内%d日下跌标的占比" % n
                    if val is None:
                        print("[L2缺口] %s 算不出：没有可用标的" % field, file=sys.stderr)
                        continue
                    meta = "计算值;%d/%d;基准日=%s" % (down, total, as_of_b)
                    unit = "百分比(0-100)"
                elif item == "池内beta中位数":
                    val, total = pool_beta_median(bars_by_symbol, as_of_b)
                    field = "池内beta中位数"
                    if val is None:
                        print("[L2缺口] %s 算不出：没有可用标的" % field, file=sys.stderr)
                        continue
                    meta = "计算值;基准=US.SPY;近250日;参与=%d;基准日=%s" % (total, as_of_b)
                    unit = "倍数"
                elif item == "池内beta大于1.2标的占比":
                    val, hi, total = pool_beta_above_1_2_ratio(bars_by_symbol, as_of_b)
                    field = "池内beta大于1.2标的占比"
                    if val is None:
                        print("[L2缺口] %s 算不出：没有可用标的" % field, file=sys.stderr)
                        continue
                    meta = "计算值;%d/%d;基准=US.SPY;基准日=%s" % (hi, total, as_of_b)
                    unit = "百分比(0-100)"
                else:
                    val, above, total = breadth_above_ma200_ratio(bars_by_symbol, as_of_b)
                    field = "池内价格在MA200之上标的占比"
                    if val is None:
                        print("[L2缺口] %s 算不出：没有可用标的" % field, file=sys.stderr)
                        continue
                    meta = "计算值;%d/%d;基准日=%s" % (above, total, as_of_b)
                    unit = "百分比(0-100)"
                for s in bars_by_symbol:
                    emit(s, names[s], field, val, as_of_b, args.request,
                         unit=unit, raw=meta)


if __name__ == "__main__":
    main()
