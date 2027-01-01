"""缠论指标 L2 适配器：**本仓调用缠论引擎的唯一入口**（PLAN-31 §3）。

- 算法本体原样在 `chanlun_core.py`（来源 chanlun-pro-replica commit a0f49c0，不改口径）。
- 结构 → 图表数据的转换原样在 `chanlun_chart.py`（原仓库自己的 `cl_data_to_tv_chart`，
  函数体一行不改）；本文件**不再重写任何分组/文字/开关判断**，结构计算只做两件事：
  1. 输入桥梁：图上 bars（ts/o/h/l/c）→ 引擎要求的行（date/open/high/low/close/volume）；
  2. 输出裁剪：丢掉原函数顺带返回的 t/c/o/h/l/v（OHLC 只认 payload 里那份 bars，不重复），
     只保留 9 类结构。
- 指定区间与假设收盘路径的 MACD 力度复用引擎，独立于上述结构输出。
- 图上叠加的 EMA50 线（`ema50_series`）只调 `indicators.ema`，不是缠论结构、不进 9 类键。
- 输入就是 `read_model.stock()` 图上那份 `bars` 对象本身；`date` = bar 序号（0..n-1）。
  `fun.datetime_to_int` 因此是恒等，原函数输出里的 time 直接就是 bar 下标。
- `volume` 在 `chanlun_core.py` 里只存进 CK.a 和同时间去重（不参与任何结构判定），固定传 0.0。
- 纯函数、不读盘、不缓存（派生量是查询不是字段，CONVENTIONS §5.1）。
"""
import os
from math import isfinite
from types import SimpleNamespace

_HERE = os.path.dirname(os.path.abspath(__file__))
import _boot_l2  # noqa: E402,F401  sys.path 只在这里设一次

import chanlun_core
import chanlun_chart
import indicators  # noqa: E402  复用 L2 公式（EMA 唯一 owner）

# 本仓载荷只留结构；t/c/o/h/l/v 与 bars 重复，丢掉。
_STRUCT_KEYS = ("fxs", "bis", "xds", "zsds",
                "bi_zss", "xd_zss", "zsd_zss", "bcs", "mmds")


class _Rows(object):
    """引擎 `process_klines` 只用到 `df.iterrows()`，不需要引入 pandas 做输入。"""

    def __init__(self, rows):
        self._rows = rows

    def iterrows(self):
        for i, row in enumerate(self._rows):
            yield i, row


def inputs(bars, replay=False):
    # 字段名就是图上 bars 的形状（ts/o/h/l/c），在这里取同一份对象，不要求 L3 再拼一份。
    rows = []
    for i, b in enumerate(bars):
        for k in ("o", "h", "l", "c"):
            if b.get(k) is None:
                raise ValueError("第 %d 根 bar 缺 %s，缠论算不出" % (i, k))
        rows.append({
            "date": i,
            "open": float(b["o"]),
            "high": float(b["h"]),
            "low": float(b["l"]),
            "close": float(b["c"]),
            "volume": 0.0,
        })
    if replay:
        import pandas as pd
        return pd.DataFrame(rows)
    return _Rows(rows)




def _macd_series(cd, n):
    """同一次引擎计算出的 MACD 序列（TA-Lib 12/26/9，柱 = 2×(DIF−DEA)），与 bars 等长。

    引擎按最近 min(n, 500+慢线) 根收盘算，短于 n 时前面补 None 对齐 bar 下标；
    预热期 NaN → None（不填 0，不造值）。
    """
    idx = cd.get_idx()["macd"]
    series = {}
    for key in ("dif", "dea", "hist"):
        arr = [round(float(v), 4) if isfinite(v) else None for v in idx[key]]
        if len(arr) < n:
            arr = [None] * (n - len(arr)) + arr
        series[key] = arr[-n:] if n else []
    return series


def compute_with_zs(bars, config):
    """同一次 process_klines 出 (9 类结构, 活跃中枢明细, MACD 序列)，避免建两次 CL 对象。

    交给 `read_model.stock()` 用：结构进 indicators.chanlun，中枢明细挂 zsDetail，
    MACD 进 indicators.macd（副图）。三份同源同一次计算，不另跑第二次 MACD。
    """
    if not bars:
        return {}, None, {"dif": [], "dea": [], "hist": []}
    cd = new_engine(config)
    cd.process_klines(inputs(bars))
    out = chanlun_chart.cl_data_to_tv_chart(cd, dict(config), to_frequency=None)
    struct = {k: out[k] for k in _STRUCT_KEYS if k in out} if out is not None else {}
    return struct, zs_detail_from_cl(cd), _macd_series(cd, len(bars))


def compute(bars, config):
    """bars → 缠论 9 类结构（形状 = 原仓库 `cl_data_to_tv_chart` 的 9 个键，time=bar 下标）。

    bars：图上 `read_model.stock()` 的 `bars` 同一份（元素字段 ts/o/h/l/c）。
    config：config/chanlun.json 的完整 dict（算法键 + 显示键）。
    引擎/转换异常原样向上抛，由 L3 接住成 `{"error": ...}`，这里不吞。
    """
    struct, _, _ = compute_with_zs(bars, config)
    return struct


