"""复盘线 L3 的路径总口。**L2 不许 import 这个文件。**

为什么单独一份（2026-12-05）：
复盘线和交易线是 L3 内部两条独立的线，各有自己的 config / output / 产物。
以前它们的路径全混在 `l2-processing/paths.py` 里，L2 因此知道
"复盘线的快照放哪""标的清单在哪"——判断权就跟着路径一起下沉了。

分工：
  l2-processing/paths.py           → 只留 ROOT + rel（层无关的路径工具）
  trading-system/paths_l3.py       → 交易线：config / state / snapshots
  paths_review.py（本文件）        → 复盘线：config / output / 快照 / 需求单

规矩：
- 本文件可以 import L2 的 paths（借 ROOT），反过来不行。
- 复盘线的路径只在这里定义，别处不许拼。
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_L2 = os.path.abspath(os.path.join(_HERE, "..", "..", "l2-processing"))
sys.path.insert(0, _L2)

import paths  # L2 的 paths：只借 ROOT / rel

ROOT = paths.ROOT


def review_dir():
    """复盘线根目录。"""
    return _HERE


def output_dir():
    """复盘线按天产物目录的父目录。"""
    return os.path.join(_HERE, "output")


def day_dir(date):
    """某一天的全部东西：output/2026-11-25/。

    按天分（不像 L1/L2 按月）是因为意识是按天发生的，人天天看。
    """
    d = os.path.join(output_dir(), date)
    os.makedirs(d, exist_ok=True)
    return d


# ---------- 意图与注册表（config） ----------

def config_dir():
    d = os.path.join(_HERE, "config")
    os.makedirs(d, exist_ok=True)
    return d


def watchlists_readme():
    """观察清单注册表（复盘线的观察意图）。"""
    return os.path.join(config_dir(), "watchlists", "README.md")


def concepts_path():
    """概念注册表（复盘线的意图：哪些票属于同一个题材）。"""
    return os.path.join(config_dir(), "concepts", "concepts.json")


# ---------- 交易线的意图（跨线只读） ----------
#
# 复盘线要读交易线的清单/类型表（核对分组、排除期货），但**不拥有它们**。
# 路径从交易线的总口取（paths_l3），这里只做一层转接，
# 免得复盘线自己去拼 trading-system/config/ 的路径——那就是绕过。

def _trading_paths():
    """交易线 L3 的路径总口。延迟 import：避免循环依赖。"""
    import sys
    tl3 = os.path.abspath(os.path.join(_HERE, "..", "trading-system"))
    if tl3 not in sys.path:
        sys.path.insert(0, tl3)
    import paths_l3
    return paths_l3


def trading_watchlist():
    """交易线的标的清单（那边的意图，这边只读）。"""
    return _trading_paths().watchlist_snapshot()


def trading_symbol_types():
    """交易线的标的类型注册表（那边查回的元数据，这边只读）。"""
    return _trading_paths().symbol_types()


# ---------- 按天产物 ----------

def request_path(date, request_id):
    """L3 写给 L2 的需求单。"""
    return os.path.join(day_dir(date), "需求单_%s.md" % request_id)


def snapshot_path(date):
    """按天一份六区快照。同一天重跑覆盖（当日以最后一次为准），历史不覆盖。"""
    return os.path.join(day_dir(date), "快照_%s.json" % date)


def raw_report_path(date, name):
    """原始报告：机器生成，只排版数字，不加判断。给人核对用。
    和 AI 分析报告配对，缺一不可（只有 AI 报告无法核对有没有编数字）。"""
    return os.path.join(day_dir(date), "原始报告_%s_%s.md" % (date, name))


def ai_report_path(date, name):
    """AI 分析报告：L3 写的判断、理由、结论。给人决策用。"""
    return os.path.join(day_dir(date), "AI分析_%s_%s.md" % (date, name))


def all_snapshots():
    """所有快照的完整路径，按日期排序。"""
    base = output_dir()
    out = []
    if not os.path.isdir(base):
        return out
    for entry in sorted(os.listdir(base)):
        d = os.path.join(base, entry)
        if not os.path.isdir(d):
            continue
        for f in os.listdir(d):
            if f.startswith("快照_") and f.endswith(".json"):
                out.append(os.path.join(d, f))
    return sorted(out)
