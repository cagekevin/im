"""L3 规则判定：把 Fact/Signal/状态 变成 Decision。

职责边界：
- 这是 L3 的"规则判断"，**不含任何模型**。模型不许进自动决策链。
- 纯函数：给同样的输入必得同样的输出。不读文件、不取当前时间。
- 只输出 Decision，不写事件（写是 executor 的事）。
- 原因码只许用 REASONS 里的七个，不许写句子。

五步（顺序不可换）：
  ① 先平仓 → ② 算额度（用平仓后的状态）→ ③ 列候选 → ④ 排序 → ⑤ 取仓
"""
import json
import os
import sys
from dataclasses import dataclass, asdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import money
import paths

# 七种原因码，只有这些
REASONS = {
    "cross_up": "开仓：收盘穿出上沿",
    "break_down": "平仓：收盘跌破下沿",
    "not_in_pool": "不在观察池",
    "already_open": "该级别已有持仓",
    "expired": "信号过期",
    "quota_insufficient": "额度不足",
    "concept_limit": "同概念已满",
    "no_cash": "现金不足",
    # 第八个码：一次入池最多开一次（PRD 5.2.2）。平仓不代表可以再开
    "lifecycle_used": "本次入池已开过仓",
}


@dataclass
class Decision:
    date: str
    symbol: str
    level: str
    action: str            # open | close | skip
    reason: str
    rank: int = 0
    quotaRemain: float = 0.0
    resonance: int = 1
    price: float = None
    tradeId: str = None
    concept: str = None
    signalAt: str = None   # 信号所在 Bar 的收盘时刻（账本要记，不能只记全场最大日期）
    detail: str = ""


# ---------------------------------------------------------------------------
# 参数
# ---------------------------------------------------------------------------

def load_params(path=None):
    """读 params.json。这是唯一的参数来源，代码里不许硬编码数字。"""
    path = path or os.path.join(paths.ROOT, "rules", "config", "params.json")
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    return doc["params"], doc.get("version", "unknown")


def concepts_of(symbol, index, pos=None):
    """一只票属于哪些概念。index 里没有时退化用账本里记的那个单值。"""
    cs = (index or {}).get(symbol) or []
    if not cs and pos and pos.get("concept"):
        cs = [pos["concept"]]
    return cs


# ---------------------------------------------------------------------------
# 判定
# ---------------------------------------------------------------------------

def quota_ratio(breach_count, params):
    table = params["quotaByBreach"]
    i = max(0, min(len(table) - 1, int(breach_count)))
    return table[i]


def _dt(ts):
    """ISO8601 → datetime。解析不了返回 None，不猜。"""
    import datetime
    try:
        return datetime.datetime.fromisoformat(ts)
    except (TypeError, ValueError):
        return None


def market_latest(facts):
    """全市场最新一根已收盘 Bar 的时刻。"""
    return max((f.asOf for f in facts if f.asOf), default=None)


def lagging(obj, latest):
    """该 Bar/信号是否落后于全市场最新 Bar。

    这是"相对市场"判定，不是"绝对几天"（审计 A）：
    数据停在 12-02、全市场已经 12-03，ageDays 只有 1，但**它就是旧价**，
    用它开仓/平仓等于用昨天的收盘价成交。落后一根就不许动。
    """
    a, b = _dt(obj.asOf), _dt(latest)
    if a is None or b is None:
        return False
    return a < b


def market_stale(latest, observed_at, params):
    """全市场都没更新（所有票一起落后，相对判定抓不到）时的绝对兜底。

    例：数据源整批没拉回来，122 只全停在 11-27，此时没有任何一只"落后"。
    这个闸门只管"整体是否过期"，不管个股——个股交给 lagging()。
    """
    limit = params.get("staleDaysLimit")
    a, b = _dt(latest), _dt(observed_at)
    if limit is None or a is None or b is None:
        return False
    return (b - a).days > limit


def _value_of(p, fact):
    """一笔持仓当前的市值。没有价格就用成本，不猜。"""
    qty = p.get("qty") or 0
    px = fact.close if fact else (p.get("entry") or 0)
    return qty * px


