"""多周期共振：把各周期的 CD 事实组合成一个数。

**这是计算，不是判断。**

它只做一件事：数有几个周期在窗口内出过同方向 CD。
- 不说"该不该开仓"（那是 L3）
- 不说"该不该排序"（那是 L3）
- 不读配置、不读意图

## 口径（2026-12-05 用户定）

**并列计数**：有几个周期出过同方向 CD，共振级就是几。

不是"从大级别起算连续命中几层"——那样 weekly 没 CD 就永远 0 级，
但日线+4h+2h 同时抄底显然比只有日线抄底强。

## 窗口

**5 个交易日**，时间跨度固定，根数按周期换算：
周 1 / 日 5 / 4h 10 / 2h 20 / 30m 65。

CD 平均 65 根才出现一次（实测日线），只看最后一根会漏掉 92% 的情况。

## 输入

调用方传"每个周期最近 N 根的 cdBuy 布尔值"，这里只数。
不读 K 线、不算公式——那些是 scan 的事，已经算完存下来了。
"""
import periods

# 参与共振的周期，从大到小（只影响展示顺序，不影响计数）
DEFAULT_LEVELS = ("weekly", "daily", "4h", "2h", "30m")


def count(hits_by_level, levels=DEFAULT_LEVELS):
    """并列计数：有几个周期命中。

    参数：
        hits_by_level  {"weekly": True/False, "daily": True/False, ...}
                       调用方负责按各自窗口算出"这个周期最近 N 根里有没有 CD"
        levels         参与统计的周期（顺序只影响展示）

    返回：
        (n, chain)
          n      int    命中的周期数
          chain  list   [{"level": "weekly", "hit": True}, ...]
    """
    chain = []
    n = 0
    for lv in levels:
        hit = bool(hits_by_level.get(lv))
        chain.append({"level": lv, "hit": hit})
        if hit:
            n += 1
    return n, chain


def text(n, chain):
    """给人看的描述。算不出就说算不出，不编。"""
    if n is None:
        return "共振级算不出"
    if n == 0:
        return "无共振"
    hit_levels = [c["level"] for c in chain if c["hit"]]
    return "共振 %d 级（%s）" % (n, " + ".join(hit_levels))
