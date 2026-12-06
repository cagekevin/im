"""L3 · 意图层：把 Fact/Signal/状态 变成 Decision（开 / 平 / 跳过）。

**它住在 `l3-analysis/trading_system/`，这就是分层的物理证据。**
2026-12-05 之前它躺在 `l2-compute/`（名字叫"加工层"）——
文档写一万遍"L3 发意图"，目录上看不见，等于没有。

职责边界：
- 唯一的判断出口。L1 只说"有什么"，L2 只说"算出来多少"，L3 说"我要干什么"。
- 判断者是**确定性规则**，不是模型。模型不许进自动决策链。
- 输入：Fact/Signal（L2 给的）+ L1 的能力事实 + 自己的意图配置。
- 输出：Decision。不写事件（写是执行层的事）。
- 原因码只许用 REASONS 里的那些，不许写句子。

五步（顺序不可换）：
  ① 先平仓 → ② 算额度（用平仓后的状态）→ ③ 列候选 → ④ 排序 → ⑤ 取仓
"""
import json
import os
import sys
from dataclasses import dataclass, asdict

# sys.path 只由 _bootstrap 设一次：它加本线目录 + L1 + L2，**不加父目录**。
# 于是 `import review_system` 会 ModuleNotFoundError——这是结构保证，不是检查。
import _boot_trading  # noqa: E402,F401

import money
import paths_l3 as paths
import periods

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
    # None = 算不出来（比如周线 L1 没提供，共振级第一层就断了）。
    # 不许用 1 兜底——那等于"假装算过，结果是 1 级"。
    resonance: int = None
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
    path = path or os.path.join(paths.config_dir(), "params.json")
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    return doc["params"], doc.get("version", "unknown")


_INTENT_CACHE = {}


def _schedule(doc, path):
    """校验并规范化 schedule 段。坏配置直接抛错，**不兜默认值**。

    档位只回答"几点刷"，不回答"刷什么"——每档都抓全周期。
    数组最后一项就是"停止刷新"：过了它后半夜不再开。
    """
    raw = doc.get("schedule")
    if not isinstance(raw, dict):
        raise ValueError("%s 缺 schedule 段" % path)

    entries = raw.get("slots")
    if not isinstance(entries, list) or not entries:
        raise ValueError("%s 的 schedule.slots 必须是非空数组" % path)

    slots = []
    for t in entries:
        if (not isinstance(t, str) or len(t) != 5 or t[2] != ":"
                or not t[:2].isdigit() or not t[3:].isdigit()
                or not (0 <= int(t[:2]) <= 23 and 0 <= int(t[3:]) <= 59)):
            raise ValueError("%s 的档位时刻 %r 不是 HH:MM" % (path, t))
        if t in slots:
            raise ValueError("%s 的档位时刻重复：%s" % (path, t))
        slots.append(t)

    window = raw.get("windowMinutes")
    if not isinstance(window, int) or isinstance(window, bool) or window <= 0:
        raise ValueError("%s 的 windowMinutes 必须是正整数，收到 %r" % (path, window))

    # 推送时刻和刷新时刻是两件事：刷新是抓数补表，推送是打扰用户。
    # 推送是数组：一天发几次，就写几个时刻。
    notify = raw.get("notifyAt")
    if not isinstance(notify, list) or not notify:
        raise ValueError("%s 的 notifyAt 必须是非空数组" % path)
    notify_at = []
    for t in notify:
        if (not isinstance(t, str) or len(t) != 5 or t[2] != ":"
                or not t[:2].isdigit() or not t[3:].isdigit()
                or not (0 <= int(t[:2]) <= 23 and 0 <= int(t[3:]) <= 59)):
            raise ValueError("%s 的 notifyAt 有非 HH:MM 项：%r" % (path, t))
        if t in notify_at:
            raise ValueError("%s 的 notifyAt 时刻重复：%s" % (path, t))
        notify_at.append(t)

    # 延迟 = 档位时刻往后推几分钟才去取数（数据有几十秒延迟，卡整点会拿到上一根）。
    # 它住在 schedule 里而不是 params.json：它决定的是"什么时候跑"，
    # 跟交易数值不是一回事，混在 params 里会让 paramsVersion 记上一笔假的变更。
    delay = raw.get("delayMinutes")
    if not isinstance(delay, int) or isinstance(delay, bool) or delay < 0:
        raise ValueError("%s 的 delayMinutes 必须是非负整数，收到 %r" % (path, delay))

    return {"slots": tuple(slots), "notifyAt": tuple(notify_at),
            "windowMinutes": window, "delayMinutes": delay,
            "changedAt": raw.get("changedAt")}


