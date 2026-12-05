"""L2 的唯一 sys.path 设置点。L2 内部所有模块第一行 import 它。

L2 是**共享层**：交易线和复盘线都读它，但它不认识任何一方。
所以它的 sys.path 里只有：

    l2-compute/   自己（scan / indicators / l2_out / paths / periods）
    l1-base/         L1 的总输出口

**不加 l3-analysis/**，也不加任何一条线的目录。
于是 L2 里 `import trading_system` 和 `import review_system` 都是
ModuleNotFoundError——判断权不可能下沉到 L2，这是结构保证。
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, ".."))


def setup():
    dirs = [
        _HERE,                              # L2 自己
        os.path.join(_ROOT, "common"),      # 与层无关的工具（filelock / appendlog）
        os.path.join(_ROOT, "l1-base"),     # L1 总输出口
    ]
    for d in dirs:
        if d not in sys.path:
            sys.path.insert(0, d)
    return dirs


setup()
