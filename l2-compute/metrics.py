"""指标开关：**L2 要不要算某个指标。**

## 这个开关管什么

**管"算不算"，不管"存不存"。**

关掉 = L2 不调用公式、不产生这个值、不写进事实表。
打开 = L2 算它、写进事实表。

**不是"算了再筛掉"** —— 那是浪费计算。

## 只登记 L2 真能算的

`ALL` 里的每一项，都必须在 `scan.optional_metrics()` 里有对应的计算。
**没实现的指标不许登记**——登记了就是撒谎：开关说"开启"，
L2 却什么也不算，而读的人以为值在表里。

加新指标的步骤：
  1. `indicators.py` 实现公式（公式 owner）
  2. 这里登记：名字 → (说明, min_bars)——`len(closes) >= min_bars` 才算
  3. `scan.optional_metrics()` 里加 `if "名字" in on: out["名字"] = ...`
  三处都做了才算"可用"。

## 怎么开

改 `ENABLED`，或用环境变量 `L2_METRICS`（逗号分隔）：

    L2_METRICS=chg20,chg60 python ...

## 事实表里的三态（2026-12-12 重构，见 PLAN-25）

    字段有值     = 算得出，前提齐备
    字段不存在   = 不该算：前提不足（len < min_bars）或指标关着
    null         = 算错了：前提够但公式给出 None——不许静默，登记异常

**旧口径"字段是 null = 算了但算不出（数据不够）"已废弃**：
数据不够属于"不该算"，根本不写字段，不写 null。null 只留给异常。
用户原则：要么算对、要么算错，不许拿"算不出"当偷懒的筐。
"""
import os

# 所有 L2 **真能算**的可选指标：名字 → (说明, min_bars)
#
# min_bars = 公式真实需要的最少根数，按 indicators.py 的实现定：
#   return_over_n(n) 要 n+1 根（今收 + n 日前收）
#   price_percentile(n) 要 n 根
#   distance_from_high 数据不足时用现有全部算（公式口径），至少 2 根
#   distBlueUpper 就地算，1 根即可
#   条件形态（ema50_retest / gap_fade）：前提根数够后，命中才写字段，未命中字段不存在
# 每一项都必须在 scan.optional_metrics() 里有对应实现。
ALL = {
    "chg20":         ("20 日涨跌 %", 21),
    "chg60":         ("60 日涨跌 %", 61),
    "distHigh":      ("距 250 日高点 %", 2),
    "pct250":        ("自身 250 日价格分位 0-100", 250),
    "distBlueUpper": ("距参考沿 %（站上=上沿，其余=下沿；正=在沿上方）", 1),
    # 筛选器原先在请求里现算的逐 Bar 字段（PLAN-40 I3），字段名与 scanner_fields.column 对齐
    "perf_week":             ("5 日涨跌 %", 6),
    "perf_month":            ("21 日涨跌 %", 22),
    "perf_3m":               ("63 日涨跌 %", 64),
    "perf_6m":               ("126 日涨跌 %", 127),
    "ema_10_distance":       ("距 EMA10 %", 10),
    "ema_20_distance":       ("距 EMA20 %", 20),
    "ema_50_distance":       ("距 EMA50 %", 50),
    "se_atr14_pct":          ("ATR14 / close %", 14),
    "week_52_high_distance": ("距 52 周高点 %", 252),
    "week_52_low_distance":  ("距 52 周低点 %", 252),
    "gap_percent":           ("今开较昨收跳空 %", 2),
    "ema50_retest":          ("EMA50 回踩形态命中", 66),
    "ema50_trigger":         ("EMA50 回踩触发价", 66),
    "ema50_pullback_atr":    ("EMA50 回踩幅度（ATR 倍数）", 66),
    "ema50_swing_high":      ("EMA50 回踩摆动高点", 66),
    "ema50_runup_atr":       ("摆动高点距 EMA50（ATR 倍数）", 66),
    "gap_fade":              ("高开低走形态命中（仅日线）", 2),
    "gap_fade_gap_pct":      ("高开低走跳空 %", 2),
    "gap_fade_close_pos":    ("高开低走收盘位置", 2),
}

# 条件形态：前提满足也只在该根命中时写字段，未命中字段不存在。
# 因此"旧表缺字段"检测不能按每根必填来要求它们（否则零命中历史永远被判缺）。
CONDITIONAL = frozenset({
    "ema50_retest", "ema50_trigger", "ema50_pullback_atr",
    "ema50_swing_high", "ema50_runup_atr",
    "gap_fade", "gap_fade_gap_pct", "gap_fade_close_pos",
})


def min_bars(name):
    """该指标需要的最少根数。未登记的名字返回 None（不猜）。"""
    rec = ALL.get(name)
    return rec[1] if rec else None

# 默认开启：交易线/筛选器/个股页当前都读这些字段。
ENABLED = set(ALL)


def enabled():
    """当前开启的指标集合。环境变量 L2_METRICS 优先（逗号分隔）。

    环境变量里出现未登记的名字 → 直接报错，不静默忽略。
    静默忽略意味着"你以为开了，其实没算"——那是最难查的一类问题。
    """
    env = os.environ.get("L2_METRICS")
    if env is not None:
        want = {x.strip() for x in env.split(",") if x.strip()}
        unknown = want - set(ALL)
        if unknown:
            raise ValueError(
                "L2_METRICS 里有 L2 没实现的指标：%s\\n"
                "已实现：%s\\n"
                "（要加新指标，先实现公式再登记，见本文件开头）"
                % (", ".join(sorted(unknown)), ", ".join(sorted(ALL))))
        return want
    return set(ENABLED)


