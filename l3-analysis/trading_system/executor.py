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
import sys

import _boot_trading  # noqa: E402,F401  sys.path 只在这里设一次

import concepts
import constants
import decide as decide_mod
import money
import events
import bars as bar_io
import periods
import scan
import store
import timeutil
import writer

INDICES = constants.INDICES

# 只有"候选被放弃"才写 skipped（PRD 5.4）。
# not_in_pool / already_open / lifecycle_used 都是"本来就没资格"，不是排序后被放弃；
# 写进去会把真正被额度挡掉的几条淹掉——那些才是"如果额度够就会买"的样本。
SKIP_WRITE_REASONS = ("quota_insufficient", "concept_limit", "no_cash")


def _days(a, b):
    """[转发] "差几天"的 owner 在 timeutil。算不出来按 0 天显示。"""
    return timeutil.days_between(a, b) or 0


def _lag_min(signal_at, observed_at):
    """[转发] 账本要记晚醒了多久，owner 在 timeutil。"""
    return timeutil.lag_min(signal_at, observed_at)


def breach_state(facts):
    """大盘破位情况。

    缺指数时按**最坏情况**计（当成它也跌破）并报异常：
    缺的那只正好是跌破的那只，4/4 会被算成 3/4，额度从 0 变成 25%（审计第 7 条）。
    宁可少开，不可多开。
    """
    seen = {f.symbol: f.position for f in facts if f.symbol in INDICES}
    missing = [s for s in INDICES if s not in seen]
    return {
        "actual": sum(1 for s in INDICES if seen.get(s) == 0),
        "effective": sum(1 for s in INDICES if seen.get(s) == 0) + len(missing),
        "found": len(seen),
        "missing": missing,
    }


def closed_range(symbol, level, since_date):
    """持有期最高/最低，用于 close 事件冻结统计。"""
    bars, gap = bar_io.load_bars(symbol, level)
    if gap:
        return None, None
    highs = [b["high"] for b in bars if b["ts"][:10] >= since_date]
    lows = [b["low"] for b in bars if b["ts"][:10] >= since_date]
    if not highs:
        return None, None
    return max(highs), min(lows)


def new_cd_signals(signals, state, latest):
    """本轮新出现的 cd_buy（用来入池）。cd_sell 不入池——它只属于做空链。

    落后的 CD 不入池：数据停在 11-27 的票，那个 CD 不是"今天的新信号"（审计第 3 条）。
    """
    existing = {(w["symbol"], w["level"]) for w in state["watchlist"]}
    out = []
    for s in signals:
        if s.kind != "cd_buy":
            continue
        if decide_mod.lagging(s, latest):
            continue
        if (s.symbol, s.level) in existing:
            continue
        out.append(s)
        existing.add((s.symbol, s.level))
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