def ema50_series(bars):
    """图上跟缠论一起开关的 EMA50 叠加线：收盘价 EMA(50)，逐根对齐 bars（4 位小数，与 MACD 同）。

    只是展示叠加线，不是缠论结构，不进 compute() 的 9 类键；公式只走 indicators.ema。
    """
    return [round(v, 4) for v in indicators.ema([float(b["c"]) for b in bars], 50)]


def new_engine(config):
    return chanlun_core.CL(config=dict(config))


def macd_segment_strength(closes, ranges, config):
    """用引擎口径计算指定下标区间的力度，闭区间，保留原精度。"""
    if not closes:
        return [None for _ in ranges]
    engine = new_engine(config)
    engine.src_klines = [{"c": float(close)} for close in closes]
    engine.process_idx()
    macd = engine.get_idx()["macd"]
    offset = len(closes) - len(macd["dif"])
    result = []
    for start, end in ranges:
        first, last = start - offset, end - offset
        if not 0 <= first <= last < len(macd["dif"]) or not isfinite(macd["dif"][first]):
            result.append(None)
            continue
        strength = chanlun_core.query_macd_ld(
            engine, SimpleNamespace(k_index=first), SimpleNamespace(k_index=last))
        for key in ("dif", "dea"):
            strength[key]["change_per_bar"] = (
                (macd[key][last] - macd[key][first]) / (last - first) if last > first else None)
        result.append(strength)
    return result


def _r2(v):
    import math
    x = float(v)
    return round(x, 2) if math.isfinite(x) else None


def _zg_lock(z):
    """活跃中枢 ZG 的锁定状态与续涨封顶（只由历史笔端点算术，零预测）。

    引擎 create_zs 默认 zs_cd_three：ZG = min(H1,H2,H3)，H1/H2/H3 为 ZS.lines[1..3]
    三笔的 zs_high。第 3 笔未完成且 H3 < min(H1,H2) 时，ZG 是半静态、会随续涨上移，
    封顶在 min(H1,H2)；否则 ZG 已锁死，zg_cap 取当前 zg（无上移空间）。
    返回 (zg_locked, zg_cap)；构成笔不足返回 (None, None)。
    """
    lines = getattr(z, "lines", None) or []
    if len(lines) < 4:
        return None, None
    h1, h2, h3 = lines[1].zs_high, lines[2].zs_high, lines[3].zs_high
    # 自校验：前三笔高点下限必须等于引擎 ZG，否则索引未对齐、不造值
    if abs(min(h1, h2, h3) - z.zg) > 0.01:
        return None, None
    cap = min(h1, h2)
    locked = bool(lines[3].is_done()) or h3 >= cap
    return locked, _r2(z.zg if locked else cap)


def _zd_lock(z):
    """活跃中枢 ZD 的锁定状态与续跌封底（与 _zg_lock 对称，纯历史笔端点算术，零预测）。

    引擎 create_zs 默认 zs_cd_three：ZD = max(L1,L2,L3)，L1/L2/L3 为 ZS.lines[1..3]
    三笔的 zs_low。第 3 笔未完成且 L3 > max(L1,L2) 时，ZD 是半静态、会随续跌下移，
    封底在 max(L1,L2)；否则 ZD 已锁死，zd_cap 取当前 zd（无下移空间）。
    返回 (zd_locked, zd_cap)；构成笔不足或索引未对齐返回 (None, None)。
    """
    lines = getattr(z, "lines", None) or []
    if len(lines) < 4:
        return None, None
    l1, l2, l3 = lines[1].zs_low, lines[2].zs_low, lines[3].zs_low
    # 自校验：前三笔低点上限必须等于引擎 ZD，否则索引未对齐、不造值
    if abs(max(l1, l2, l3) - z.zd) > 0.01:
        return None, None
    cap = max(l1, l2)
    locked = bool(lines[3].is_done()) or l3 <= cap
    return locked, _r2(z.zd if locked else cap)


def zs_detail_from_cl(cd):
    """CL 对象最后一个活跃笔中枢的明细（ZD/ZG/lines/锁死态/done），不逐根回放。

    锁死态复用唯一 _zg_lock/_zd_lock；无中枢返回 None。供推荐操作周期用。
    """
    zss = cd.get_bi_zss("zs_type_bz") or []
    if not zss:
        return None
    z = zss[-1]
    zg_locked, _ = _zg_lock(z)
    zd_locked, _ = _zd_lock(z)
    return {
        "zd": _r2(z.zd), "zg": _r2(z.zg),
        "lines": len(z.lines), "done": bool(z.done),
        "zg_locked": zg_locked, "zd_locked": zd_locked,
    }
