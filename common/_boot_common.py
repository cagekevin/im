"""common 的 sys.path 设置点。

common 是**叶子**：它不认识任何层。
所以它的 sys.path 里只有自己。

于是 common 里 `import scan` / `import decide` 都是 ModuleNotFoundError——
工具不可能依赖业务。
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))


def setup():
    if _HERE not in sys.path:
        sys.path.insert(0, _HERE)
    return [_HERE]


setup()
