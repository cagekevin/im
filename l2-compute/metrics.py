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
  2. 这里登记：名字 → (说明, 是否需要全历史)
  3. `scan.optional_metrics()` 里加 `if "名字" in on: out["名字"] = ...`
  三处都做了才算"可用"。

## 怎么开

改 `ENABLED`，或用环境变量 `L2_METRICS`（逗号分隔）：

    L2_METRICS=chg20,chg60 python ...

## 关掉之后事实表里是什么

字段**不写进这一行**（不是写 null）：

    字段不存在 = 指标关着，本来就没算
    字段是 null = 算了但算不出（数据不够）

两者语义不同：前者打开开关重算，后者要补数据。
"""
import os

# 所有 L2 **真能算**的可选指标：名字 → (说明, 是否需要全历史)
#
# 每一项都必须在 scan.optional_metrics() 里有对应实现。
# 不是"想加就加"——加了没实现，开关就是在骗人。
ALL = {
    # 用 indicators.return_over_n()
    "chg20":         ("20 日涨跌 %", False),
    "chg60":         ("60 日涨跌 %", False),
    # 用 indicators.distance_from_high()
    "distHigh":      ("距 250 日高点 %", False),
    # 用 indicators.price_percentile()
    "pct250":        ("自身 250 日价格分位 0-100", False),
    # 就地算（梯子上沿已知，不需要额外公式）
    "distBlueUpper": ("收盘距蓝梯上沿 %", False),
}

# 默认开启。
# 2026-12-05：全开——这 5 个是交易线当前都在用的，成本也低。
ENABLED = {"chg20", "chg60", "distHigh", "pct250", "distBlueUpper"}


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


def needs_full_history():
    """开启的指标里，有没有需要全历史的。

    需要全历史 → 回填时必须读全部 Bar；否则可以只读窗口。
    目前全是 False（都是窗口类指标）。
    """
    return any(ALL[m][1] for m in enabled())
