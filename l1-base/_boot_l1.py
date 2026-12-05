"""L1 的唯一 sys.path 设置点。

L1 是最底层：**它不认识任何上层**。
所以这里只加 L1 自己的子目录（各数据源适配器），
不加 l2-processing、不加 l3-analysis。

于是 L1 里 `import scan` / `import trading_system` 都是 ModuleNotFoundError——
L1 不可能依赖上层，这是结构保证。

为什么 L1 之前没有这个文件：它的脚本大多是"独立跑一次"的
（node kline.mjs / python fetch.py），没人 import 它们。
但只要有一个 L1 模块被上层 import（`l1_out`），它就需要和别层一样的约束。
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, ".."))


def setup():
    """只加 L1 自己的目录。**不加任何上层。**"""
    dirs = [
        _HERE,                                            # l1_out.py
        os.path.join(_HERE, "datasources"),               # fetch / yahoo / tencent
        os.path.join(_HERE, "futu-rest"),                 # adapter
        os.path.join(_HERE, "futu-opend"),                # futu_common
        os.path.join(_HERE, "sec-edgar"),                 # adapter
    ]
    for d in dirs:
        if os.path.isdir(d) and d not in sys.path:
            sys.path.insert(0, d)
    return dirs


setup()
