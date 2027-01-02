"""执行层：scan → derive → decide → 打印 / 写事件。

职责：
- 只做编排，**不判断**。所有判断都在 decide.py。
- 默认 dry-run：只打印"它想做什么"，一个字节都不写。
- 加 --write 才落事件，且只能走 writer.append()。

为什么默认 dry-run：先看它想得对不对，再让它动手。
反过来先写事件，错了就是脏账本——events.jsonl 只能追加，删不干净。
"""
import argparse
import json
import os
import subprocess
import tempfile
import sys

import _boot_trading  # noqa: E402,F401  sys.path 只在这里设一次
import settings
import filelock
import paths_l3 as paths

import decide as decide_mod
import money
import l2_out
import periods
import scan
import store
import timeutil
import writer

# 「大盘」是一个普通概念，成员从清单来，不给它特殊通道。
# 概念名在 intent.json（意图）。它只用于展示大盘指数卡，不参与开仓判定
# （2026-12-17 起破位概念移除，额度与四个指数无关）。


def indices(ctx):
    """大盘成员（展示大盘指数卡用）。清单里没有这个概念 → 空列表。

    成员是清单的一部分，从 ctx 拿（清单一次请求只读一次）。
    """
    return ctx.members(ctx.intent["marketConcept"])

# 只有"候选被放弃"才写 skipped（PRD 5.4）。
# not_in_pool / already_open / lifecycle_used 都是"本来就没资格"，不是排序后被放弃；
# 写进去会把真正被额度挡掉的几条淹掉——那些才是"如果额度够就会买"的样本。
SKIP_WRITE_REASONS = ("quota_insufficient", "concept_limit")


def _days(a, b):
    """[转发] "差几天"的 owner 在 timeutil。**算不出就是 None，不填 0。**

    原来写 `return timeutil.days_between(a, b) or 0`，把「算不出」变成
    「CD 后第 0 天」——账本里这个 0 永远无法区分于"真的当天入池"，
    事后补不出来，也没法判断是数据缺失还是真 0。

    同一个字段 `watchDays` 在 `ledger/events.py` 是直接调 `days_between` 的
    （算不出 = None）。生产端填 0、消费端读 None = 同一个失败变形两次，
    违反 CONVENTIONS 3.2「缺失数据明确输出 null，严禁填 0」。

    消费方都能接 None：
      · 观察池 days  → 页面 app.js 判 null/undefined 显示「—」
      · 事件 watchDays → 与 events.py 口径一致
    """
    return timeutil.days_between(a, b)


def _lag_min(signal_at, observed_at):
    """[转发] 账本要记晚醒了多久，owner 在 timeutil。"""
    return timeutil.lag_min(signal_at, observed_at)


def closed_range(ctx, symbol, level, since_date):
    """持有期最高/最低，用于 close 事件冻结统计。**只读事实表。**"""
    rows = ctx.facts(level, symbol) or []
    highs = [r["high"] for r in rows
             if (r.get("asOf") or "")[:10] >= since_date and r.get("high") is not None]
    lows = [r["low"] for r in rows
            if (r.get("asOf") or "")[:10] >= since_date and r.get("low") is not None]
    if not highs or not lows:
        return None, None
    return max(highs), min(lows)


class _Row(object):
    """事实表的一行 dict，包成能属性访问（`lagging` 只读 `.asOf`）。"""

    def __init__(self, row):
        self._row = row
        self.asOf = row.get("asOf")

    def get(self, k, default=None):
        return self._row.get(k, default)


def new_cd_signals(ctx, state, latest, levels=None):
    """本轮该入池的票：**该周期的 5 个交易日窗口内出过 cd_buy**。

    为什么看窗口不是看今天（2026-12-05 用户定）：
    CD 平均 65 根才出现一次。只看"今天这一根有没有 CD"，
    等于要求信号恰好落在今天——实测 82 只票一天只有 0-5 只满足，
    而 5 日窗口内有 10-20 只。**92% 的信号会被漏掉。**

    这也是共振的口径（同样 5 个交易日窗口）。
    入池和共振用两个不同的时间口径，会出现"共振 3 级的票进不了池"。

    **仍然排除滞后的票**：数据停在 11-27 的票，那个 CD 不是"这几天的信号"。
    但判断从"最后一根的时间"改成"窗口最后一根的时间"——
    只要窗口覆盖到最新 Bar，就算有效。

    cd_sell 不入池——它只属于做空链。

    窗口口径**不在这里写**：`ctx.window()` 是唯一实现，它连"命中那一行"
    一起给（只需要布尔的地方用 `ctx.window_hits()`）。这里只做组装。
    """
    existing = {(w["symbol"], w["level"]) for w in state["watchlist"]}
    out = []
    seen = set()
    for lv in (levels or [settings.default_level()]):
        for sym in ctx.watch_symbols:
            key = (sym, lv)
            if key in existing or key in seen:
                continue
            rows = ctx.facts(lv, sym)
            if not rows:
                continue
            # 窗口最后一根必须跟得上全市场，否则这个窗口是"旧数据里的窗口"
            if decide_mod.lagging(_Row(rows[-1]), latest):
                continue
            hit, _sell = ctx.window(lv, sym)
            if not hit:
                continue
            seen.add(key)
            out.append(scan.Signal(
                symbol=sym, level=lv, asOf=hit["asOf"], kind="cd_buy",
                prevClose=hit.get("close"), curClose=hit.get("close"),
                prevLevelValue=hit.get("blueUpper"),
                curLevelValue=hit.get("blueUpper"),
                # 和整轮同一个时钟：每条 Signal 各取一次 now_iso()，
                # 同一轮里就有了几十个"观察时刻"
                observedAt=ctx.observed_at))
    return out


def merge_into_watchlist(state, cd_signals, observed_at, resonance_map=None):
    """把新 CD 合进内存里的观察池。

    dry-run 也要合并，否则判定结果会和真实运行不一致
    （dry-run 看到"全是 not_in_pool"，实盘看到"有几只可开"）。
    """
    for s in cd_signals:
        # 共振级：数有几个周期在各自窗口内也出过 CD（并列计数，2026-12-05 口径）。
        # 算不出就是 None，不填 1——"没算"和"1 级"是两回事。
        r = None
        if resonance_map is not None:
            hit_levels = resonance_map.get((s.symbol, "buy"))
            if hit_levels is not None:
                r = len(hit_levels)
        state["watchlist"].append({
            "symbol": s.symbol, "level": s.level,
            "cdDate": s.asOf[:10], "direction": "buy",
            "source": "cd",
            "resonance": r,
            # 入池天数当场算，别写死 0 —— 否则当天显示"入池 0 天"，重放才对（审计第 10 条）
            "days": _days(s.asOf[:10], observed_at[:10]),
            "lifecycleUsed": False,
        })


