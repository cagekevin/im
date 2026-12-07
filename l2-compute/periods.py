"""周期名的语法：多少分钟、中文叫什么、谁更长。

**这里只回答"名字是什么意思"，不回答另外两个问题：**

| 问题 | 归谁 |
|---|---|
| "4h 是多少分钟、中文叫什么" | **这里**（周期名的语法） |
| "磁盘上到底有哪些周期" | `l2_in.kline_levels()`（探测，L1 的能力） |
| "这一轮要算哪些周期" | L3 的意图（配置） |

为什么单独一个文件（2026-12-05）：
原来 `LEVELS = ("weekly","daily","4h","2h","30m")` 和 `LEVEL_CN` 都硬编码在
`constants.py` 里——那等于 L2 替 L1 声明"我有什么"。而磁盘上 weekly 是空的、
2h/4h 各 1 只。一处写死，四处替 L1 撒谎。

把"名字的语法"和"有没有数据"拆开之后：
- 加一个 60m 目录 → 探测得到，代码不用改
- 删掉 weekly 目录 → 探测得到 0，如实报缺
"""
# **周期名的可能集合**（语法层）。
#
# 它回答"这个名字认得出来吗"，**不回答"有没有数据"**。
# 有数据 = `l2_in.kline_levels()` 探测；要哪些 = L3 的意图。
#
# 加一个周期名（比如 15m），如果名字符合 `<数字>m` / `<数字>h` 的语法，
# 直接进这里即可，不用改别的；只有 weekly/daily 这种单词形式需要单独列。
#
# **加一个默认周期要同时改两处**（分层边界的必然代价）：
#   1. `l1-base/futu-rest/lib/periods.mjs` —— L1 声明"数据源能抓这个"（ktype）
#   2. 这里 —— L2 声明"我认识这个"
# 不需要再改 `bars_per_day`：它从时段推导，新周期自动有值。
KNOWN = ("weekly", "daily", "4h", "2h", "60m", "30m")

import math


def minutes(name):
    """周期名 → 分钟数。认不出就抛错，**不猜一个默认值**。

    weekly / daily 是特例（一周 5 个交易日，但作为"周期长度"按自然周算；
    日线的收盘判定另有规则，不在这里）。
    """
    if name == "weekly":
        return 7 * 24 * 60
    if name == "daily":
        return 24 * 60
    if name.endswith("m") and name[:-1].isdigit():
        return int(name[:-1])
    if name.endswith("h") and name[:-1].isdigit():
        return int(name[:-1]) * 60
    raise ValueError("认不出周期名：%r（期望 weekly / daily / 4h / 30m 这种）" % name)


def cn(name):
    """周期名 → 中文名。认不出就原样返回（它不是校验口，是翻译口）。"""
    if name == "weekly":
        return "周线"
    if name == "daily":
        return "日线"
    if name.endswith("m") and name[:-1].isdigit():
        return "%s分钟" % name[:-1]
    if name.endswith("h") and name[:-1].isdigit():
        return "%s小时" % name[:-1]
    return name


def order(names):
    """按周期从长到短排序。

    顺序有意义：多级别共振要从大级别往下逐级看，断一层就停。
    这个顺序来自周期长度本身，不是谁规定的。
    """
    return sorted(names, key=minutes, reverse=True)


# **美股股票的常规交易时段（美东）。这是 US_EQUITY 的，不是所有品种的。**
#
# 加期货时在这里按品种类型分，别在这两个常量上打补丁——期货收盘不是 16:00，
# 而且有夜盘。那时候 `bars_per_day()` 要按品种类型取不同的 span。
US_EQUITY_OPEN_MIN = 9 * 60 + 30      # 09:30
US_EQUITY_CLOSE_MIN = 16 * 60         # 16:00，日线收盘
INTRADAY_FIRST_CLOSE_MIN = 10 * 60    # 10:00，盘中周期最早的一根收盘


