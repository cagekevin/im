"""时间的唯一 owner：时区偏移、当前时刻、"差几天"。

为什么必须只有一份（2026-12-04 审计第 6 条）：
`scan.py`、`events.py`、`executor.py` 原来各写一份美东偏移（按月粗判 DST），
`events._days_between` / `executor._days` / `scan.age_days` 是三个"差几天"。
改夏令时边界要改三处，漏一处就得到一个错的时间戳——而且不报错。

规矩：
- 任何模块要"现在几点""差几天""这个字符串什么时候"，只能从这里取。
- 这里不许 import 项目里任何其他模块（叶子层）。
- 解析失败返回 None，不猜 0。
"""
import datetime


def et_offset_hours(month):
    """美东时区偏移。3–11 月夏令时 -4，其余 -5。

    只按月份粗判，够日线用。分钟级边界要等交易日历（架构 3.15）精确处理。
    """
    return -4 if 3 <= month <= 11 else -5


def now_iso():
    """当前美东时刻，ISO8601 带偏移。"""
    utc = datetime.datetime.now(datetime.timezone.utc)
    offset = et_offset_hours(utc.month)
    return utc.astimezone(
        datetime.timezone(datetime.timedelta(hours=offset))).isoformat()


def today():
    """当前美东日期 YYYY-MM-DD。"""
    return now_iso()[:10]


def parse(ts):
    """ISO8601 → datetime。解析不了返回 None，不猜。"""
    try:
        return datetime.datetime.fromisoformat(ts)
    except (TypeError, ValueError):
        return None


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


def age_days(ts, observed_at):
    """ts 距 observed_at 的自然日数（向下取整）。算不出返回 None。

    这是"事实"：多旧是数出来的。多旧算过期由 L3 按参数决定。
    """
    sec = _diff_seconds(parse(ts), parse(observed_at))
    if sec is None:
        return None
    return int(sec // 86400)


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