def collect_anomalies(facts, state, params, latest,
                      missing_files=(), level="daily"):
    """把"数据没到"如实收集。只记录，不处理（架构 3.9）。

    `latest` / `level` 都是**本周期**的：每个周期各判各的。
    绝对过期闸门 market_stale 于 2026-12-12 取消（用户定），这里不再产出该异常。
    """
    out = list(state.get("anomalies") or [])

    # **不报"清单外 K 线"。**（2026-12-05 删）
    #
    # 原来报"88 只磁盘有 K 线但不在清单"——那不是异常，是正常状态：
    # L1 的磁盘是**素材库**（富途自选 434 只都在里面），清单是**意图**（84 只）。
    # 素材比意图多，本来就该如此。
    #
    # 把它当异常报的后果：天天 88 条，人三天后就开始无视异常清单，
    # 那这个出口就废了。真正该报的是**反方向**——清单里有、磁盘上没有（missing_data）。

    if missing_files:
        out.append({
            "kind": "missing_data", "symbol": None, "level": "daily",
            # 结构化缺票清单，供「补拉异常数据」精确抓数（detail 文案只列前 3 只）。
            "symbols": sorted(missing_files),
            "detail": "清单里 %d 只没有事实表（%s）"
                      % (len(missing_files), "、".join(sorted(missing_files)[:3])),
        })

    for f in facts:
        if not decide_mod.lagging(f, latest):
            continue
        held = any(p["symbol"] == f.symbol and p["level"] == f.level
                   for p in state["positions"])
        out.append({
            "kind": "position_without_bar" if held else "stale_data",
            "symbol": f.symbol, "level": f.level,
            "detail": "最新 Bar 停在 %s，落后全市场 %s%s"
                      % (f.asOf[:10], (latest or "?")[:10],
                         "，持仓不平" if held else ""),
        })

    # 有持仓、但**该持仓的级别**这一轮根本没算出 Fact（文件丢了 / 清单调走了）。
    # 平仓循环对这种情况是 skip，如果这里也不报，那笔仓位就静默卡死——
    # 这是"缺口不留痕"，比算错更严重。
    #
    # ⚠️ 只查**本周期**的持仓（2026-12-05 修）：
    # `facts` 是单个周期的（build() 一次只算一个周期）。
    # 原来不分级别地遍历全部持仓，于是 weekly 那一轮会拿 daily 的持仓去比，
    # 报出"持仓 US.ARQQ 没有 weekly 的 Bar"——而它明明是 weekly 的持仓，
    # weekly 的 fact 就在 `facts` 里。跨周期误报会让人去查一个不存在的问题。
    have = {(f.symbol, f.level) for f in facts}
    level = facts[0].level if facts else None
    for p in state["positions"]:
        if level and p["level"] != level:
            continue
        if (p["symbol"], p["level"]) in have:
            continue
        out.append({
            "kind": "position_no_bar", "symbol": p["symbol"], "level": p["level"],
            "detail": "持仓 %s，但本轮没有该级别的 Bar：不猜价、不平仓，需人工确认"
                      % (p.get("tradeId") or ""),
        })
    return out


def _resonance_for(b, symbol, level, fallback=None):
    """这笔开仓的共振级。优先从 b["resonance"] 现算，取不到再用 Decision 的。

    **None 就是 None，不填 1。** "算不出"和"1 级"是两件事。
    """
    rm = b.get("resonance") or {}
    hit = rm.get((symbol, "buy"))
    if hit is not None:
        return len(hit)
    return fallback


