"""时间的唯一 owner：时区偏移、当前时刻、"差几天"。

为什么必须只有一份（2026-12-04 审计第 6 条）：
`scan.py`、`events.py`、`executor.py` 原来各写一份美东偏移（按月粗判 DST），
`events._days_between` / `executor._days` 原来是两份"差几天"。
改夏令时边界要改三处，漏一处就得到一个错的时间戳——而且不报错。

规矩：
- 任何模块要"现在几点""差几天""这个字符串什么时候"，只能从这里取。
- 这里不许 import 项目里任何其他模块（叶子层）。
- 解析失败返回 None，不猜 0。
"""
import datetime
from zoneinfo import ZoneInfo

# 美东时区。**用系统时区库，不按月猜。**
#
# 原来写的是 `3–11 月 -4，其余 -5`——那不是规则，是近似：
# 2026-03-05 实际是 -5，那套算法给的是 -4，差 1 小时。夏令时切换日前后各错一条边，
# 而这个错误会顺着 bar 的 asOf 流进 5 日窗口和信号有效期。
# 时区规则是公开的（美国国会定的），tzdata 就是它的实现，没有理由自己再写一份。
_ET = ZoneInfo("America/New_York")


def et_tz():
    """美东时区对象。任何"UTC → 美东"的换算都从这里取。"""
    return _ET


def now_iso():
    """当前美东时刻，ISO8601 带偏移。"""
    return datetime.datetime.now(datetime.timezone.utc).astimezone(_ET).isoformat()


def today():
    """当前美东日期 YYYY-MM-DD。"""
    return now_iso()[:10]


def parse(ts):
    """ISO8601 → 带时区 datetime。解析不了 / 不带时区返回 None，不猜。

    收口说明（2026-12-12）：原来 bars.py 的 `_parse_ts` 与这里各写一份，
    但 `_parse_ts` 多了两件这里没有的事：Z 后缀转 +00:00、拒绝 naive 时间。
    那份的注释记了真实 bug：L1 的 `fetched_at` 是 `...Z`（UTC），
    bar 的 `asOf` 是 `-05:00`（美东），字符串直接比大小会错。
    所以这里补齐那两件事，让所有解析走同一处（只加严，不降级）。
    """
    if not ts:
        return None
    try:
        dt = datetime.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except (TypeError, ValueError, AttributeError):
        return None
    if dt.tzinfo is None:
        return None
    return dt


def _diff_seconds(a, b):
    """两个 datetime 的秒数差。任一为 None 或时区不一致（naive vs aware）返回 None。

    老事件里 date 是纯日期（naive），recordedAt 带偏移（aware），
    直接相减会 TypeError——一个时间戳算不出来，不该让整条推导崩掉，
    更不该"猜一个时区补上"。
    """
    if a is None or b is None:
        return None
    try:
        return (b - a).total_seconds()
    except TypeError:
        return None


def days_between(d1, d2):
    """两个日期字符串（YYYY-MM-DD）之间的自然日数。任一端空返回 None。"""
    if not d1 or not d2:
        return None
    try:
        return (datetime.date.fromisoformat(d2[:10])
                - datetime.date.fromisoformat(d1[:10])).days
    except ValueError:
        return None


def lag_min(signal_at, observed_at):
    """信号时刻到观察时刻的分钟数。账本要记这个（晚醒了多久）。

    算不出（缺字段 / 纯日期和带偏移混用）返回 None，不猜。
    """
    sec = _diff_seconds(parse(signal_at), parse(observed_at))
    if sec is None:
        return None
    return int(sec // 60)
