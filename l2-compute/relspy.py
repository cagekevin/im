"""相对SPY指标 L2 适配器：个股 bars + 同周期 SPY bars → 前端图元数据。

公式 owner 是 `indicators.relspy`（个股收盘 / 基准收盘、252 根新高与蓝点，
口径对齐外部 stock-screener，日线与各周期同一套公式）。
本文件只做图上 bars（ts/c）到公式数组的输入桥梁，并把结果整理成
`indicators.relspy` 载荷：
`line` 与个股 bars 等长（缺失日 None），`blueDots` 为蓝点所在 bar 的 ts 点列。
纯函数、不读盘、不缓存；输入为空或无基准时由指标模块不画，不造假线。
"""
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
import _boot_l2  # noqa: E402,F401  sys.path 只在这里设一次

import indicators  # noqa: E402


def compute(bars, benchmark_bars):
    bars = list(bars or [])
    benchmark_bars = list(benchmark_bars or [])
    if not bars:
        return {"line": [], "blueDots": []}
    stock_dates = [b.get("ts") for b in bars]
    stock_closes = [b.get("c") for b in bars]
    bench_dates = [b.get("ts") for b in benchmark_bars]
    bench_closes = [b.get("c") for b in benchmark_bars]
    result = indicators.relspy(stock_dates, stock_closes, bench_dates, bench_closes)
    line = [None if v is None else round(v, 4) for v in result["line"]]
    blue_dots = [bars[i].get("ts") for i in result["blue_dot_indexes"]
                 if 0 <= i < len(bars) and bars[i].get("ts")]
    return {"line": line, "blueDots": blue_dots}