def open_event(b, d, source="auto"):
    """拼一条 open 事件。**机器人和人共用这一个函数**（Plan6 §1.1）。

    为什么必须抽出来：页面写入口如果"照着抄一遍字段"，三个月后一定和机器人分叉，
    而且分叉那天不会有任何报错——G-6a ② "除 source 外字段集合完全相同"就靠这一条函数保证。

    所有值都从 Decision 和 build 结果搬，不从请求体搬：
    price = Decision.price（= 该级别最新已收盘 Bar 的 close），
    请求体带 price 会在 app 层被 422 拦掉。
    """
    params = b["params"]
    f = b["fact_index"].get((d.symbol, d.level))
    # 池记录按 **(symbol, level)** 找，两个字段都必须匹配。**别只按 symbol 找。**
    #
    # 为什么（交易规则）：账本要记的 cdDate/cdLevel 是"这笔开仓依据的那次 CD"。
    # CD 在哪个周期出现，就只能买那个周期的穿出，所以开仓周期 d.level
    # 必然等于那次 CD 的周期 w["level"]——两者不匹配说明数据链断了，
    # 这时返回 None、让 cdDate 写 null，比拿别的周期的 CD 日顶上更诚实。
    #
    # 按 symbol 单条件找会发生什么（2026-12-09 真的发生过，已回退）：
    #   池里同票有多条（各周期一条），按 symbol 找会拿到**任意一条**，
    #   于是 daily 开仓可能记上 60m 的 CD 日——账本从此说不清这笔依据是什么。
    w = next((x for x in b["state"]["watchlist"]
              if x["symbol"] == d.symbol and x["level"] == d.level), None)
    qty = round(params["positionSize"] / d.price, 6) if d.price else 0

    # signalAt 与 lagMin 必须用同一个值。原来 signalAt 有回退、lagMin 没有，
    # Decision.signalAt 为空时会出现"signalAt 有值、lagMin=None"的自相矛盾。
    signal_at = d.signalAt or (f.asOf if f else b["as_of"])

    # 共振级在这里**算一次**，resonance 字段和 detail 文案都从这一个值出。
    #
    # 为什么不各算各的（2026-12-09 修）：
    # decide() 跑在共振回填之前，它拼的 detail 里那句"共振级算不出"是拿中间态
    # 写的死字符串；而 resonance 字段被这里事后补成了真值。同一个事件的两个人话
    # 出口说法相反——账本上写着"共振级算不出"，resonance 却是 4 级。
    # 一处算、两处用，从结构上不可能再分叉。
    resonance = _resonance_for(b, d.symbol, d.level, d.resonance)

    return {
        "date": b["today"], "type": "open", "symbol": d.symbol, "level": d.level,
        "price": d.price, "qty": qty, "amount": params["positionSize"],
        # ---------- 为什么买 ----------
        # 账本上"连个买入理由都没有"就是缺这几个字段。
        # reason 是判定给的原因码（cross_up），detail 是人话（CD 日 · 共振级）。
        # detail 由本函数的 resonance 派生，**不用 d.detail**——那是 decide() 在
        # 共振回填之前拼的，里面那句"共振级算不出"是中间态（见上方 resonance 注释）。
        "reason": d.reason,
        "detail": "CD %s · %s" % ((w or {}).get("cdDate"),
                                  decide_mod.resonance_text(resonance)),
        # 账本要算"观察天数 = 开仓日 − CD日"，不落下来事后就补不出来
        "cdDate": (w or {}).get("cdDate"),
        # CD 是在哪个周期触发的（= watch_add 的 level），不是开仓周期。
        # 账本写"CD 后第 N 天"必须带周期，否则不知道是哪个周期的 CD。
        "cdLevel": (w or {}).get("level"),
        "watchDays": _days((w or {}).get("cdDate"), b["today"]),
        # 排序第几、开仓那一刻还剩多少额度：回答"为什么是它先买"
        # ⚠️ quotaRemain 是**开仓前**的余额（decide 先记再减），不是开完剩下的
        "rank": d.rank, "quotaRemain": d.quotaRemain,
        # 买入佣金落进事件。费率会变，账本必须记当时扣了多少，不能读时再算
        "fee": money.buy(params),
        # asOf = 成交那根 Bar（数据截止）；signalAt = 信号那根 Bar。
        # 两者都取"全场最大日期"会让信号时间在账本里丢掉（审计第 3 条）
        "asOf": (f.asOf if f else b["as_of"]),
        # filledAt = 实际执行时刻（PRD 4.4）。旧名 observedAt 是 Fact/Signal 的"看到 K 线"，
        # 同一轮内数值相同但语义不同——事件上只留 filledAt 一个名字。
        "filledAt": b["observed_at"],
        "signalAt": signal_at,
        "lagMin": _lag_min(signal_at, b["observed_at"]),
        # 共振级优先用 b["resonance"] 里现算的（build_levels 已经算好），
        # 因为 d.resonance 是 decide() 那一刻的值——而 decide 跑在共振回填**之前**，
        # 那时观察池里的 resonance 还是 None。事后补比写 null 诚实。
        "resonance": resonance,
        "concept": d.concept,
        # 哪一次运行写进来的（run-YYYYMMDD-HHMMSS）。没有它，事后分不清
        # 这笔是机器人 16:05 那轮开的，还是人在页面上点的。
        "runId": b["runId"],
        "source": source,
    }


def active_watch_state(ctx):
    """按入池 CD 的有效窗口整理观察池，持仓和账本独立保留。

    与入池使用同一份 ctx.window。事实缺失时无法判过期，保留记录。
    更新的 CD 会结束旧入池并由 new_cd_signals 建立新一轮记录。
    旧事件只追加移出记录，历史事件不改写。
    """
    state = ctx.state
    active, expired = [], []
    for w in state["watchlist"]:
        if w.get("direction", "buy") != "buy":
            active.append(w)
            continue
        rows = ctx.facts(w["level"], w["symbol"])
        if not rows or not w.get("cdDate"):
            active.append(w)
            continue
        last_date = (rows[-1].get("asOf") or "")[:10]
        if not last_date or last_date < w["cdDate"]:
            active.append(w)
            continue
        hit, _ = ctx.window(w["level"], w["symbol"])
        hit_date = (hit.get("asOf") or "")[:10] if hit else None
        if hit_date == w["cdDate"]:
            active.append(w)
        elif hit and (not hit_date or hit_date < w["cdDate"]):
            active.append(w)
        else:
            expired.append(w)
    return dict(state, watchlist=active), expired