def close_minutes(name):
    """这个周期的 bar **可能**在哪些分钟收盘（美东，返回 "HH:MM" 列表）。

    **是超集，不是精确值。** 盘中周期（30m / 60m / 2h / 4h）的长度都是 30 分钟的
    整数倍，开盘在 09:30 或 10:00，所以收盘必然落在 :00 或 :30 —— 但具体落在哪个，
    取决于富途怎么切（60m 从 09:30 起算收在 :30，从 10:00 起算收在 :00）。

    **为什么给超集不给精确值**：精确值要读事实表。设置页为了显示一行提示去读盘
    不值得 —— 提示说"可能"就够；真要拦的那天再说。
    """
    if name in ("daily", "weekly"):
        return ("16:00",)
    if not ((name.endswith("m") and name[:-1].isdigit())
            or (name.endswith("h") and name[:-1].isdigit())):
        raise ValueError("认不出周期名：%r" % name)
    out = []
    t = INTRADAY_FIRST_CLOSE_MIN
    while t <= US_EQUITY_CLOSE_MIN:
        out.append("%02d:%02d" % (t // 60, t % 60))
        t += 30
    return tuple(out)


# CD 公式的预热根数：**一个常数，所有周期相同。**
#
# 为什么与周期无关：预热是**公式**的属性，不是周期的属性。
# CD 里面有三层"越往前越依赖历史"的东西：
#   1. EMA(12) / EMA(26) / EMA(D,9) —— 递归，越长越接近全历史值
#   2. _barslast：距上次 MACD 交叉的根数，需要前面出现过交叉才有可比对象
#   3. _ref_dyn 三层回溯：CC3 = ref(ref(CC1, MM1p1), MM1p1)
# 这三件事**不随周期名变化**——日线的 150 根和 30m 的 150 根，
# 对公式来说是同样多的"历史样本"。
#
# 实测方法（2026-12-05，123 只日线标的）：
#   对每个候选根数 N，比较"只喂最后 N 根"与"喂全历史"的 CD 结果。
#   喂 100 根：1 只不一致（US.MSTR）
#   喂 150 根：0 只不一致  ← 取这个
#   喂 200/250/300 根：同样 0 只不一致（再长没有收益）

# 预留系数：给极端行情（连续单向无交叉）、数据缺口、公式微调留余量。


def bars_per_day(name):
    """该周期**每个交易日**几根。**推导，不查表。**

    唯一的输入是交易时段（`US_EQUITY_*`）和周期长度（`minutes()`），
    两者都是"名字/品种"的事实，不需要再存一份"每天几根"。

    为什么是 `ceil` 而不是 `floor`（2026-12-07 修）：
    旧的硬编码表用实测值（30m 13 / 60m 7 / 2h 4 / 4h 2），
    而 `ceil(390/分钟)` 算出来的和实测**完全一致**：
        30m 13 · 60m 7 · 2h 4 · 4h 2
    当初那条"不能用分钟推"的注释，是因为用了 floor（4h → 1 根）才出错。
    4h 跨了午间和收盘边界，最后一根不满 240 分钟也算一根 —— 这正是 ceil。

    周线不按天，返回 None；日线一天一根。
    """
    if name == "weekly":
        return None
    if name == "daily":
        return 1
    m = minutes(name)
    span = US_EQUITY_CLOSE_MIN - US_EQUITY_OPEN_MIN
    return max(1, math.ceil(span / m))


def bars_per_5_days(name):
    """该级别 "5 个交易日" 是多少根。**推导，不查表。**

    PRD 2.4 定死：周 1 / 日 5 / 4h 10 / 2h 20 / 30m 65。
    这些值都能从 `bars_per_day() × 5` 算出来，所以不再存一份表。

    旧的实现存了一张 `per_day` 表，和 `SESSION_CLOSE_MIN` 是同一个事实的
    两个版本——改一个不改另一个就静默分叉。**已经分叉了**：
    `bars_per_5_days("60m")` 走表得 35，`bars_per_5_days("1h")` 走估算得 32，
    而 60m 和 1h 是同一种周期。

    **抓数硬上限 370（AGENTS）**：窗口不可能比手上的数据更长。
    比如 5m 的 5 个交易日是 390 根，实际只抓 370 根，窗口就是 370。
    """
    if name == "weekly":
        return 1
    n = bars_per_day(name)
    # **抓数硬上限 370**：窗口不可能比手上的数据更长。
    return min(n * 5, 370)
