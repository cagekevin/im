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

_HERE = os.path.dirname(os.path.abspath(__file__))
_TL3 = os.path.dirname(_HERE)
_L2 = os.path.abspath(os.path.join(_TL3, "..", "..", "l2-processing"))
sys.path.insert(0, _HERE)
sys.path.insert(0, _TL3)
sys.path.insert(0, _L2)

import paths_l3 as paths

# 概念注册表是**复盘线 L3** 的意图（哪只票属于哪个题材），放在 review-system/config/。
# 交易线读它来限仓，但定义权在复盘线——这里只取路径，不改内容。
DEFAULT_PATH = os.path.join(
    paths.ROOT, "l3-analysis", "review-system", "config", "concepts", "concepts.json")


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