def build(level="daily", date=None, ctx=None, coverage=True, watch_state=None):
    """跑完一轮的全部中间结果。

    run() 和 --json 共用这一个函数：两条路径各跑一遍的话，
    同一时刻会得到不同结论（审计第 8 条）。

    `ctx`（`data_ctx.RoundContext`）= 整轮共用的外部数据：
    参数 / 清单 / 账户状态 / 时刻 / runId 全部从它取，只读一次。
    不给就现造一个——单周期调用照旧，但它仍然只读一次。
    """
    if ctx is None:
        import data_ctx
        ctx = data_ctx.RoundContext(date)

    params, version = ctx.params, ctx.version
    concept_index = ctx.symbol_index()
    observed_at = ctx.observed_at
    state, expired_watch = watch_state if watch_state is not None else active_watch_state(ctx)
    if watch_state is None:
        expired_watch = [w for w in expired_watch if w["level"] == level]
    today = date or ctx.today
    run_id = ctx.runId

    # Watchlist 是扫描标的的唯一来源。Fact、持仓和观察池都不扩充清单。
    # 需要继续自动跟踪的持仓必须在 Watchlist 内；缺表由 gaps 暴露。
    watch_symbols = ctx.watch_symbols
    scope_source = "watchlist" if watch_symbols else "empty_watchlist"

    # **Fact 的唯一来源 = 事实表。这里不再扫 K 线。**
    #
    # 原来这里调 `scan.scan_all()` 从 K 线现场算一遍，于是同一根 Bar 有两个
    # 来源：页面列表用现场算的，详情页读事实表；`/api/fetch` 之后、`/api/run`
    # 之前，两边显示的是两个数（2026-12-05 修）。
    # 现在"算"只有一条路：`scan.fill()` 补表（`run()` 里做），判定只读表。
    pairs, gaps = ctx.latest_facts(level, watch_symbols)
    missing_files = [s for s in watch_symbols if gaps.get(s) == "no_fact"]
    facts, signals = [], []
    for sym in watch_symbols:
        pair = pairs.get(sym)
        if not pair:
            continue
        prev, cur = pair
        facts.append(cur)
        if prev:
            signals.extend(scan.signals_between(sym, level, prev, cur,
                                                observed_at))
    latest = decide_mod.market_latest(facts)

    # 补"CD 与穿出挤在同一根"的时序缺口（2026-12-08）：
    # 入池看 5 日窗口，买入信号只看最新两根。若某票的 CD 命中那根本身就同时
    # 穿出上沿，那根作为 cur 出现时它还没入池；等入池后最新两根已经后移，
    # 穿出再也不会出现 → 永远买不到（META 30m 就是这样）。
    # 处理：对在池票，若 CD 命中那根本身也穿出，就取它的**下一根**做确认——
    # 下一根仍站在上沿之上才补 cross_up。买点由数据本身决定（穿出那根的第二根），
    # 不用"当前最新一根"——那取决于用户什么时候跑，同一份数据会得到不同结果。
    # 穿出判定仍走唯一规则 scan.signal_rules，不在 L3 重写公式。
    watched_here = {w["symbol"] for w in state["watchlist"] if w["level"] == level}
    for sym in watched_here:
        buy_hit, _sell = ctx.window(level, sym)
        if not buy_hit:
            continue
        rows = ctx.facts(level, sym)
        idx = next((i for i, r in enumerate(rows)
                    if r.get("asOf") == buy_hit["asOf"]), None)
        if not idx or idx + 1 >= len(rows):   # 没有前一根/下一根，判不了
            continue
        hit_prev = ctx.as_fact(level, sym, rows[idx - 1])
        hit_cur = ctx.as_fact(level, sym, rows[idx])
        if not any(k == "cross_up" for k, _a, _b in
                   scan.signal_rules(hit_prev, hit_cur)):
            continue
        # 确认根 = 穿出那根的下一根；仍站上才买。数据决定，与运行时刻无关。
        nxt = ctx.as_fact(level, sym, rows[idx + 1])
        if nxt.position != 2:
            continue
        signals.append(scan.Signal(
            symbol=sym, level=level, asOf=nxt.asOf, kind="cross_up",
            prevClose=round(hit_cur.close, 4), curClose=round(nxt.close, 4),
            prevLevelValue=round(hit_cur.blueUpper, 4),
            curLevelValue=round(nxt.blueUpper, 4),
            observedAt=observed_at))

    # 0. CD 入池**不在这里做**（2026-12-05 改）。
    # 入池要看"该周期 5 个交易日窗口内有没有 CD"，而 build() 只算一个周期、
    # 看不到别的周期。入池统一由 build_levels() 在所有周期算完之后做一次。
    fresh_cd = []

    # 清单外持仓只在平仓时读取已有 Fact，不进入抓数或日常扫描。
    removed = [p["symbol"] for p in state["positions"]
               if p["level"] == level and p["symbol"] not in watch_symbols]
    exit_pairs = ctx.latest_facts(level, list(dict.fromkeys(removed)))[0] if removed else {}
    exit_facts = {(sym, level): pair[1] for sym, pair in exit_pairs.items()}
    decisions = decide_mod.decide(
        date=today, facts=facts, signals=signals, state=state,
        params=params, concepts=concept_index,
        observed_at=observed_at, watch_symbols=watch_symbols, exit_facts=exit_facts)
    closed = {(d.symbol, d.level) for d in decisions if d.action == "close"}

    return {
        "params": params, "version": version, "concepts": concept_index,
        "facts": facts, "signals": signals, "gaps": gaps, "state": state,
        "expired_watch": expired_watch,
        "observed_at": observed_at, "today": today,
        "fresh_cd": fresh_cd, "decisions": decisions,
        "fact_index": {**{(f.symbol, f.level): f for f in facts}, **exit_facts},
        "as_of": latest, "latest": latest,
        "runId": run_id, "scope": scope_source,
        # L3 的对账结果也要进异常清单：事实表没有这个周期 / 只覆盖了一部分。
        # 不合并的话，"30m 只有 4 只"这件事在系统里没有任何一个地方知道。
        #
        # 多周期构建时由 build_levels() 在合并之后统一跑一次：它逐周期跑的结果
        # 会被整体丢掉（level_* 三条都被过滤），那是纯白算。
        "anomalies": [a for a in collect_anomalies(facts, state, params, latest,
                                       missing_files, level=level)
                      if not (a["kind"] == "position_no_bar" and
                              (a.get("symbol"), a.get("level")) in closed)]
                     + (decide_mod.check_coverage(ctx, settings.want_levels())
                        if coverage else []),
    }