def decide(date, facts, signals, state, params, breach_count,
           concepts=None, observed_at=None):
    """返回 Decision 列表。facts/signals 来自 scan，state 来自 events.derive。

    params: 来自 params.json
    breach_count: 当日大盘破位数 0-4
    observed_at: 本轮观察时刻（ISO8601）。只用于两件事：
                 ① 全市场数据是否整体过期（market_stale，按 staleDaysLimit 兜底）
                 ② 报"落后几天"给人看
                 个股是否落后由 lagging() 与全市场最新 Bar 比较得出，不看 ageDays
    """
    concepts = concepts or {}
    decisions = []

    latest = market_latest(facts)
    mstale = market_stale(latest, observed_at, params)

    fact_index = {(f.symbol, f.level): f for f in facts}
    pos_index = {(p["symbol"], p["level"]): p for p in state["positions"]}
    open_by_concept = {}
    for p in state["positions"]:
        # 一只票可能属于多个概念，每个概念都要占一笔名额
        for c in concepts_of(p["symbol"], concepts, p):
            open_by_concept[c] = open_by_concept.get(c, 0) + 1

    capital = params["capital"]
    size = params["positionSize"]

    # ---------- ① 先平仓 ----------
    closing = set()
    for p in state["positions"]:
        f = fact_index.get((p["symbol"], p["level"]))
        if not f:
            # 该级别本轮没有新 Bar：不猜价、不平仓。
            # 留痕由 executor.collect_anomalies 的 position_no_bar 负责——
            # 只说"留给异常清单"而不写检出逻辑，等于没留。
            continue
        if mstale or lagging(f, latest):
            # 落后于全市场就不许平：拿旧 Bar 平仓 = 用旧价记账（审计 A）
            continue
        if f.close < f.blueLower:
            closing.add(p["tradeId"])
            decisions.append(Decision(
                date=date, symbol=p["symbol"], level=p["level"],
                action="close", reason="break_down", price=f.close,
                tradeId=p["tradeId"], concept=p.get("concept"),
                detail="收盘 %.4f < 下沿 %.4f" % (f.close, f.blueLower)))

    # ---------- ② 算额度（用平仓后的状态）----------
    open_cost = 0.0      # 未平仓成本
    open_value = 0.0     # 未平仓市值
    for p in state["positions"]:
        if p["tradeId"] in closing:
            continue
        f = fact_index.get((p["symbol"], p["level"]))
        px = f.close if f else (p.get("entry") or 0)
        qty = p.get("qty") or 0
        open_cost += qty * (p.get("entry") or 0)
        open_value += qty * px

    realized = sum((r.get("pnl") or 0) for r in state["ledger"])
    # 本轮平掉的那些，按平仓价回到现金
    for d in decisions:
        if d.action == "close":
            p = next((x for x in state["positions"] if x["tradeId"] == d.tradeId), None)
            if p:
                # 只加这笔的净盈亏（已经是含费口径）。成本在上面已经被 closing 跳过
                # 一次了，这里再减一次 = 同一笔成本扣两遍 → 现金虚高 → 多开（审计第 2 条）
                realized += (d.price - (p.get("entry") or 0)) * (p.get("qty") or 0)
                realized -= money.sell(params)

    cash = capital - open_cost + realized
    # 卖出费按笔算，不受价格影响。本轮平仓的票已经卖出，费率不能重算成买入——
    # 用 (成本/市值) 反推不出费率，所以单独走 money.sell()。
    quota = min(cash, capital * quota_ratio(breach_count, params) - open_value)

    # ---------- ③ 列候选 ----------
    in_pool = {(w["symbol"], w["level"]): w for w in state["watchlist"]}
    candidates = []
    for s in signals:
        if s.kind != "cross_up":
            continue
        key = (s.symbol, s.level)
        w = in_pool.get(key, {})

        # 陈旧信号先拦：它是"数据没到"，不是"没资格"。混进 not_in_pool 会被淹没
        if mstale or lagging(s, latest):
            why = ("全市场数据停在 %s，整体判过期" % (latest or "?")[:10]) if mstale \
                else ("最后一根 Bar %s，落后于全市场 %s"
                      % (s.asOf[:10], (latest or "")[:10]))
            decisions.append(Decision(
                date=date, symbol=s.symbol, level=s.level, action="skip",
                reason="expired", price=s.curClose, signalAt=s.asOf, detail=why))
            continue
        if key not in in_pool:
            decisions.append(Decision(date=date, symbol=s.symbol, level=s.level,
                                      action="skip", reason="not_in_pool",
                                      price=s.curClose, signalAt=s.asOf))
            continue
        # 持仓优先解释：还在仓里时说"入池已开过仓"是废话，原因码就不准了
        if key in pos_index:
            decisions.append(Decision(date=date, symbol=s.symbol, level=s.level,
                                      action="skip", reason="already_open",
                                      price=s.curClose, signalAt=s.asOf))
            continue
        if w.get("lifecycleUsed"):
            decisions.append(Decision(date=date, symbol=s.symbol, level=s.level,
                                      action="skip", reason="lifecycle_used",
                                      price=s.curClose, signalAt=s.asOf,
                                      detail="入池日 %s 已开过一笔" % w.get("cdDate")))
            continue
        candidates.append(s)

    # ---------- ④ 排序（不看概念）----------
    def sort_key(s):
        w = in_pool.get((s.symbol, s.level), {})
        return (-int(w.get("resonance") or 1), w.get("cdDate") or "", s.symbol)

    candidates.sort(key=sort_key)

    # ---------- ⑤ 取仓 ----------
    slots = max(0, int(quota // size))
    remaining = quota
    per_concept = dict(open_by_concept)
    max_per = params["maxPerConcept"]

    for i, s in enumerate(candidates):
        key = (s.symbol, s.level)
        w = in_pool.get(key, {})
        cs = concepts_of(s.symbol, concepts)
        concept = cs[0] if cs else None      # 账本里记第一个，只为显示

        # 任一所属概念已满，就不许再开（PRD 5.3）
        full = [c for c in cs if per_concept.get(c, 0) >= max_per]

        if slots <= 0 or remaining < size:
            decisions.append(Decision(
                date=date, symbol=s.symbol, level=s.level, action="skip",
                reason="quota_insufficient", rank=i + 1, quotaRemain=round(remaining, 2),
                resonance=int(w.get("resonance") or 1), price=s.curClose,
                signalAt=s.asOf, concept=concept))
            continue

        if full:
            blocked = full[0]
            decisions.append(Decision(
                date=date, symbol=s.symbol, level=s.level, action="skip",
                reason="concept_limit", rank=i + 1, quotaRemain=round(remaining, 2),
                resonance=int(w.get("resonance") or 1), price=s.curClose,
                signalAt=s.asOf, concept=blocked,
                detail="概念 %s 已占 %d 笔" % (blocked, per_concept.get(blocked, 0))))
            continue

        decisions.append(Decision(
            date=date, symbol=s.symbol, level=s.level, action="open",
            reason="cross_up",
            rank=i + 1, quotaRemain=round(remaining, 2),
            resonance=int(w.get("resonance") or 1), price=s.curClose,
            signalAt=s.asOf, concept=concept,
            detail="CD %s · 共振 %s 级" % (w.get("cdDate"), w.get("resonance") or 1)))
        remaining -= size
        slots -= 1
        for c in cs:
            per_concept[c] = per_concept.get(c, 0) + 1

    return decisions


def summarize(decisions):
    """给人看的一行统计。"""
    opens = [d for d in decisions if d.action == "open"]
    closes = [d for d in decisions if d.action == "close"]
    skips = [d for d in decisions if d.action == "skip"]
    return {
        "open": len(opens),
        "close": len(closes),
        "skip": len(skips),
        "skipByReason": _count_by(skips, "reason"),
    }


def _count_by(items, field):
    out = {}
    for it in items:
        v = getattr(it, field)
        out[v] = out.get(v, 0) + 1
    return out


def to_dicts(decisions):
    return [asdict(d) for d in decisions]
