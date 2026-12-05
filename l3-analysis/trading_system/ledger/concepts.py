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


def _doc(path, raw):
    """清单正文：给了 raw 就用它，否则现读。

    **`raw` 是为了一次请求只读一次盘**（2026-12-05）：
    `RoundContext` 把清单读一次，然后把同一个 dict 交给下面所有派生函数。
    原来的写法每个派生函数各 `load_raw()` 一次——一次页面加载读同一个
    几 KB 的 JSON 十几次。文件小所以不慢，但那是运气，不是设计。
    """
    return raw if raw is not None else load_raw(path)


def symbol_index(path=None, raw=None):
    """symbol → [概念, ...]，按概念名排序保证稳定。

    一只票可以属于多个概念，这里全给，不许只留第一个。
    """
    out = {}
    for concept, body in _doc(path, raw).items():
        for members in (body.get("subs") or {}).values():
            for sym in members:
                out.setdefault(sym, [])
                if concept not in out[sym]:
                    out[sym].append(concept)
    for sym in out:
        out[sym].sort()
    return out


def by_subconcept(path=None, raw=None):
    """[(概念, 子类, [成员...])]，按 watchlist.json 里的书写顺序返回。子类为空时给 None。

    PRD 5.6 要求**不跨子类统计**："比特币"下的挖矿、交易/持有、矿机是三件事，
    合成一行 19 个成员会得出一个不存在的"共振"。所以展示层要用这个，不是 symbol_index。

    ⚠️ 这只是**结构**，不含窗口统计。PRD 5.6 的"5 个交易日窗口"要等 L1 数据范围
    覆盖概念成员之后才谈得上——现在的命中数只代表"今天这一根"，表头写"今日 CD"。
    """
    out = []
    for concept, body in _doc(path, raw).items():
        for sub, members in (body.get("subs") or {}).items():
            out.append((concept, sub or None, list(members)))
    return out


def members(concept, path=None, raw=None):
    """某个概念的全体成员（合并子类）。概念不存在 → 空列表，不抛。

    为什么要有这个（2026-12-05）：
    "大盘是哪几只"原来是 `constants.INDICES` 里写死的 4 个 ETF——
    等于给大盘开了一条绕过清单的特殊通道。大盘本来就是一个概念，
    成员就该从清单来，和其他概念走同一条路。
    """
    body = _doc(path, raw).get(concept) or {}
    out = []
    for part in (body.get("subs") or {}).values():
        for sym in part:
            if sym not in out:
                out.append(sym)
    return out


def members_by_concept(path=None, raw=None):
    """概念名 → 全部成员（合并各子类），保序去重。展示层统计用。"""
    out = {}
    for concept, body in _doc(path, raw).items():
        members = []
        for part in (body.get("subs") or {}).values():
            for sym in part:
                if sym not in members:
                    members.append(sym)
        out[concept] = members
    return out


def all_members(path=None, raw=None):
    """清单里**全部成员**，跨概念去重、保序。

    "要扫哪些票"的唯一实现（2026-12-05）：
    原来 `decide.watch_symbols()` 自己遍历 `members_by_concept()` 去重——
    而 `executor.build_levels()` 又各自再调它一遍。同一件事三个层级各写一次。
    现在只有这一份，谁要全量成员都调它。
    """
    out, seen = [], set()
    for group in members_by_concept(path, raw).values():
        for sym in group:
            if sym not in seen:
                seen.add(sym)
                out.append(sym)
    return out
