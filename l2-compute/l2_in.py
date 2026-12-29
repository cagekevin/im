"""L2 总输入口：**L2 读到的所有东西都从这里进。**

为什么要有它（2026-12-05）：
以前 L2 的 `scan.py` 直接 `paths.l1_kline()` 拼路径、直接 `json.load`，
`process.py` 还自己去读 `symbols.json`。结果是：
  - L1 换个目录，要改 L2 好几处；
  - L2 顺手就 read 了 L3 的意图（清单），判断权悄悄下沉。

现在定死：**L2 只通过本文件读外部世界。**
  - 读 L1：调 `l1_out`（L1 的总输出口），不自己拼路径。
  - 读 L2 自己的历史产物：调 `l2_out`。
  - **读不到 L3 的任何东西。** L3 的意图由 L3 转成参数传进来。

这个文件只读，不写。写归 `l2_out`。
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
import _boot_l2  # noqa: E402,F401  sys.path 只在这里设一次

import l1_out


def kline_doc(symbol, level):
    """一只票一个周期的原始 K 线文档（L1 富 JSON 原样）。

    返回 None 表示 L1 没有这只票这个周期——调用方必须报缺口，不许静默跳过。
    """
    return l1_out.read(symbol, level)


def kline_levels():
    """L1 实际有哪些周期（探测事实，不是配置）。"""
    return l1_out.levels()


def kline_symbols(level):
    """L1 在某个周期磁盘上有哪些标的。"""
    return l1_out.symbols(level)


def kline_exists(symbol, level):
    """L1 有没有这只票这个周期。"""
    return l1_out.exists(symbol, level)


def adapter_dir(name):
    """L1 某个数据源适配器的目录。L3 要跑 L1 脚本时用它，不自己拼 l1-base/。"""
    return l1_out.adapter_dir(name)


def market_health_doc():
    """L1 落盘的外部大盘健康快照（最新一期）。没有返回 None。"""
    return l1_out.latest_market_health()


def rs_doc():
    """L1 落盘的外部全市场 RS 快照（最新一期）。没有返回 None。"""
    return l1_out.latest_rs()


def kline_path(symbol, level):
    """给页面/日志显示用的路径。**不要拿它去 open**——用 `kline_doc`。"""
    return l1_out.kline_path(symbol, level)


def rs_snapshots(count):
    """最近 count 个已落盘 RS 交易日，按日期升序。"""
    return [doc for date in l1_out.rs_dates()[-count:]
            for doc in [l1_out.rs_snapshot(date)] if doc]


def market_breadth_doc():
    """外部市场广度最新快照。"""
    return l1_out.latest_breadth()
