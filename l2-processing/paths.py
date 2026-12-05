"""L2 的路径出口：**只回答"我的产物放哪"。**

2026-12-05 重定（用户："每一层都要有一个总输入和总输出，不允许绕过"）：

| 想知道什么 | 去哪问 | 谁能问 |
|---|---|---|
| L1 抓到什么、在哪、读它 | `l1-base/l1_out.py` | L2（经 `l2_in`） |
| L2 的产物放哪 | **本文件** | L2 内部 |
| L2 产物的读/写 | `l2-processing/l2_out.py` | L2 内部 + L3 |
| L3 的配置/状态/快照 | `l3-analysis/trading-system/paths_l3.py` | 只有 L3 |

本文件**不再**包含：
  ✗ L1 的路径（归 `l1_out.py`）
  ✗ L3 的路径（归 `paths_l3.py`）——曾经这里有 events_path / snapshots_dir /
    symbols.json，等于 L2 知道账本和意图放在哪，判断权就悄悄下沉了。

保留 `ROOT` 和 `rel()` 是因为它们是"项目内路径"的通用工具，与层无关。
"""
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def rel(path):
    """项目内相对路径，统一正斜杠；跨盘（隔离目录）时返回绝对路径。

    为什么单独一个函数：
    `os.path.relpath` 在 Windows 上跨盘符直接抛 ValueError——
    测试把路径指到 C: 临时目录、项目在 D: 时，页面生成就崩了。
    路径是给人看/给前端用的标识，不是文件句柄，所以：
      ① 跨盘时退回绝对路径（总比崩掉好，而且绝对路径本身也是有信息量的）
      ② 分隔符统一成 "/"（否则同一份代码在两个平台产出不同的 JSON）

    不许在别处再写裸 os.path.relpath(..., ROOT)。
    """
    try:
        out = os.path.relpath(path, ROOT)
    except ValueError:
        out = os.path.abspath(path)
    return out.replace(os.sep, "/")