def intent():
    """L3 的意图：默认展示哪个周期、什么时候跑、每档跑哪些周期。

    **周期集合不在这里。** 六个周期一视同仁，全都要算（2026-12-06 用户定）。
    留一个 `wantLevels` 白名单，等于允许"某些周期的信号天生不存在"——
    而它们的数据一直都在（L2 补表扫的是全部有 K 线的周期），只是没人判。

    **只有 L3 能读这个。** L1/L2 不许 import 本函数——
    "我要什么"是判断，不是事实；下面两层只接收它转成的参数。
    """
    path = paths.intent_path()
    mtime = os.path.getmtime(path)
    hit = _INTENT_CACHE.get(path)
    if hit and hit[0] == mtime:
        return hit[1]

    with open(path, encoding="utf-8") as f:
        doc = json.load(f)

    default = doc.get("defaultLevel")
    if default is None:
        raise ValueError("%s 缺 defaultLevel" % path)
    if default not in periods.KNOWN:
        raise ValueError("%s 的 defaultLevel=%r 不是合法周期（可选 %s）"
                         % (path, default, " / ".join(periods.KNOWN)))

    # 大盘是清单里的一个普通概念，名字是意图。
    # 缺了它不许兜一个默认值：兜了就是"破位判定找不到成员却照样算出 0/4"，
    # 额度按最坏情况缩到 0，看起来像"市场全破"，实际是配置没配。
    market = doc.get("marketConcept")
    if not isinstance(market, str) or not market.strip():
        raise ValueError("%s 缺 marketConcept（大盘在清单里的概念名，"
                         "破位判定按它找成员）" % path)

    out = {"defaultLevel": default, "version": doc.get("version"),
           "marketConcept": market,
           "schedule": _schedule(doc, path)}
    _INTENT_CACHE[path] = (mtime, out)
    return out


def want_levels():
    """这一轮要算的周期：**全部，从长到短。**

    不读配置。周期是数据的属性，不是意图：
    L1 有什么 → L2 算什么 → L3 就都判。
    """
    return list(periods.order(periods.KNOWN))


def default_level():
    """页面没指定周期时用哪个（意图）。"""
    return intent()["defaultLevel"]


def _config_json(name, what):
    """读 L3 自己的配置。只有 L3 能调——下面两层不许碰。"""
    path = os.path.join(paths.config_dir(), name)
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    if not doc:
        raise RuntimeError("%s（%s）是空的 —— 拒绝启动" % (path, what))
    return doc


def discipline_items():
    """六条纪律的文案。规则本身在执行手册里，这里只提供"给页面显示的那一份"。"""
    return _config_json("discipline.json", "纪律总表").get("items") or []


def ui_text():
    """展示词：action / position 的中文名。只翻字，不做判断。"""
    doc = _config_json("ui.json", "展示词")
    return {"decisionAction": doc.get("decisionAction") or {},
            "position": doc.get("position") or {}}


def check_coverage(ctx, want):
    """**L3 的对账**：我要的周期 vs L1 实际有什么。

    为什么放在 L3： "够不够"是判断，不是事实。
    L1 只负责说"我有 4 只"，L3 负责说"我要 81 只，差 77 只"。

    缺的必须留痕。不留痕的话，页面只会显示"今天没信号"，
    而真相是"这个周期根本没扫"——那是最难查的一类谎。
    """
    import periods

    capable = ctx.capable_levels
    facts = ctx.fact_levels
    syms = ctx.watch_symbols

    out = []
    for lv in want:
        if not isinstance(lv, str):
            out.append({"kind": "level_invalid", "level": str(lv),
                        "detail": "意图里的周期名不是字符串：%r" % (lv,)})
            continue
        try:
            periods.minutes(lv)
        except ValueError as exc:
            out.append({"kind": "level_invalid", "level": lv,
                        "detail": str(exc)})
            continue

        if (capable.get(lv) or {}).get("symbols", 0) == 0:
            # 对账问的是"该有的有没有"，不是"数据从哪来"。
            # 周线 L1 没有原始文件，但 L2 从日线聚合出了事实表、页面能看——
            # 这叫"有"，报异常就是谎。（2026-12-06 修）
            if facts.get(lv, 0) > 0:
                continue
            # 事实表也没有，才是真缺口：周线能聚合但还没算出来。
            if lv == "weekly" and (capable.get("daily") or {}).get("symbols", 0) > 0:
                out.append({
                    "kind": "level_derived", "level": lv,
                    "detail": "L1 未提供 %s 原始 K 线，L2 可从日线聚合，但事实表还没有 %s 数据" % (lv, lv)})
            else:
                out.append({
                    "kind": "level_missing", "level": lv,
                    "detail": "L3 要 %s，但 L1 没给、L2 也没有可加工的元数据" % lv})
            continue

        if syms:
            have = ctx.kline_symbols(lv)
            missing = [s for s in syms if s not in have]
            if missing:
                out.append({
                    "kind": "level_partial", "level": lv,
                    "detail": "%s 覆盖 %d/%d（缺 %s 等 %d 只）"
                              % (lv, len(syms) - len(missing), len(syms),
                                 "、".join(missing[:3]), len(missing))})
    return out


