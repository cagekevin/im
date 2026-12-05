"""复盘线的唯一 sys.path 设置点。**本线所有模块的第一行 import 都是它。**

和交易线的 `_bootstrap.py` 一模一样，只是加的是自己这条线的目录。
**不加 `l3-analysis/`**，所以 `import trading_system` 会 ModuleNotFoundError。

两条线互相不可见，这是结构保证，不是检查保证。
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, "..", ".."))


def setup():
    dirs = [
        _HERE,                                   # review_system：run_request / process / report
        os.path.join(_ROOT, "l2-processing"),    # L2
        os.path.join(_ROOT, "l1-base"),          # L1
    ]
    for d in dirs:
        if d not in sys.path:
            sys.path.insert(0, d)
    return dirs


setup()
