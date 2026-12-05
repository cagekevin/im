"""交易线的唯一 sys.path 设置点。**本线所有模块的第一行 import 都是它。**

为什么必须收成一处（2026-12-05）：
之前 18 个文件各自 `sys.path.insert(...)`，加起来 40 多次。那意味着
**每个文件都能把任意目录塞进 import 搜索路径**——于是"import 复盘线"
不是不可能，只是没人这么写。用户的话："应该让结构上不可能，而不是加一堆闸。"

现在结构性保证：
  sys.path 里只加**本线自己的目录** + L1 + L2。
  **不加 `l3-analysis/`**（父目录）。
  于是 `import review_system` 会直接 ModuleNotFoundError——
  不是被检查拦住，是它真的不在搜索路径里。

三条线各自独立：
    l1_base          抓数（谁都能读，它不认识任何人）
    l2_processing    算数（谁都能读，它不认识任何人）
    trading_system   判定（只看得见 L1 + L2 + 自己）
    review_system    复盘（只看得见 L1 + L2 + 自己）
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))       # trading_system/
_ROOT = os.path.abspath(os.path.join(_HERE, "..", ".."))  # 项目根


def setup():
    """把本线需要的路径加进 sys.path。只加自己的，不加父目录。"""
    dirs = [
        _HERE,                                   # trading_system：decide / executor / paths_l3
        os.path.join(_HERE, "ledger"),           # 账本：events / writer / money / concepts
        os.path.join(_HERE, "server"),           # 呈现：app / read_model / snapshot_page
        os.path.join(_ROOT, "common"),        # 与层无关的工具（filelock / appendlog）
        os.path.join(_ROOT, "l2-compute"),    # L2：l1_out / l2_in / l2_out / scan / indicators
    ]
    for d in dirs:
        if d not in sys.path:
            sys.path.insert(0, d)
    return dirs


# 被 import 时自动生效，模块里只要 `import _bootstrap` 一行
setup()
