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

def _disk_symbols(level):
    """磁盘上有 K 线文件的标的。由 L1 的探测回答（`l2_in.kline_symbols`）。"""
    return l2_in.kline_symbols(level)


def scope_info(level, codes):
    """对账：**L3 给的清单** vs 磁盘上实际有的文件。

    为什么清单必须由调用方传（2026-12-05 改）：
    这个函数以前自己读 `symbols.json`——那是 L3 的意图。L2 一旦读它，
    就拥有了"该算谁"的判断权：清单里加一只票，L2 的扫描范围就变了。
    而 L2 只该回答"给我这根 Bar，我算出多少"。

    所以这里不读任何配置，只做两件事：磁盘上有什么（事实）、清单要什么（入参），
    然后报差异。要扫谁由 L3 决定，L2 只负责"你点的这些，我这边有没有"。

    返回 (在范围内的标的, 清单外文件, 清单内缺文件)。

    **每个周期都只看磁盘。** L1 抓到哪个周期就有哪个周期，
    没抓就是缺文件，由 L2 报缺口、L3 显示"未接入"——不替 L1 派生。
    """
    disk = _disk_symbols(level)
    disk_set = set(disk)

    in_scope = [c for c in codes if c in disk_set]
    missing_file = [c for c in codes if c not in disk_set]

    code_set = set(codes)
    out_of_scope = [s for s in disk if s not in code_set]
    return in_scope, out_of_scope, missing_file


def load_bars(symbol, level, drop_unclosed=True):
    """读该标的该周期的 bars。

    drop_unclosed: 丢掉最后一根未收盘的（PRD 6.3.1 盘中插针不算）。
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
    # 抓取时刻。判断"这根 Bar 抓的时候收没收盘"必须用它，不能用当前时刻——
    # 见下面 drop_unclosed 的注释。
    fetched_at = timeutil.parse(raw.get("fetched_at"))
    now_dt = timeutil.parse(now)
    out = []
    for b in normalize_bars(bars, level):
        ts_dt = timeutil.parse(b["ts"])
        if drop_unclosed and fetched_at and ts_dt and ts_dt > fetched_at:
            continue
        if drop_unclosed and ts_dt and now_dt and ts_dt > now_dt:
            continue
        out.append(b)

    if not out:
        return [], "no_closed_bar"

    if level == "weekly":
        # 周线的 asOf 用日线兜底（见 clamp_week）。只有周线多读一次日线。
        daily, dgap = load_bars(symbol, "daily", drop_unclosed)
        if not dgap and daily:
            out = clamp_week(out, daily[-1]["ts"])

    return out, None


def clamp_week(weekly, last_closed_day):
    """周线的 `asOf` 不许超过"最后一根已收盘日线"。

    富途的周线 `time_key` 是"这一周的标记"，进行中的周会被标到本周还没到的那天；
    `bar_as_of` 又统一把它设成 16:00 —— 那是一个**未来时刻**，
    会在 5 日窗口和 CD 里提前占位（快照生成未来日期踩过一次同类坑）。

    不猜富途：日线是当天已经抓到的、确定收盘的那根，用它做上限。
    夹到同一天时保留周线的 OHLC（那是本周截至目前的真实走势），只改 `asOf`。
    """
    if not last_closed_day or not weekly:
        return weekly
    merged = {}
    for b in weekly:
        ts = b["ts"] if b["ts"] <= last_closed_day else last_closed_day
        merged[ts] = dict(b, ts=ts)
    return [merged[k] for k in sorted(merged)]


# ---------------------------------------------------------------------------
# 计算（纯函数）
# ---------------------------------------------------------------------------

def symbol_name(symbol, level):
    """标的名称（K 线文件里的元数据）。读不到返回空串——页面显示空白，不编。"""
    doc = l2_in.kline_doc(symbol, level)
    return (doc or {}).get("name") or ""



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