# ---------------------------------------------------------------------------
# 意图的查询口（P7-e）
#
# 呈现层（server/app.py）不许自己找 Decision、自己查池、自己决定"能不能开"。
# 它只能问这两个函数，然后按结果写事件或回 422。
# 这样 L3 才是唯一的判断出口，"判断权只在 L3"在代码里看得见。
# ---------------------------------------------------------------------------

def _events_in_key(symbol, level, evs):
    """该 (symbol, level) 的全部事件，按写入顺序。这是查事实，不是判断。

    `evs` 由调用方传（一次请求一份，见 data_ctx.RoundContext）。
    这里不读盘：判断层不需要知道事件存在哪个文件里。
    """
    return [e for e in evs
            if e.get("symbol") == symbol and e.get("level") == level]


def _open_by_signal(symbol, level, signal_at, evs):
    """同一信号是否已经写过 open。命中 = 重复提交，不是新决策。"""
    for e in _events_in_key(symbol, level, evs):
        if e.get("type") != "open":
            continue
        if (e.get("signalAt") or e.get("date")) == signal_at:
            return e
    return None


def open_verdict(b, symbol, level, evs):
    """页面点"模拟开仓"时，**由 L3 回答**这笔能不能开。

    返回：
      {"ok": True,  "decision": d}                  → 可以开，交给执行层写事件
      {"ok": True,  "deduped": True, "event": old}  → 同 Bar 重复提交，不是错误
      {"ok": False, "code": ..., "message": ..., "detail": {...}} → 422 的原因
    """
    d = next((x for x in b["decisions"]
              if x.symbol == symbol and x.level == level), None)

    if d is None:
        in_pool = any(w["symbol"] == symbol and w["level"] == level
                      for w in b["state"]["watchlist"])
        if not in_pool:
            return {"ok": False, "code": "not_in_pool",
                    "message": "该标的不在观察池：没有 CD 就没有资格"}
        return {"ok": False, "code": "no_signal",
                "message": "该标的在池，但本轮没有收盘穿出上沿"}

    if d.action == "open":
        return {"ok": True, "decision": d}

    if d.reason == "already_open":
        dup = _open_by_signal(symbol, level, d.signalAt or d.date, evs)
        if dup:
            return {"ok": True, "deduped": True, "event": dup}
        return {"ok": False, "code": "already_open",
                "message": "该级别已有持仓：不许叠仓",
                "detail": {"tradeId": next(
                    (p["tradeId"] for p in b["state"]["positions"]
                     if p["symbol"] == symbol and p["level"] == level), None)}}

    return {"ok": False, "code": d.reason,
            "message": REASONS.get(d.reason, d.reason),
            "detail": {"quotaRemain": d.quotaRemain, "rank": d.rank}}


def remove_verdict(b, symbol, level, evs):
    """页面点"人工移出"时，**由 L3 回答**这笔能不能移。

    原来 app.py 自己查 in_pool，于是"移出不在池的票"会写一条
    状态根本不变的事件，页面却说"已移出"。判断收回来之后，这事不会再发生。
    """
    in_pool = any(w["symbol"] == symbol and w["level"] == level
                  for w in b["state"]["watchlist"])
    if in_pool:
        return {"ok": True}

    hist = _events_in_key(symbol, level, evs)
    if hist and hist[-1].get("type") == "watch_remove":
        return {"ok": True, "deduped": True, "event": hist[-1]}
    return {"ok": False, "code": "not_in_pool",
            "message": "该标的不在观察池，没有可移出的对象"}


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


