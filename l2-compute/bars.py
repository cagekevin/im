"""Bar 的读取：从 L1 拿原始 K 线，转成统一的 Bar 序列。

**这个文件不计算任何指标。** 它只做"把磁盘上的 JSON 变成 Bar 列表"。

为什么要单独拆出来（2026-12-05）：
`scan.py` 原来同时管"读 K 线"和"算指标"两件事，585 行。
读是 IO，算是纯函数——混在一起时，改一个公式要翻过一个几百行的文件，
而且"哪里在碰磁盘"说不清楚。

现在：
    bars.py   ← 读（IO）
    scan.py   ← 算（纯函数）

公式调用点仍然只有 scan.py 一处。
"""
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
import _boot_l2  # noqa: E402,F401  sys.path 只在这里设一次

import l2_in
import periods
import timeutil

def bar_as_of(bar, level):
    """把 Futu 的 time_key（UTC 毫秒）转成"美东 ISO8601 带偏移"。

    ⚠️ 实测：日线的 time_key 是**当天 00:00 ET 的日期标记**，不是收盘时刻
    （12-03 那根的 time_key 落在 2026-12-03T00:00-05:00，不是 12-04）。
    所以日线要按收盘时刻修正为 16:00。
    分钟级的 time_key 语义待阶段 6 验证，暂直接使用。
    """
    ms = bar.get("time_key")
    if not ms:
        return None
    import datetime
    utc = datetime.datetime.fromtimestamp(ms / 1000.0, datetime.timezone.utc)
    et = utc.astimezone(timeutil.et_tz())

    # 收盘时刻的规整：日线/周线的 time_key 是"日期标记"，不是收盘时刻。
    # 这是**抓数时的元数据口径**（L1 的事），不是可配置的策略，
    # 所以按周期名的语义判断，不读配置文件、也不做成可选项。
    if level in ("daily", "weekly"):
        et = et.replace(hour=16, minute=0, second=0, microsecond=0)

    return et.isoformat()


# ---------------------------------------------------------------------------
# 读取
# ---------------------------------------------------------------------------

def load_bars(symbol, level, drop_unclosed=True):
    """读该标的该周期的 bars。

    drop_unclosed: 丢掉还没收完的 Bar（盘中插针不算，PLAN-40 I2）。
      · 日线/分钟线：收盘时刻晚于抓取时刻或当前时刻 → 未收盘；
      · 周线：按保守规则「本周五 16:00 ET 收完」，未到之前整根不进最终事实表。
        不引入交易所日历：假日周最多晚一天入库，不会把进行中的周线写成过去事实。
    返回 (bars, gap_reason)：bars 为空时 gap_reason 说明原因，不许静默返回空。
    """
    # 一律经 l2_in 读 L1。L2 不拼 L1 的路径——那是 L1 自己的事（l1_out）。
    raw = l2_in.kline_doc(symbol, level)

    if raw is None:
        return [], "no_file"

    bars = raw.get("bars") or []
    if not bars:
        return [], "empty"

    # 统一成只有我们需要的小字段，避免把 pe_ratio 之类的噪音带进 L2
    now = timeutil.now_iso()
    # 抓取时刻。判断"这根 Bar 抓的时候收没收盘"必须用它，不能用当前时刻。
    fetched_at = timeutil.parse(raw.get("fetched_at"))
    now_dt = timeutil.parse(now)
    cutoff = min((d for d in (fetched_at, now_dt) if d is not None), default=None)
    out = []
    for b in normalize_bars(bars, level):
        ts_dt = timeutil.parse(b["ts"])
        if drop_unclosed:
            if fetched_at and ts_dt and ts_dt > fetched_at:
                continue
            if ts_dt and now_dt and ts_dt > now_dt:
                continue
            # 周线 time_key 是本周的日期标记（周一），收盘时刻按该周周五 16:00 ET。
            if level == "weekly" and ts_dt and cutoff and weekly_close(ts_dt) > cutoff:
                continue
        out.append(b)

    if not out:
        return [], "no_closed_bar"

    return out, None


def weekly_close(ts_dt):
    """某根周线 Bar 所在周的收盘时刻：该周周五 16:00 ET（保守规则，无交易日历）。"""
    import datetime
    et = ts_dt.astimezone(timeutil.et_tz())
    monday = et - datetime.timedelta(days=et.weekday())
    friday = monday + datetime.timedelta(days=4)
    return friday.replace(hour=16, minute=0, second=0, microsecond=0)


# ---------------------------------------------------------------------------
# 计算（纯函数）
# ---------------------------------------------------------------------------

def normalize_bars(raw_bars, level):
    """源行映射为计算 Bar，时间口径与磁盘读取一致。"""
    out = []
    for b in raw_bars:
        ts = bar_as_of(b, level)
        if ts is not None:
            out.append({"ts": ts, **{k: b.get(k) for k in ("open", "high", "low", "close")}})
    return out


def chart_bars(rows, *, time_key):
    """计算 Bar 或 Fact 行投影为图表输入。"""
    return [{"ts": r[time_key], "o": r["open"], "h": r["high"],
             "l": r["low"], "c": r["close"]} for r in rows]
