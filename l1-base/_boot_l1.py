"""L1 根目录启动入口。各数据源在自身目录加载本地依赖。"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))


def setup():
    if _HERE not in sys.path:
        sys.path.insert(0, _HERE)
    return [_HERE]


setup()
