"""概念成员关系的唯一 owner。

为什么必须只有一份（2026-12-04 审计第 2 条）：
`decide.py` 和 `build_site_data.py` 原来各有一个 `load_concepts()`，
读同一个 concepts.json 却返回两种形状。

更要紧的是"一只票取第一个概念"：一只票属于两个概念时，
它只占一个概念的名额，另一个概念的 2 笔上限就会算少。
PRD 5.3 的口径是"该概念当前持仓 + 本轮新开 ≤ 2"，所以这里返回**多值**。

形状（定死，别在调用方再拆）：
    symbol_index()       → {"US.QQQ": ["人工智能", "科技龙头"], ...}
    members_by_concept() → {"量子计算": ["US.RGTI", ...], ...}
    load_raw()           → 原样 dict（只给展示层用，判定不许用它）
"""
import json
import os
import sys

import _boot_trading  # noqa: E402,F401  sys.path 只在这里设一次

import paths_l3 as paths

# 概念注册表是**交易线自己的意图**（2026-12-05 从复盘线搬来）。
# 它决定"同概念最多持有 2 笔"这个限仓规则，而限仓是交易规则，不是复盘题材。
# 复盘线不读它、不需要它——两条线各自独立，不共享配置。
DEFAULT_PATH = paths.watchlist_path()


def load_raw(path=None):
    """原样读，去掉下划线开头的元信息键。"""
    p = path or DEFAULT_PATH
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8") as f:
        doc = json.load(f)
    return {k: v for k, v in doc.items() if not k.startswith("_")}


def symbol_index(path=None):
    """symbol → [概念, ...]，按概念名排序保证稳定。

    一只票可以属于多个概念，这里全给，不许只留第一个。
    """
    out = {}
    for concept, body in load_raw(path).items():
        for members in (body.get("subs") or {}).values():
            for sym in members:
                out.setdefault(sym, [])
                if concept not in out[sym]:
                    out[sym].append(concept)
    for sym in out:
        out[sym].sort()
    return out


def by_subconcept(path=None):
    """[(概念, 子类, [成员...])]，按概念名、子类名排序。子类为空时给 None。

    PRD 5.6 要求**不跨子类统计**："比特币"下的挖矿、交易/持有、矿机是三件事，
    合成一行 19 个成员会得出一个不存在的"共振"。所以展示层要用这个，不是 symbol_index。

    ⚠️ 这只是**结构**，不含窗口统计。PRD 5.6 的"5 个交易日窗口"要等 L1 数据范围
    覆盖概念成员之后才谈得上——现在的命中数只代表"今天这一根"，表头写"今日 CD"。
    """
    out = []
    for concept, body in load_raw(path).items():
        for sub, members in (body.get("subs") or {}).items():
            out.append((concept, sub or None, list(members)))
    out.sort(key=lambda x: (x[0], x[1] or ""))
    return out


def members(concept, path=None):
    """某个概念的全体成员（合并子类）。概念不存在 → 空列表，不抛。

    为什么要有这个（2026-12-05）：
    "大盘是哪几只"原来是 `constants.INDICES` 里写死的 4 个 ETF——
    等于给大盘开了一条绕过清单的特殊通道。大盘本来就是一个概念，
    成员就该从清单来，和其他概念走同一条路。
    """
    body = load_raw(path).get(concept) or {}
    out = []
    for part in (body.get("subs") or {}).values():
        for sym in part:
            if sym not in out:
                out.append(sym)
    return out


def members_by_concept(path=None):
    """概念名 → 全部成员（合并各子类），保序去重。展示层统计用。"""
    out = {}
    for concept, body in load_raw(path).items():
        members = []
        for part in (body.get("subs") or {}).values():
            for sym in part:
                if sym not in members:
                    members.append(sym)
        out[concept] = members
    return out