def signal_expired(s, observed_at):
    """PRD 4.5：信号在本级别下一根收盘时失效。

    **只对日内级别按"时长"判**：30m 的信号过了 30 分钟，下一根就该收盘了，
    手里那句话已经是旧理由。这条补的是 `lagging()` 和 `market_stale()` 之间的空档——
    全市场一起停在周五 16:00 时，相对判定说"没落后"，绝对判定要 3 天才拦，
    而周五的 30m 信号在周六仍会被当成"现在就开"。

    日线/周线不走这里：
      · "下一根"是下一个交易日 / 下一周，用 24h / 7 天算会在跨周末时误杀
        （周五 16:00 的日线信号，PRD 允许到下一个交易日收盘前）；
      · 而且扫描每个周期只取最新一根，更早的日线根本不会进 decide。
    """
    import periods

    if observed_at is None:
        return False
    minutes = periods.minutes(s.level)
    if minutes >= 24 * 60:          # 日线及以上：交给"只扫最新一根" + market_stale
        return False
    a, b = _dt(s.asOf), _dt(observed_at)
    if a is None or b is None:
        return False
    return (b - a).total_seconds() >= minutes * 60


def _resonance_of(w):
    """共振级。**取不到就是 None**，不填 1。"""
    v = (w or {}).get("resonance")
    if v is None or v == "":
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _resonance_text(w):
    """给人看的共振级。算不出就说算不出，不写"1 级"。"""
    r = _resonance_of(w)
    if r is None:
        # 别写死原因。原来写"周线等周期 L1 未提供"——数据齐了之后这句话是假的，
        # 会让人去查一个不存在的问题。只说事实：没算出来。
        return "共振级算不出"
    return "共振 %d 级" % r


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

        # 信号作废（PRD 4.5）：数据是新的，但这句话已经过期。
        # 和上面那条是两件事：上面管"数据没到"，这里管"理由没了"。
        if signal_expired(s, observed_at):
            import periods
            decisions.append(Decision(
                date=date, symbol=s.symbol, level=s.level, action="skip",
                reason="expired", price=s.curClose, signalAt=s.asOf,
                detail="%s 信号，已过 %s 有效期（观测 %s）"
                       % (s.asOf[:16], periods.cn(s.level), observed_at[:16])))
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
        r = _resonance_of(w)
        # 共振级高的排前面；**算不出的排最后**，不许伪装成 1 级混在中间。
        # ⚠️ 2026-12-05 修：这里原来写反了 —— `0 if r is None else 1`
        # 让"算不出"变成第一组，排在了所有算得出的前面。
        # 之前看不出问题，是因为 resonance 一直是 None，所有票都在同一组。
        # 现在真的能算出共振级了，反了就会把"最没把握的"排到最前面。
        return (1 if r is None else 0, -(r or 0),
                w.get("cdDate") or "", s.symbol)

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
                resonance=_resonance_of(w), price=s.curClose,
                signalAt=s.asOf, concept=concept))
            continue

        if full:
            blocked = full[0]
            decisions.append(Decision(
                date=date, symbol=s.symbol, level=s.level, action="skip",
                reason="concept_limit", rank=i + 1, quotaRemain=round(remaining, 2),
                resonance=_resonance_of(w), price=s.curClose,
                signalAt=s.asOf, concept=blocked,
                detail="概念 %s 已占 %d 笔" % (blocked, per_concept.get(blocked, 0))))
            continue

        decisions.append(Decision(
            date=date, symbol=s.symbol, level=s.level, action="open",
            reason="cross_up",
            rank=i + 1, quotaRemain=round(remaining, 2),
            resonance=_resonance_of(w), price=s.curClose,
            signalAt=s.asOf, concept=concept,
            detail="CD %s · %s" % (w.get("cdDate"), _resonance_text(w))))
        remaining -= size
        slots -= 1
        for c in cs:
            per_concept[c] = per_concept.get(c, 0) + 1

    return decisions


def _count_by(items, field):
    out = {}
    for it in items:
        v = getattr(it, field)
        out[v] = out.get(v, 0) + 1
    return out


def to_dicts(decisions):
    return [asdict(d) for d in decisions]
