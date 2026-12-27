"""缠论指标 L2 适配器：**本仓调用缠论引擎的唯一入口**（PLAN-31 §3）。

- 算法本体原样在 `chanlun_core.py`（来源 chanlun-pro-replica commit a0f49c0，不改口径）。
- 结构 → 图表数据的转换原样在 `chanlun_chart.py`（原仓库自己的 `cl_data_to_tv_chart`，
  函数体一行不改）；本文件**不再重写任何分组/文字/开关判断**，只做两件绕不开的事：
  1. 输入桥梁：图上 bars（ts/o/h/l/c）→ 引擎要求的行（date/open/high/low/close/volume）；
  2. 输出裁剪：丢掉原函数顺带返回的 t/c/o/h/l/v（OHLC 只认 payload 里那份 bars，不重复），
     只保留 9 类结构。
- 输入就是 `read_model.stock()` 图上那份 `bars` 对象本身；`date` = bar 序号（0..n-1）。
  `fun.datetime_to_int` 因此是恒等，原函数输出里的 time 直接就是 bar 下标。
- `volume` 在 `chanlun_core.py` 里只存进 CK.a 和同时间去重（不参与任何结构判定），固定传 0.0。
- 纯函数、不读盘、不缓存（派生量是查询不是字段，CONVENTIONS §5.1）。
"""
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
import _boot_l2  # noqa: E402,F401  sys.path 只在这里设一次

import chanlun_core
import chanlun_chart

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


def inputs(bars):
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
    return _Rows(rows)


# 兼容旧调用名（本仓内部原有脚本/测试用过 _inputs）
_inputs = inputs


def compute_with_zs(bars, config):
    """同一次 process_klines 出 (9 类结构, 活跃中枢明细)，避免建两次 CL 对象。

    交给 `read_model.stock()` 用：结构进 indicators.chanlun，中枢明细挂 zsDetail。
    中枢明细（ZD/ZG/lines/锁死态）的判据归 chanlun_screen.zs_detail_from_cl，这里只桥接。
    """
    if not bars:
        return {}, None
    import chanlun_screen  # 延迟导入，避免模块加载期循环（chanlun_screen 顶部 import chanlun）
    cd = chanlun_core.CL(config=dict(config))
    cd.process_klines(_inputs(bars))
    out = chanlun_chart.cl_data_to_tv_chart(cd, dict(config), to_frequency=None)
    struct = {k: out[k] for k in _STRUCT_KEYS if k in out} if out is not None else {}
    return struct, chanlun_screen.zs_detail_from_cl(cd)


def compute(bars, config):
    """bars → 缠论 9 类结构（形状 = 原仓库 `cl_data_to_tv_chart` 的 9 个键，time=bar 下标）。

    bars：图上 `read_model.stock()` 的 `bars` 同一份（元素字段 ts/o/h/l/c）。
    config：config/chanlun.json 的完整 dict（算法键 + 显示键）。
    引擎/转换异常原样向上抛，由 L3 接住成 `{"error": ...}`，这里不吞。
    """
    struct, _ = compute_with_zs(bars, config)
    return struct