def collect_anomalies(facts, state, breach, params, latest, mstale,
                      out_of_scope=(), missing_files=()):
    """把"数据没到"如实收集。只记录，不处理（架构 3.9）。"""
    out = list(state.get("anomalies") or [])

    # 清单外文件：磁盘上有、但 L1 不再抓的旧文件。汇总成一条，不逐只刷屏——
    # 十几条"常态异常"会让人三天后开始无视异常清单，那这个出口就废了。
    if out_of_scope:
        sample = "、".join(sorted(out_of_scope)[:3])
        more = " 等" if len(out_of_scope) > 3 else ""
        out.append({
            "kind": "out_of_scope", "symbol": None, "level": "daily",
            "detail": "%d 只磁盘有 K 线但不在标的清单，未参与扫描（%s%s）"
                      % (len(out_of_scope), sample, more),
        })

    if missing_files:
        out.append({
            "kind": "missing_data", "symbol": None, "level": "daily",
            "detail": "清单里 %d 只没有 K 线文件（%s）"
                      % (len(missing_files), "、".join(sorted(missing_files)[:3])),
        })

    for sym in breach["missing"]:
        out.append({
            "kind": "missing_index", "symbol": sym, "level": "daily",
            "detail": "四指数缺一只，破位数按最坏情况计",
        })

    if mstale:
        # 全场一起过期时没有任何个股"落后"，必须单独留痕
        out.append({
            "kind": "market_stale", "symbol": None, "level": "daily",
            "detail": "全市场最新 Bar 停在 %s，超过 %s 天，本轮不开不平"
                      % ((latest or "?")[:10], params.get("staleDaysLimit")),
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

    # 有持仓、但这一轮根本没算出 Fact（文件丢了 / 清单调走了）。
    # 平仓循环对这种情况是 skip，如果这里也不报，那笔仓位就静默卡死——
    # 这是"缺口不留痕"，比算错更严重。
    have = {(f.symbol, f.level) for f in facts}
    for p in state["positions"]:
        if (p["symbol"], p["level"]) in have:
            continue
        out.append({
            "kind": "position_no_bar", "symbol": p["symbol"], "level": p["level"],
            "detail": "持仓 %s，但本轮没有该级别的 Bar：不猜价、不平仓，需人工确认"
                      % (p.get("tradeId") or ""),
        })
    return out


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
    w = next((x for x in b["state"]["watchlist"]
              if x["symbol"] == d.symbol and x["level"] == d.level), None)
    qty = round(params["positionSize"] / d.price, 6) if d.price else 0

    # signalAt 与 lagMin 必须用同一个值。原来 signalAt 有回退、lagMin 没有，
    # Decision.signalAt 为空时会出现"signalAt 有值、lagMin=None"的自相矛盾。
    signal_at = d.signalAt or (f.asOf if f else b["as_of"])

    return {
        "date": b["today"], "type": "open", "symbol": d.symbol, "level": d.level,
        "price": d.price, "qty": qty, "amount": params["positionSize"],
        # ---------- 为什么买 ----------
        # 账本上"连个买入理由都没有"就是缺这几个字段。
        # reason 是判定给的原因码（cross_up），detail 是人话（CD 日 · 共振级）。
        "reason": d.reason, "detail": d.detail or "",
        # 账本要算"观察天数 = 开仓日 − CD日"，不落下来事后就补不出来
        "cdDate": (w or {}).get("cdDate"),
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
        # 同一个 tick 内数值相同但语义不同——事件上只留 filledAt 一个名字。
        "filledAt": b["observed_at"],
        "signalAt": signal_at,
        "lagMin": _lag_min(signal_at, b["observed_at"]),
        "resonance": d.resonance, "concept": d.concept,
        # 哪一次运行写进来的（run-YYYYMMDD-HHMMSS）。没有它，事后分不清
        # 这笔是机器人 16:05 那轮开的，还是人在页面上点的。
        "runId": b["runId"],
        "source": source,
    }


def build(level="daily", date=None):
    """跑完一轮的全部中间结果。

    run() 和 --json 共用这一个函数：两条路径各跑一遍的话，
    同一时刻会得到不同结论（审计第 8 条）。
    """
    params, version = decide_mod.load_params()
    concept_index = concepts.symbol_index()

    observed_at = timeutil.now_iso()
    today = date or observed_at[:10]
    run_id = "run-%s-%s" % (observed_at[:10].replace("-", ""),
                            observed_at[11:19].replace(":", ""))

    # 扫描范围 = 清单 ∪ 持仓 ∪ 观察池。
    # 只按清单扫的话，清单调整后持仓票会拿不到 Fact → 平仓循环 skip → 永远平不掉，
    # 而且不会报错（"缺口不留痕"）。持仓必须在扫描范围内，这是硬约束。
    state = events.derive()
    # 清单是 L3 的意图，由 L3 自己读；L2 的 scan 只做"你点的这些磁盘上有没有"。
    want_codes = decide_mod.watch_symbols()
    symbols, out_of_scope, missing_files = bar_io.scope_info(level, want_codes)
    scope_source = "watchlist" if want_codes else "empty_watchlist"
    held = {p["symbol"] for p in state["positions"] if p["level"] == level}
    watched = {w["symbol"] for w in state["watchlist"] if w["level"] == level}
    extra = sorted((held | watched) - set(symbols))
    scan_list = list(symbols) + extra
    if extra:
        scope_source = scope_source + "+holdings"

    facts, signals, gaps = scan.scan_all(level, symbols=scan_list)
    breach = breach_state(facts)

    # 补扫进来的票不算"清单外"——它们确实参与了扫描
    scanned = set(scan_list)
    out_of_scope = [s for s in out_of_scope if s not in scanned]

    latest = decide_mod.market_latest(facts)
    mstale = decide_mod.market_stale(latest, observed_at, params)

    # 0. CD 先入池（只 buy；由 cd 触发，source=cd）
    fresh_cd = new_cd_signals(signals, state, latest)
    merge_into_watchlist(state, fresh_cd, observed_at, None)

    decisions = decide_mod.decide(
        date=today, facts=facts, signals=signals, state=state,
        params=params, breach_count=breach["effective"], concepts=concept_index,
        observed_at=observed_at)

    return {
        "params": params, "version": version, "concepts": concept_index,
        "facts": facts, "signals": signals, "gaps": gaps, "state": state,
        "breach": breach, "observed_at": observed_at, "today": today,
        "fresh_cd": fresh_cd, "decisions": decisions,
        "fact_index": {(f.symbol, f.level): f for f in facts},
        "as_of": latest, "latest": latest, "marketStale": mstale,
        "runId": run_id, "scope": scope_source,
        # L3 的对账结果也要进异常清单：L1 没有这个周期 / 只覆盖了一部分。
        # 不合并的话，"30m 只有 4 只"这件事在系统里没有任何一个地方知道。
        "anomalies": collect_anomalies(facts, state, breach, params, latest, mstale,
                                       out_of_scope, missing_files)
                     + decide_mod.check_coverage(),
    }


def build_levels(levels=None, date=None):
    """按**意图里的全部周期**跑一轮，返回合并结果。

    为什么需要它（2026-12-05）：
    `config/intent.json` 说 `wantLevels = ["daily","30m","weekly"]`，
    但 `build()` 只接受一个 level。结果是**对账和执行脱节**：
    `check_coverage()` 能报"30m 覆盖 4/81"，但执行层从不真的去扫那 4 只。
    意图说了要做，动作没做，而系统里只有一条"覆盖率不足"的异常——
    没人知道是"L1 没数据"还是"我们压根没扫"。

    现在把两者接上：`build_levels()` 读意图 → 逐周期 `build()` → 合并。

    **不改 `build(level)` 的签名**：页面按 level 查询要用单周期版本，
    而且 `build()` 是"跑一个周期"的原语，遍历是编排层的事。

    合并规则：
      facts / signals  直接拼起来（带 level 字段，天然不冲突）
      decisions        按周期分别判定后拼起来
      anomalies        合并 + 跨周期对账（check_coverage 只在合并时跑一次）
      breach           只用 defaultLevel 的破位（额度是全局的，不能按周期各算一份）
      as_of            取所有周期里最新的那个（页面显示"数据截止"）
    """
    levels = list(levels or decide_mod.want_levels())
    if not levels:
        raise ValueError("意图里没有任何周期，拒绝空跑")

    per_level = {}
    for lv in levels:
        per_level[lv] = build(lv, date)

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
            if a.get("kind") in ("level_partial", "level_derived", "level_missing"):
                continue
            # 按 (kind, symbol) 去重，**不带 level**：
            # weekly 是从 daily 派生的，daily 落后时 weekly 必然也落后，
            # 同一只票同一件事报两次只是噪音。周期信息在 detail 里能看出来。
            key = (a.get("kind"), a.get("symbol"))
            if key not in seen_anomaly:
                seen_anomaly.add(key)
                anomalies.append(a)

    # 破位与额度是**全局**的：用 defaultLevel 算一次，不能让每个周期各报一个
    main = per_level.get(decide_mod.default_level()) or per_level[levels[0]]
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
    anomalies.extend(decide_mod.check_coverage(want=levels))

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
    resonance_map = {}
    scan_levels = [lv for lv in levels if per_level[lv]["facts"]]
    all_syms = sorted({f.symbol for b in per_level.values() for f in b["facts"]})
    for sym in all_syms:
        for direction, field in (("buy", "cdBuy"), ("sell", "cdSell")):
            hit_levels = []
            for lv in scan_levels:
                n = periods.bars_per_5_days(lv)
                window = store.read_facts(lv, sym)[-n:]
                if any(f.get(field) for f in window):
                    hit_levels.append(lv)
            resonance_map[(sym, direction)] = hit_levels

    # 回填共振级到观察池和 fresh_cd。
    # 为什么在这里回填而不是在 build() 里算：单周期 build() 看不到别的周期，
    # 只有 build_levels() 汇总后才知道"有几个周期在共振"。
    # 注意这是**内存里的 state**，落盘靠 watch_add 事件里的 resonance 字段。
    for w in main["state"]["watchlist"]:
        if w.get("direction") != "buy":
            continue
        hit = resonance_map.get((w["symbol"], "buy"))
        if hit is not None:
            w["resonance"] = len(hit)
    for s_ in [x for b in per_level.values() for x in b["fresh_cd"]]:
        hit = resonance_map.get((s_.symbol, "buy"))
        if hit is not None:
            s_.resonance = len(hit)

    return {
        "params": main["params"], "version": main["version"],
        "concepts": main["concepts"],
        "facts": facts, "signals": signals, "decisions": decisions,
        "state": main["state"],
        "breach": main["breach"],
        "observed_at": main["observed_at"], "today": main["today"],
        "fresh_cd": [s for b in per_level.values() for s in b["fresh_cd"]],
        "fact_index": {(f.symbol, f.level): f for f in facts},
        "as_of": latest_all, "latest": latest_all,
        "marketStale": any(b["marketStale"] for b in per_level.values()),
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


def run(level="daily", write=False, date=None, limit=40):
    """跑一轮判定。

    level="all" → 按 `intent.json` 的 wantLevels 逐周期跑（build_levels）。
    默认 "daily" 是为了保持"只跑一个周期"的快速验证能力。
    """
    if level == "all":
        b = build_levels(None, date)
    else:
        b = build(level, date)
    params, state, decisions = b["params"], b["state"], b["decisions"]
    today, observed_at, as_of = b["today"], b["observed_at"], b["as_of"]
    breach, gaps, facts = b["breach"], b["gaps"], b["facts"]

    if not facts:
        print("没有可判定的标的（缺口：%s）" % (gaps or "无"))
        return 1

    head = "=== %s 判定（%s）===" % (today, "写入" if write else "dry-run，未写事件")
    print(head)
    print("数据截止 %s · 参数 %s · 破位 %d/%d%s · 额度比例 %.0f%%"
          % (as_of, b["version"], breach["effective"], len(INDICES),
             ("（缺 %s，按最坏计）" % "、".join(breach["missing"])) if breach["missing"] else "",
             decide_mod.quota_ratio(breach["effective"], params) * 100))
    print("观察池 %d 只（本轮新增 CD %d 只）" % (len(state["watchlist"]), len(b["fresh_cd"])))
    if b["marketStale"]:
        print("全市场数据停在 %s，超过 %s 天：本轮不开不平，只留异常"
              % ((b["latest"] or "?")[:10], params.get("staleDaysLimit")))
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

    # 缺口如实说
    print()
    print("缺口：")
    # 共振级：多周期数据已经有了（--level all 会扫），缺的是**算法**。
    # 文案要如实说"算法没写"，不能说"数据没有"——那是两回事。
    if b.get("levels") and len(b["levels"]) > 1:
        print("  · 共振级算法未实现：已扫 %d 个周期（%s），但跨周期联算函数不存在；"
              "账本显示「算不出」而非 1 级" % (len(b["levels"]), "/".join(b["levels"])))
    else:
        print("  · 共振级算不出：本轮只扫了单周期，跨周期联算函数也不存在")
    if gaps:
        print("  · %d 只标的本轮没算出（%s）" % (len(gaps), next(iter(gaps.values()))))

    # ---------- 写入 ----------
    if not write:
        print()
        print("（dry-run：以上仅为判断。加 --write 才会落事件）")
        return 0

    written = {"open": 0, "close": 0, "skip": 0, "watch_add": 0, "deduped": 0}

    # 先把新 CD 落成 watch_add（入池），再执行判定
    for s in b["fresh_cd"]:
        r = writer.append({
            "date": today, "type": "watch_add", "symbol": s.symbol, "level": s.level,
            "cdDate": s.asOf[:10], "direction": "buy", "source": "cd",
            # 共振级随事件落盘：它是"当时算出来的强度"，事后要能追溯。
            # 算不出就不写这个字段，不填 1。
            **({"resonance": w.get("resonance")}
               if w.get("resonance") is not None else {}),
        })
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
            pos = next((p for p in state["positions"] if p["tradeId"] == d.tradeId), None)
            f = b["fact_index"].get((d.symbol, d.level))
            qty = (pos or {}).get("qty") or 0
            entry = (pos or {}).get("entry") or 0
            hi, lo = closed_range(d.symbol, d.level, (pos or {}).get("openDate") or today)
            entry_fee = (pos or {}).get("fee") or 0
            exit_fee = money.sell(params)
            r = writer.append({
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
                "reason": "break_down",
                "detail": d.detail or "收盘跌破蓝梯下沿",
                "signalAt": d.signalAt or (f.asOf if f else as_of),
                "runId": b["runId"],
            })
            written["close"] += r["appended"]
            written["deduped"] += 1 if r["deduped"] else 0
        else:
            r = writer.append({
                "date": today, "type": "skipped", "symbol": d.symbol, "level": d.level,
                "reason": d.reason, "rank": d.rank,
                "quotaRemain": d.quotaRemain, "asOf": as_of,
            })
            written["skip"] += r["appended"]
            written["deduped"] += 1 if r["deduped"] else 0

    print()
    print("已写入：入池 %d / 开 %d / 平 %d / 跳过 %d（去重 %d）"
          % (written["watch_add"], written["open"], written["close"], written["skip"], written["deduped"]))
    return 0


def main():
    ap = argparse.ArgumentParser(description="执行一轮判定（默认 dry-run）")
    ap.add_argument("--level", default="daily",
                    choices=list(scan.LEVELS) + ["all"],
                    help='周期；all = 按 intent.json 的 wantLevels 全跑')
    ap.add_argument("--write", action="store_true", help="真的写事件（默认只打印）")
    ap.add_argument("--date", default=None, help="指定交易日，默认今天（美东）")
    ap.add_argument("--limit", type=int, default=40)
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args()

    if args.json:
        b = build_levels(None, args.date) if args.level == "all" else build(args.level, args.date)
        print(json.dumps({
            "date": b["today"],
            "paramsVersion": b["version"],
            "asOf": b["as_of"],
            "breach": b["breach"],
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

    return run(args.level, args.write, args.date, args.limit)


if __name__ == "__main__":
    sys.exit(main())
