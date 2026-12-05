"""多周期共振：**并列计数，不是层级过滤。**

口径（2026-12-05 用户定，覆盖 PRD 5.5 原文）：
    PRD 原来写"大级别过滤，从上往下连续命中，断了就停"。
    用户改成：**多个周期同时出信号 = 信号更强，只看共振。**

    所以算法是并列计数：
        共振级 = 有几个周期在各自窗口内出过同方向 CD
    不是"从 weekly 起算连续命中几层"。

为什么并列更合理：
    层级过滤下，weekly 没 CD 就永远 0 级——但日线+4h+2h 同时抄底显然比
    只有日线抄底强。**强度来自"多少个周期在说同一件事"，不是"从多大级别开始说"。**

窗口口径（沿用 PRD 5.6 定死的换算）：
    每个周期看自己"5 个交易日"的根数：周 1 / 日 5 / 4h 10 / 2h 20 / 30m 65。
    不是"同一根 Bar"——不同周期一天根数不同，同一天里 30m 有 13 根、日线只有 1 根，
    要求"同一时刻"等于要求它们精确对齐，那永远对不上。

方向分开：抄底链只跟抄底链共振，卖出链只跟卖出链共振（PRD 5.6 口径）。

这个模块只算数，不判断。共振级要不要影响开仓，是 L3 的事。
"""
import periods

# 参与共振的周期，从大到小（只影响展示顺序，不影响计数）
DEFAULT_LEVELS = ("weekly", "daily", "4h", "2h", "30m")

# 方向 → CD 信号类型
_KIND = {"buy": "cd_buy", "sell": "cd_sell"}


def _window_hit(signals, level, kind, bars):
    """该周期最近 `bars` 根里，有没有出过 `kind` 信号。

    signals 只带 asOf，没有序号，所以用"最近 N 个信号时间戳"判断不可靠。
    正确做法是调用方传 `hits_by_level`（每个周期最近 N 根内是否命中）。
    这里退化成"有任意一条该 kind 的信号"——调用方必须先用窗口过滤。
    """
    for s in signals:
        if s.get("level") == level and s.get("kind") == kind:
            return True
    return False


def level_hit(level, kind, signals_in_window):
    """单周期是否命中。

    signals_in_window 必须是**已经按窗口过滤过**的信号列表
    （只保留该周期最近 bars_per_5_days(level) 根内的）。
    窗口过滤由调用方做，因为只有它知道 Bar 序列。
    """
    return any(s.get("kind") == kind for s in signals_in_window)


def count(signals_by_level, direction="buy", levels=DEFAULT_LEVELS):
    """并列计数：有几个周期在窗口内出过同方向 CD。

    参数：
        signals_by_level  {"weekly": [...], "daily": [...], ...}
                          每个列表里的信号**必须已经按各自窗口过滤过**
        direction         "buy" | "sell"
        levels            参与统计的周期（顺序只影响展示）

    返回：
        (level_count, chain)
          level_count  int    命中的周期数（0 = 一个都没有）
          chain        list   [{"level": "weekly", "hit": True}, ...]
                              给人看"哪几个周期在共振"，不是"断在哪"
    """
    kind = _KIND.get(direction)
    if kind is None:
        raise ValueError("direction 只能是 buy / sell，收到 %r" % (direction,))

    chain = []
    n = 0
    for lv in levels:
        sigs = signals_by_level.get(lv) or []
        hit = level_hit(lv, kind, sigs)
        chain.append({"level": lv, "hit": hit})
        if hit:
            n += 1
    return n, chain


def text(n, chain):
    """给人看的共振描述。算不出就说算不出，不编。"""
    if n is None:
        return "共振级算不出"
    if n == 0:
        return "无共振"
    hit_levels = [c["level"] for c in chain if c["hit"]]
    return "共振 %d 级（%s）" % (n, " + ".join(hit_levels))
