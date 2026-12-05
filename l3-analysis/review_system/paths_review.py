"""复盘线 L3 的路径总口。**L2 不许 import 这个文件。**

为什么单独一份（2026-12-05）：
复盘线和交易线是 L3 内部两条独立的线，各有自己的 config / output / 产物。
以前它们的路径全混在 `l2-processing/paths.py` 里，L2 因此知道
"复盘线的快照放哪""标的清单在哪"——判断权就跟着路径一起下沉了。

分工：
  l2-processing/paths.py           → 只留 ROOT + rel（层无关的路径工具）
  trading_system/paths_l3.py       → 交易线：config / state / snapshots（本线不 import）
  paths_review.py（本文件）        → 复盘线：config / output / 快照 / 需求单

规矩：
- 本文件可以 import L2 的 paths（借 ROOT），反过来不行。
- 复盘线的路径只在这里定义，别处不许拼。
"""
import os
import sys

import _boot_review  # noqa: E402,F401  sys.path 只在这里设一次

import paths  # L2 的 paths：只借 ROOT / rel

ROOT = paths.ROOT
# 本线根目录。不叫 _HERE 是因为它对外有意义（review_dir() 返回它）。
_HERE = os.path.dirname(os.path.abspath(__file__))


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


# ---------- 复盘线自己的池子 ----------
#
# **不复用交易线的 symbols.json。** 两条线看的东西不一样：
#   交易线：要交易的 81 只（ETF/板块/期货），用来出信号
#   复盘线：要研究的 14 只（大盘/板块/行业），用来做横截面分析
# 重叠的部分（SPY/QQQ）各存各的——共享一份就意味着"改一边动另一边"，
# 而两边调整的时机和理由完全不同。

def pool_path():
    """复盘线自己的观察池。"""
    return os.path.join(config_dir(), "pool.json")


# ---------- 按天产物 ----------

def request_path(date, request_id):
    """L3 写给 L2 的需求单。"""
    return os.path.join(day_dir(date), "需求单_%s.md" % request_id)


def snapshot_path(date):
    """按天一份六区快照。同一天重跑覆盖（当日以最后一次为准），历史不覆盖。"""
    return os.path.join(day_dir(date), "快照_%s.json" % date)


def request_data_path(date, request_id):
    """某次需求单的加工结果（每只票每指标的原始值，jsonl）。"""
    return os.path.join(day_dir(date), "%s.jsonl" % request_id)


def request_result_path(date, request_id):
    """某次需求单的结果单（满足/部分满足/失败 + 缺口）。"""
    return os.path.join(day_dir(date), "%s-结果.md" % request_id)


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
