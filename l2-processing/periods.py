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
KNOWN = ("weekly", "daily", "4h", "2h", "60m", "30m")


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


def bars_per_5_days(name):
    """该级别 "5 个交易日" 是多少根。

    PRD 2.4：周 1 / 日 5 / 4h 10 / 2h 20 / 30m 65。
    这是"5 天"这个窗口在各级别上的换算——公式的一部分，属于 L2。
    """
    m = minutes(name)
    trading_day_minutes = 6.5 * 60      # 常规时段 9:30–16:00
    if name == "weekly":
        return 1
    if name == "daily":
        return 5
    return max(1, int(5 * trading_day_minutes // m))