def build_levels(levels=None, date=None, ctx=None):
    """按**全部周期**跑一轮，返回合并结果。

    为什么需要它（2026-12-05）：
    `build()` 只接受一个 level，而系统要同时判多个周期。分开跑就等于
    "对账说 30m 覆盖 4/81，执行层却从不真的扫那 4 只"——
    意图说了要做，动作没做，只有一条"覆盖率不足"的异常，没人知道是哪边。

    周期集合 = `settings.want_levels()` = **全部**（2026-12-06 用户定）：
    周期是数据的属性，不是意图。L1 有什么，L2 就算什么，L3 就都判。

    **不改 `build(level)` 的签名**：页面按 level 查询要用单周期版本，
    而且 `build()` 是"跑一个周期"的原语，遍历是编排层的事。

    合并规则：
      facts / signals  直接拼起来（带 level 字段，天然不冲突）
      decisions        按周期分别判定后拼起来
      anomalies        合并 + 跨周期对账（check_coverage 只在合并时跑一次）
      as_of            取所有周期里最新的那个（页面显示"数据截止"）
    """
    levels = list(levels or settings.want_levels())
    if not levels:
        raise ValueError("没有任何周期可判，拒绝空跑")

    # 整轮共用一份数据上下文：配置读一次、事件流解析并推导一次、时钟取一次。
    # 每个周期各读一遍不会得到不同答案，只会得到 3 个不同的 runId。
    if ctx is None:
        import data_ctx
        ctx = data_ctx.RoundContext(date)

    watch_state = active_watch_state(ctx)
    per_level = {}
    for lv in levels:
        # coverage=False：逐周期的对账结果会被下面的合并逻辑整体丢掉
        # （level_* 三条全部过滤），跑它只是 3 × 81 次白探。
        per_level[lv] = build(lv, date, ctx, coverage=False, watch_state=watch_state)

    # ---- 合并 ----
    facts, signals, decisions, anomalies = [], [], [], []
    seen_anomaly = set()
    for lv in levels:
        b = per_level[lv]
        facts.extend(b["facts"])
        signals.extend(b["signals"])
        decisions.extend(b["decisions"])
        # 逐周期的异常保留，但 level_* 类由 check_coverage 统一报，避免重复
        # 逐周期异常保留，但 level_* 类由 check_coverage 统一报（避免每周期重复一遍）。
        # 其余按 (kind, symbol, level) 去重——同一个事实不该在清单里出现两次。
        for a in b["anomalies"]:
            if a.get("kind") in ("level_partial", "level_missing"):
                continue
            # 按 (kind, symbol) 去重，**不带 level**：
            # 同一只票同一件事在多个周期各报一次只是噪音，周期信息在 detail 里能看出来。
            # 例外：symbol=None 的周期级异常必须带 level——
            # 那是各周期独立的事实，按 (kind, None) 去重会只留一条、丢掉别的周期。
            sym = a.get("symbol")
            key = (a.get("kind"), sym, a.get("level")) if sym is None else (a.get("kind"), sym)
            if key not in seen_anomaly:
                seen_anomaly.add(key)
                anomalies.append(a)

    # 全局只有一份的那几块（state / params / 展示用默认值）取默认周期那份，
    # 不能让每个周期各报一个。
    main = per_level.get(settings.default_level()) or per_level[levels[0]]
    latest_all = max((b["as_of"] for b in per_level.values() if b["as_of"]),
                     default=None)

    # 跨周期对账：这是 build_levels 独有的（单周期 build 也会跑，
    # 但只有合并时"我要的周期 vs 我扫的周期"才有意义）
    scanned = {lv: len(per_level[lv]["facts"]) for lv in levels}
    for lv, n in scanned.items():
        if n == 0:
            anomalies.append({
                "kind": "level_not_scanned", "level": lv,
                "detail": "意图要求 %s，本轮扫出 0 条 Fact" % lv})
    anomalies.extend(decide_mod.check_coverage(ctx, levels))

    # ---- 多周期共振（并列计数，2026-12-05 用户定的口径）----
    # **从事实表数，不重算 CD。**
    #
    # 口径：窗口 = 5 个交易日（时间跨度固定，根数按周期换算：日5 / 30m65 / 周1）。
    # CD 平均 65 根才出现一次，只看最后一根会漏掉 92% 的情况
    # （实测 122 只日线：最后一根命中 2 只，5 日内命中 14 只，差 7 倍）。
    #
    # 数据来源：事实表里每根 Bar 都有 cdBuy / cdSell。
    # 这里只做一件事：对每个周期，看最近 N 根里有没有 true。
    # 不读 K 线、不跑公式、不另存"窗口命中"字段。
    # 共振统计的周期 = **事实表里有数据的全部周期**，不是意图里要判定的那几个。
    #
    # 为什么（2026-12-05 修）：
    # 原来用 `levels`（意图里的 daily/30m/weekly），于是 4h/2h 明明有 82 只
    # 的历史事实，却不参与共振——BTBT 在 daily 和 4h 都出 CD，只能算出 1 级。
    # 共振问的是"几个周期在说同一件事"，事实表里有几个周期就该数几个；
    # 意图只决定"哪些周期要做开平仓判定"，两件事不一样。
    resonance_map = {}
    have_facts = ctx.fact_levels              # L2 回答"我算过哪些周期"
    scan_levels = [lv for lv in periods.order(periods.KNOWN) if lv in have_facts]
    all_syms = sorted(ctx.watch_symbols)

    # **每个 (symbol, level) 只读一次文件。**（2026-12-05 修，原来慢 6 倍）
    #
    # 原写法在 direction 和 level 两层循环里各读一遍：
    #   82 只 × 5 周期 × 2 方向 = 820 次 read_facts
    # 而 read_facts 每次都 `json.loads` 整个文件（30m 一只 1000+ 行）。
    # 实测 4.3 秒全花在这里，且解析出的内容是重复的。
    #
    # 现在先按 (sym, lv) 读一次、算出"这个周期窗口内有没有买/卖"，
    # 再组装共振。读取次数降到 82 × 5 = 410 次，且每次只算一遍。
    for sym in all_syms:
        # 窗口口径的 owner 是 `ctx.window_hits()`：这里只负责按级别拼结果。
        hits = {lv: ctx.window_hits(lv, sym) for lv in scan_levels}
        resonance_map[(sym, "buy")] = [lv for lv in scan_levels if hits[lv][0]]
        resonance_map[(sym, "sell")] = [lv for lv in scan_levels if hits[lv][1]]

    # 回填共振级到观察池和 fresh_cd。
    # 为什么在这里回填而不是在 build() 里算：单周期 build() 看不到别的周期，
    # 只有 build_levels() 汇总后才知道"有几个周期在共振"。
    # 注意这是**内存里的 state**，落盘靠 watch_add 事件里的 resonance 字段。
    # **每个周期的观察池都要回填，不只 main（默认周期）。**
    # 原来只填 main["state"]["watchlist"]，而 CD 入池常常发生在 weekly/30m，
    # 那些项永远拿不到共振级 → 账本里写成 null → 页面显示"算不出"。
    # 而共振明明算得出来（resonance_map 有 60 条非空）。
    for lv, pb in per_level.items():
        for w in pb["state"]["watchlist"]:
            if w.get("direction") != "buy":
                continue
            hit = resonance_map.get((w["symbol"], "buy"))
            if hit is not None:
                w["resonance"] = len(hit)
    for s_ in [x for b in per_level.values() for x in b["fresh_cd"]]:
        hit = resonance_map.get((s_.symbol, "buy"))
        if hit is not None:
            s_.resonance = len(hit)

    # ---- CD 入池（**所有周期算完、共振也算完之后**）----
    #
    # 顺序很关键（2026-12-05 修）：
    #   ① 先算共振（它只看事实表，不依赖观察池）
    #   ② 再入池，入池时**顺手把共振级写进 Signal**
    # 原来入池在共振之前，于是新入池的票 resonance 全是 None，
    # 账本里写 null，页面显示"算不出"——而共振明明算得出来。
    #
    # 入池看的是**每个周期自己的 5 日窗口**，不是"今天这一根"：
    # CD 平均 65 根才出现一次，只看最后一根会漏掉 92% 的信号。
    main_state = main["state"]
    latest_all = max((b["as_of"] for b in per_level.values() if b["as_of"]), default=None)
    fresh_cd = new_cd_signals(ctx, main_state, latest_all, levels=levels)
    for s_ in fresh_cd:
        hit = resonance_map.get((s_.symbol, "buy"))
        if hit is not None:
            s_.resonance = len(hit)
    merge_into_watchlist(main_state, fresh_cd, ctx.observed_at, resonance_map)
    # 不需要再"同步给每个周期"：整轮只有一份 state（ctx.state），
    # 入池写进 main_state 就等于写进了所有周期看到的那个池子。

    return {
        "params": main["params"], "version": main["version"],
        "concepts": main["concepts"],
        "facts": facts, "signals": signals, "decisions": decisions,
        "state": main["state"], "expired_watch": main["expired_watch"],
        "observed_at": main["observed_at"], "today": main["today"],
        "fresh_cd": fresh_cd,
        "fact_index": {key: fact for b in per_level.values()
                       for key, fact in b["fact_index"].items()},
        "as_of": latest_all, "latest": latest_all,
        "runId": main["runId"],
        "scope": "+".join(sorted({b["scope"] for b in per_level.values()})),
        "levels": levels,
        "resonance": resonance_map,   # {(symbol, direction): [命中的周期]}
        # gaps 按周期合并：{symbol: reason}，跨周期同名会覆盖，
        # 所以键里带 level 前缀，避免 daily 的缺口把 weekly 的盖掉。
        "gaps": {"%s:%s" % (lv, sym): why
                 for lv, b in per_level.items()
                 for sym, why in (b["gaps"] or {}).items()},
        "perLevel": {lv: {"facts": len(b["facts"]),
                          "signals": len(b["signals"]),
                          "asOf": b["as_of"],
                          "gaps": b["gaps"]}
                     for lv, b in per_level.items()},
        "anomalies": anomalies,
    }


