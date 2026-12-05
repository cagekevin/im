"""指标开关：**哪些指标要算进事实表。**

## 为什么要开关

L2 能算的指标很多，但不是每个都随时有用。
算进去就要占存储（每根 Bar 一行，81 只 × 658 行），
不用的话纯属浪费。

**默认全关，按需打开。**

## 怎么开

改 `ENABLED` 里的值，或者用环境变量 `L2_METRICS`（逗号分隔）：

    L2_METRICS=chg20,chg60 python ...

## 关掉之后事实表里是什么

字段**不写进行里**。读的时候 `.get("chg20")` 得到 None
——"这根 Bar 当时没算这个"，如实记录，不填 0。

## 和"预热不足"的区别

- 指标关闭 → 字段不存在（本来就没算）
- 指标开启但数据不够 → 字段是 None（算了但算不出）

两者语义不同，不能混。

## 加新指标

1. 在 `indicators.py` 里实现公式（公式 owner）
2. 在下面 `ALL` 里登记：名字 → (说明, 是否需要全历史)
3. 在 `scan.compute_fact()` 里读开关决定算不算
"""
import os

# 所有可用指标：名字 → (说明, 是否需要全历史)
ALL = {
    # ---- 核心：梯子 / CD / 位置。这些不是"可选指标"，是 Fact 的主体，永远算 ----
    # （不在这里登记，因为它们不可关）

    # ---- 距离类：只用最近 N 根，成本低 ----
    "chg20":         ("20 日涨跌 %", False),
    "chg60":         ("60 日涨跌 %", False),
    "distHigh":      ("距 250 日高点 %", False),
    "pct250":        ("自身 250 日价格分位 0-100", False),
    "distBlueUpper": ("收盘距蓝梯上沿 %", False),

    # ---- 复盘线用的（2026-12-05 暂时关闭，需要时打开）----
    "chg1":          ("当日涨跌 %", False),
    "chg5":          ("5 日涨跌 %", False),
    "ma200Chg5":     ("200 日均线的 5 日变化率 %", False),
    "priceZ200":     ("价格相对 200 日均线的 Z 分数", False),
    "retOver20Std":  ("当日收益率相对 20 日收益率标准差的倍数", False),
    # 历史分位类：需要全历史分布，成本高
    "ma200SlopeZ":   ("200 日均线斜率历史 Z 分数", True),
    "ma200SlopePct": ("200 日均线斜率历史分位", True),
    "retHistStd":    ("当日收益率相对历史中位波动率的倍数", True),
    "volHistMult":   ("当前 20 日波动率相对历史中位的倍数", True),
    "ret20HistPct":  ("20 日涨跌历史强度分位", True),
}

# 默认开启哪些。
# 2026-12-05：只开交易线当前真正在用的（事实表已有字段），
# 复盘线那批先关——用户说"暂时用不上"。
ENABLED = {
    "chg20", "chg60", "distHigh", "pct250", "distBlueUpper",
}


def enabled():
    """当前开启的指标集合。环境变量 L2_METRICS 优先（逗号分隔）。"""
    env = os.environ.get("L2_METRICS")
    if env is not None:
        want = {x.strip() for x in env.split(",") if x.strip()}
        unknown = want - set(ALL)
        if unknown:
            raise ValueError(
                "L2_METRICS 里有未登记的指标：%s（合法：%s）"
                % (", ".join(sorted(unknown)), ", ".join(sorted(ALL))))
        return want
    return set(ENABLED)


def needs_full_history():
    """开启的指标里，有没有需要全历史的。

    需要全历史 → 回填时必须读全部 Bar；否则可以只读窗口。
    """
    return any(ALL[m][1] for m in enabled())
