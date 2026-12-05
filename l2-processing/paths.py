"""项目根与路径显示口径。**这是唯一一份，全系统共用。**

为什么留这么小的一个文件（2026-12-05）：
它原来叫"全系统唯一路径入口"，装着 L1/L2/L3 三层的路径——那等于 L2 知道
账本放哪、意图放哪。用户定下"每层一个总输入/总输出"后，三层的路径各自归位：

    L1 抓到什么、在哪   →  l1-base/l1_out.py
    L2 读到什么         →  l2-processing/l2_in.py
    L2 产物放哪、怎么读 →  l2-processing/l2_out.py
    交易线 L3 的路径    →  l3-analysis/trading-system/paths_l3.py
    复盘线 L3 的路径    →  l3-analysis/review-system/paths_review.py

本文件只剩两样**与层无关**的东西：

1. `ROOT` —— 项目根。各层的总口都要它来算自己的绝对路径。
2. `rel()` —— 路径的**显示口径**：跨盘退回绝对路径、分隔符统一 "/"。
   这是"给人看/给前端用"的格式约定，不属于任何一层。

为什么 `rel()` 必须只有一份：
之前 `l2_out.py` 和 `paths_l3.py` 各抄了一遍。三份逐字相同的实现，
改一处漏两处只是时间问题——而且路径格式一旦不一致，前端拼 URL、
日志比对、跨平台 diff 会同时出问题。
"""
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def rel(path):
    """项目内相对路径，统一正斜杠；跨盘（隔离目录）时返回绝对路径。

    `os.path.relpath` 在 Windows 上跨盘符直接抛 ValueError——
    测试把路径指到 C: 临时目录、项目在 D: 时，页面生成就崩了。
    路径是给人看/给前端用的标识，不是文件句柄，所以：
      ① 跨盘时退回绝对路径（总比崩掉好，而且绝对路径本身也是有信息量的）
      ② 分隔符统一成 "/"（否则同一份代码在两个平台产出不同的 JSON）

    不许在别处再写裸 os.path.relpath(..., ROOT)，也不许复制这个函数。
    """
    try:
        out = os.path.relpath(path, ROOT)
    except ValueError:
        out = os.path.abspath(path)
    return out.replace(os.sep, "/")