def fill_facts(ctx, symbols=None):
    """判定前先把事实表补齐——这是「执行扫描」按钮的完整链路。

    `symbols` 可选：给了就只补这几只（「补拉异常数据」按异常票单票补齐）；
    不给则补清单全部成员，与执行扫描一致。两种都是同一套 scan.fill。

    为什么必须在这里做（2026-12-05）：
    以前 run() 只写事件账本，事实表要另跑 CLI（scan.py --fill / store.archive_today）。
    结果前端点「执行扫描」后，事件写了、事实表还是空的，
    /api/overview 的 daily 里 watchlist / brief / recentDates 全依赖事实表 → 页面一片空。
    用户在页面上点了按钮，就该在页面上看到结果——不该再让他去命令行补一步。

    scan.fill() 自己判断全量/增量/跳过/报缺：看事实表有没有历史、
    缺不缺字段、最新一行是否落后。只补已收盘 Bar 中 latest 之后的新行，
    同 asOf 跳过；缺字段/短历史残表/周线表超前源都进 gap 显式暴露，
    不自动重建、不覆盖旧行。

    **扫哪些周期 = `settings.want_levels()` 全部周期。**
    2026-12-05 教训：用一份"要判定的周期"当回填范围，
    结果 4h/2h/60m 有 K 线却永远不进事实表，详情页切过去是空的。
    L1 没抓到的周期由 scan.fill 记缺口，不读原始 K 线目录判断范围。

    2026-12-06 起两侧对齐了：判定也是全部周期，不再有白名单。
    """
    want = settings.want_levels()
    written = 0
    # 日常补表只取 Watchlist。显式 symbols 用于临时补表，留下 Fact 不会
    # 把标的加入 Watchlist，也不会让后续默认扫描自动跟踪它。
    syms = list(symbols) if symbols is not None else ctx.watch_symbols
    # 清单全部成员（跨概念去重）——和抓数据用同一批；单票补齐时只处理指定几只。
    # Plan-only 5m formal history: the same REST fill path, no broader scan or screening.
    import trade_plans
    plan_symbols = sorted(set(syms).intersection(trade_plans.enabled(ctx)))
    targets = {lv: syms for lv in want}
    for lv in trade_plans.EXTRA_PERIODS:
        if plan_symbols and lv not in targets:
            targets[lv] = plan_symbols
    results = {}
    for lv, members in targets.items():
        if not members:
            continue
        r = scan.fill(lv, members)
        results[lv] = r
        written += r["written"]
        changed = bool(r["full"] or r["incr"])
        if changed:
            print("[事实表] %s 全量 %d / 增量 %d · 写入 %d 行"
                  % (lv, len(r["full"]), len(r["incr"]), r["written"]))
        if r["gap"]:
            items = list(r["gap"].items())
            sample = "，".join("%s=%s" % (sym, why) for sym, why in items[:5])
            print("[事实表] %s 缺口 %d 只：%s%s"
                  % (lv, len(items), sample, " …" if len(items) > 5 else ""))
    # 全部周期的 scan.fill 都写完后，再逐周期建缠论快照。
    for lv, r in results.items():
        if lv not in want:
            continue  # 5m display only; no formal screening snapshot outside default scope.
        changed = bool(r["full"] or r["incr"])
        snapshot = ctx.chanlun_screen(lv) or {}
        if (changed
                or set(snapshot.get("symbols") or {}) != set(ctx.watch_symbols)):
            _refresh_chanlun_screen(lv, ctx.watch_symbols, ctx)
    return written


def _refresh_chanlun_screen(level, symbols, ctx):
    """事实更新后重建该周期缠论快照（PLAN-32）。

    快照是 facts 的派生缓存；重建失败必须显式抛给调用方，并清掉该周期旧快照，
    避免旧命中被页面当成新事实。
    """
    import chanlun_screen
    try:
        out = chanlun_screen.build_level(level, symbols, ctx.chanlun_config)
    except Exception:
        try:
            os.remove(l2_out.chanlun_screen_path(level))
        except FileNotFoundError:
            pass
        raise
    print("[缠论快照] %s %d 只 · asOf %s"
          % (level, out["symbols"], out["asOf"]))
    return out


def _kline_script():
    import l2_in
    return os.path.join(l2_in.adapter_dir("futu-rest"), "kline.mjs")


