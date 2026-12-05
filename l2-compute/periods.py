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
CD_WARMUP_BARS = 150

# 预留系数：给极端行情（连续单向无交叉）、数据缺口、公式微调留余量。
CD_RESERVE = 1.5


def cd_bars_to_feed(window):
    """算 CD 要喂多少根 Bar = (预热 + 窗口) × 预留。

    **预热只有一个值**，不按周期分。参数是"窗口要取多少根"，
    因为要在结果末尾能取到完整的窗口。

    两个概念要分清：
      预热 150 根   —— 公式要的，所有周期一样
      窗口 N 根     —— 调用方要的，按"5 个交易日"换算（日 5 / 30m 65）
    喂的总数 = (预热 + 窗口) × 预留

    **不能只喂窗口**：只喂 5 根给 MACD 类公式，算出来和全历史完全不同
    （实测 PLmain 全历史 19 次 CD，只喂最后 5 根算出 0 次）。

    **也不必喂全历史**：150 根之后结果已和全历史一致，多读是浪费。
    """
    return max(window, int((CD_WARMUP_BARS + window) * CD_RESERVE))


def bars_per_5_days(name):
    """该级别 "5 个交易日" 是多少根。

    PRD 2.4 定死：周 1 / 日 5 / 4h 10 / 2h 20 / 30m 65。

    ⚠️ 不能用"6.5 小时 ÷ 周期分钟数"去推（2026-12-05 修）：
    按分钟推，4h 一天只有 1.6 根 → 5 天 8 根；但**实测 Futu 每天给 2 根**
    （4h 的切分不严格对齐 9:30–16:00，盘前盘后和跨日边界都算）。
    2h 同理：分钟推 3.25 根/天 → 16 根，实测每天 4 根 → 5 天 20 根。

    实测（2026-12-05，l1-base/data/kline 真实数据）：
        30m 每天 13 根 · 2h 每天 4 根 · 4h 每天 2 根 · 60m 每天 7 根

    所以这里用**实测根数 × 5**，不用分钟数推。分钟数只用来认名字
    （`minutes()` 仍然是"这个名字是几分钟"的唯一来源）。
    """
    # 实测每个交易日几根（Futu REST 实际返回的根数）
    per_day = {
        "weekly": None,      # 周线不按天
        "daily": 1,
        "4h": 2,
        "2h": 4,
        "60m": 7,
        "30m": 13,
    }
    if name == "weekly":
        return 1
    n = per_day.get(name)
    if n is None:
        # 未知周期：退回按分钟估算，但要能被看见（不静默给个看似合理的数）
        m = minutes(name)
        return max(1, int(5 * 6.5 * 60 // m))
    return n * 5