def fetch(symbols, levels):
    """调 L1 的脚本抓 K 线。返回 {ok, periods, failed}。

    成败**不看退出码的细节、不解析日志文本**——只看进程是否报错，
    有没有新数据交给 `scan.fill` 去判断（它按 asOf 决定补哪几根或跳过，这是正常，不是失败）。
    """
    if not symbols or not levels:
        return {"ok": True, "periods": [], "failed": []}

    script = _kline_script()
    tmpdir = tempfile.mkdtemp(prefix="fetch-list-")
    failed = []
    try:
        list_path = os.path.join(tmpdir, "list.json")
        with open(list_path, "w", encoding="utf-8") as f:
            # 清单是一次性投影：交易清单是意图，落一份静态副本必然和它分叉。
            json.dump({"symbols": [{"code": s} for s in symbols]}, f)

        for lv in levels:
            proc = subprocess.run(
                ["node", script, "--list", list_path, "--period", lv],
                cwd=paths.ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace")
            if proc.returncode != 0:
                failed.append({"level": lv, "code": proc.returncode})
                print("[fetch] 抓数失败 %s（退出码 %d）" % (lv, proc.returncode),
                      file=sys.stderr)
    finally:
        import shutil
        shutil.rmtree(tmpdir, ignore_errors=True)

    return {"ok": not failed, "periods": list(levels), "failed": failed}



def prepare_round(ctx, level="all"):
    """补表后重建上下文，整轮共享同一份判定输入。"""
    written = fill_facts(ctx)
    store.clear_cache()
    import data_ctx
    fresh = data_ctx.RoundContext(ctx.date)
    b = fresh.build() if level == "all" else build(level, ctx=fresh)
    return fresh, b, written


def run(level="daily", write=False, date=None, limit=40):
    """非阻塞地执行一轮。round_lock 只当任务闸（防两次 run 同时跑），
    不承担事实表数据正确性（平铺单文件原子替换，无代发布/CAS）。"""
    with filelock.exclusive(paths.round_lock(), blocking=False):
        return _run(level, write, date, limit)


def _run(level="daily", write=False, date=None, limit=40):
    """跑一轮判定。

    level="all" → 全部周期（build_levels）。
    默认 "daily" 是为了保持"只跑一个周期"的快速验证能力。
    """
    # 先补齐事实表，再判定——build() 读的就是事实表。
    # dry-run 也补：不写事件账本，但事实表是"算过的数"，落盘不算判断。
    import data_ctx
    ctx = data_ctx.RoundContext(date)
    ctx, b, _written = prepare_round(ctx, level)
    params, state, decisions = b["params"], b["state"], b["decisions"]
    today, observed_at, as_of = b["today"], b["observed_at"], b["as_of"]
    gaps, facts = b["gaps"], b["facts"]

    if not facts:
        print("没有可判定的标的（缺口：%s）" % (gaps or "无"))
        return 1

    head = "=== %s 判定（%s）===" % (today, "写入" if write else "dry-run，未写事件")
    print(head)
    print("数据截止 %s · 参数 %s" % (as_of, b["version"]))
    print("观察池 %d 只（本轮新增 CD %d 只）" % (len(state["watchlist"]), len(b["fresh_cd"])))
    # 周期过期由下面「异常」段如实逐条列出（哪个周期、停在哪）。
    # 不再用整轮 latest 拼"全市场…本轮不开不平"——与事实矛盾且重复。
    print()

    if not decisions:
        print("（无任何动作：既没有要平的，也没有可开的）")

    opens = [d for d in decisions if d.action == "open"]
    closes = [d for d in decisions if d.action == "close"]
    skips = [d for d in decisions if d.action == "skip"]

    # 平仓 —— 最紧急，先看
    if closes:
        print("【平仓】%d 条" % len(closes))
        for d in closes[:limit]:
            print("  %-10s %-6s @ %.4f  %s" % (d.symbol, d.level, d.price, d.detail))
        print()

    # 开仓 —— 该做什么
    if opens:
        print("【开仓】%d 条" % len(opens))
        for d in opens[:limit]:
            extra = (" 概念=%s" % d.concept) if d.concept else ""
            print("  %-10s %-6s @ %.4f  %s%s" % (d.symbol, d.level, d.price, d.detail, extra))
        print()

    # 跳过 —— 为什么不
    if skips:
        by_reason = {}
        for d in skips:
            by_reason.setdefault(d.reason, []).append(d)
        print("【跳过】%d 条" % len(skips))
        for reason, items in sorted(by_reason.items(), key=lambda kv: -len(kv[1])):
            names = "、".join(x.symbol for x in items[:4])
            more = " 等" if len(items) > 4 else ""
            print("  %-18s %2d 只   %s%s" % (reason, len(items), names, more))
        print()

    print("汇总：开 %d / 平 %d / 跳过 %d"
          % (len(opens), len(closes), len(skips)))

    # 异常如实说（只显示，不处理）
    if b["anomalies"]:
        print()
        print("【异常】%d 项（只显示，不处理）" % len(b["anomalies"]))
        for a in b["anomalies"][:limit]:
            print("  %-20s %-10s %s" % (a.get("kind", "?"), a.get("symbol") or "",
                                        a.get("detail") or ""))
        if len(b["anomalies"]) > limit:
            print("  …… 另 %d 项" % (len(b["anomalies"]) - limit))

    # 缺口如实说。**只报真的缺口，不报"已实现的功能"**——
    # 文案过时比没文案更糟：它会让人以为系统还没做，去重写一遍。
    print()
    print("缺口：")
    none = True
    if b.get("resonance") is not None:
        hit = sum(1 for v in b["resonance"].values() if v)
        lvls = sorted({lv for v in b["resonance"].values() for lv in v})
        if hit:
            print("  · 共振已算：%d 条命中，涉及周期 %s"
                  % (hit, "/".join(lvls) or "无"))
            none = False
        else:
            print("  · 共振已算：本轮无任何周期命中 CD")
            none = False
    elif b.get("levels") and len(b["levels"]) > 1:
        print("  · 共振算不出：扫了 %d 个周期（%s），但事实表里没有任何 CD 记录"
              % (len(b["levels"]), "/".join(b["levels"])))
        none = False
    else:
        print("  · 共振算不出：本轮只扫了单周期（要 --level all 才能数跨周期）")
        none = False
    if gaps:
        print("  · %d 只标的本轮没算出（%s）" % (len(gaps), next(iter(gaps.values()))))
        none = False
    if none:
        print("  · 无")

    # ---------- 写入 ----------
    if not write:
        print()
        print("（dry-run：以上仅为判断。加 --write 才会落事件）")
        return 0

    return commit(b, ctx)


def close_event(b, d, ctx):
    params, today, observed_at, as_of = (b["params"], b["today"],
                                         b["observed_at"], b["as_of"])
    state = b["state"]
    pos = next((p for p in state["positions"] if p["tradeId"] == d.tradeId), None)
    f = b["fact_index"].get((d.symbol, d.level))
    qty = (pos or {}).get("qty") or 0
    entry = (pos or {}).get("entry") or 0
    hi, lo = closed_range(ctx, d.symbol, d.level,
                          (pos or {}).get("openDate") or today)
    entry_fee = (pos or {}).get("fee") or 0
    exit_fee = money.sell(params)
    return {
        "date": today, "type": "close", "symbol": d.symbol, "level": d.level,
        "price": d.price, "tradeId": d.tradeId, "qty": qty,
        "fee": exit_fee,
        # pnl 是**净额**：价差 × 股数 − 买入费 − 卖出费。
        # 平仓那一刻费率就冻在事件里，事后改配置不改历史。
        "pnl": round((d.price - entry) * qty - entry_fee - exit_fee, 2) if qty else None,
        "highSinceOpen": hi, "lowSinceOpen": lo,
        "maxGain": round((hi / entry - 1) * 100, 2) if (hi and entry) else None,
        "maxLoss": round((lo / entry - 1) * 100, 2) if (lo and entry) else None,
        "asOf": (f.asOf if f else as_of), "filledAt": observed_at,
        "reason": d.reason,
        "detail": d.detail or "收盘跌破蓝梯下沿",
        "signalAt": d.signalAt or (f.asOf if f else as_of),
        "runId": b["runId"],
    }


def watch_add_event(s, today):
    return {"date": today, "type": "watch_add", "symbol": s.symbol,
            "level": s.level, "cdDate": s.asOf[:10], "direction": "buy",
            "source": "cd",
            **({"resonance": s.resonance}
               if getattr(s, "resonance", None) is not None else {})}


def watch_remove_event(today, symbol, level, reason):
    return {"date": today, "type": "watch_remove", "symbol": symbol,
            "level": level, "reason": reason, "source": "user"}


def skipped_event(b, d):
    return {"date": b["today"], "type": "skipped", "symbol": d.symbol,
            "level": d.level, "reason": d.reason, "rank": d.rank,
            "quotaRemain": d.quotaRemain, "asOf": b["as_of"]}


def commit(b, ctx):
    """把一轮判定的结果写成事件。**账本的唯一写入口。**

    手动执行扫描与命令行共用事件组装和写入。

    顺序不可换：先把新 CD 落成 watch_add（入池），再执行判定结果。
    """
    params, state, decisions = b["params"], b["state"], b["decisions"]
    today, observed_at, as_of = b["today"], b["observed_at"], b["as_of"]

    written = {"open": 0, "close": 0, "skip": 0, "watch_add": 0,
               "watch_remove": 0, "deduped": 0}

    # 先移出过期入池，再写新 CD，持仓继续由独立的平仓链路管理。
    for w in b.get("expired_watch", []):
        ev = watch_remove_event(today, w["symbol"], w["level"], "CD 窗口已过期")
        ev["source"] = "auto"
        r = writer.append(ev)
        written["watch_remove"] += r["appended"]
        written["deduped"] += int(r["deduped"])

    # 先把新 CD 落成 watch_add（入池），再执行判定
    # 共振级已经在 build_levels 里回填到 **Signal 自己身上**（`s.resonance`）。
    # 不要去 state.watchlist 里找——那是**默认周期**的池子，
    # CD 入池常常发生在 weekly/30m，查不到就会写成 null，页面显示"算不出"。
    for s in b["fresh_cd"]:
        r = writer.append(watch_add_event(s, today))
        written["watch_add"] += r["appended"]
        written["deduped"] += 1 if r["deduped"] else 0

    for d in decisions:
        # not_in_pool / already_open 不是"放弃"，不写 skipped（审计第 5 条）
        if d.action == "skip" and d.reason not in SKIP_WRITE_REASONS:
            continue

        if d.action == "open":
            r = writer.append(open_event(b, d, source="auto"))
            written["open"] += r["appended"]
            written["deduped"] += 1 if r["deduped"] else 0
        elif d.action == "close":
            r = writer.append(close_event(b, d, ctx))
            written["close"] += r["appended"]
            written["deduped"] += 1 if r["deduped"] else 0
        else:
            r = writer.append(skipped_event(b, d))
            written["skip"] += r["appended"]
            written["deduped"] += 1 if r["deduped"] else 0

    print()
    print("已写入：入池 %d / 过期移出 %d / 开 %d / 平 %d / 跳过 %d（去重 %d）"
          % (written["watch_add"], written["watch_remove"], written["open"],
             written["close"], written["skip"], written["deduped"]))
    return written


def main():
    ap = argparse.ArgumentParser(description="执行一轮判定（默认 dry-run）")
    ap.add_argument("--level", default="daily",
                    choices=list(periods.order(periods.KNOWN)) + ["all"],
                    help='周期；all = 全部周期')
    ap.add_argument("--fetch", action="store_true", help="先同步 Watchlist 的行情")
    ap.add_argument("--write", action="store_true", help="真的写事件（默认只打印）")
    ap.add_argument("--date", default=None, help="指定交易日，默认今天（美东）")
    ap.add_argument("--limit", type=int, default=40)
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args()

    try:
        with filelock.exclusive(paths.round_lock(), blocking=False):
            return execute_args(args)
    except filelock.LockBusy:
        print("上一轮还在跑，稍后再试", file=sys.stderr)
        return 1


def execute_args(args):
    if args.fetch:
        import data_ctx
        ctx = data_ctx.RoundContext(args.date)
        result = fetch(ctx.watch_symbols, periods.order(periods.KNOWN))
        if not result["ok"]:
            return 1

    if args.json:
        import data_ctx
        ctx = data_ctx.RoundContext(args.date)
        b = (build_levels(ctx=ctx) if args.level == "all"
             else build(args.level, args.date, ctx))
        print(json.dumps({
            "date": b["today"],
            "paramsVersion": b["version"],
            "asOf": b["as_of"],
            "watchlist": b["state"]["watchlist"],
            "positions": b["state"]["positions"],
            "decisions": decide_mod.to_dicts(b["decisions"]),
            "anomalies": b["anomalies"],
            "gaps": {"symbols": b["gaps"]},
            "levels": b.get("levels"),
            "resonance": {"%s|%s" % k: v for k, v in (b.get("resonance") or {}).items()
                          if v},
        }, ensure_ascii=False, indent=2))
        return 0

    return _run(args.level, args.write, args.date, args.limit)


if __name__ == "__main__":
    sys.exit(main())
