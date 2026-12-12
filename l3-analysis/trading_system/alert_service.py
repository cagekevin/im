"""告警：数据驱动的**信号推送器**（PLAN-13）。

它只回答"要不要通知用户"，不回答"要不要交易"。结构上只读事实/live、
不写账本、不进判定：不 import decide / executor / ledger / read_model。
两个数据出口各调一次 `evaluate()`（tick._round commit 后、_opend_kline_tick
写 live_state 后），没有自己的 timer。

**时间口径（最容易错的一处）**：跨周期对齐与去重都锚定"那根轴 Bar 的 ts"。
REST 行的 ts 是 `asOf`（美东 ISO）；live 行的 ts 必须用 `bars.bar_as_of()`
把 `time_key`（UTC 毫秒）转成同形的美东 ISO。live 的 `fact.asOf` 被 app.py
换成了 fetched_at（每分钟变），拿它对齐/去重会每分钟重推——不许用。
"""
import _boot_trading  # noqa: E402,F401  sys.path 只 here 设一次

import json  # noqa: E402
import os  # noqa: E402
import sys  # noqa: E402

import atomic_json  # noqa: E402
import bars  # noqa: E402  bar_as_of：live time_key → 美东 ISO 的唯一转换
import l2_out  # noqa: E402  row_of：Fact → 事实表同形 dict
import live_state  # noqa: E402  server/ 下的 live 内存 store
import metrics  # noqa: E402  L2 可选指标登记（白名单派生用）
import notify_discord  # noqa: E402  send(embeds, cfg)
import paths_l3 as paths  # noqa: E402
import periods  # noqa: E402  bars_per_day / bars_per_5_days
import scan  # noqa: E402  signal_rules：唯一信号规则（cross_up 判定用它）
import timeutil  # noqa: E402

# field 白名单从 Fact 派生（PLAN-24 §2.4）：L2 加指标只动 L2 三步，告警零改动。
# CORE_FIELDS = Fact 里的字段（l2_out 自动派生）；metrics.ALL = 可选指标。
# 不硬编码第二份清单——那是改一处漏一处的分叉源。
FIELDS = (frozenset(l2_out.CORE_FIELDS) | frozenset(metrics.ALL)) - frozenset(
    ("symbol", "level", "asOf", "bars"))  # 元数据不是信号字段
BOOL_FIELDS = frozenset(("blueOverYellow", "cdBuy", "cdSell"))
OPS = frozenset(("==", "!=", ">", "<", ">=", "<="))
SEEN_DAYS = 7
STATE_VERSION = 1


def _log(msg):
    print("[告警] " + str(msg), file=sys.stderr)


# ---------------------------------------------------------------------------
# 规则 / 状态 读写（缺文件、坏文件的默认行为在 evaluate 里定死）
# ---------------------------------------------------------------------------

def _read_rules(path):
    """读规则文件。不存在 / 解析失败 → 返回 None（调用方跳过本轮）。"""
    doc = atomic_json.read_json(path, default=None)
    if not isinstance(doc, dict):
        return None
    rules = doc.get("rules")
    if not isinstance(rules, list):
        return None
    return rules


def _read_state(path):
    """读状态文件。不存在 / 坏了 → None：总开关视为关（§六）。"""
    return atomic_json.read_json(path, default=None)


def _write_state(path, enabled, rules_state):
    doc = {"version": STATE_VERSION, "enabled": bool(enabled), "rules": rules_state}
    atomic_json.write_json(path, doc)


def _is_date(text):
    """`YYYY-MM-DD`。用 split 判，不用正则（全仓零正则）。"""
    if not isinstance(text, str):
        return False
    p = text.split("-")
    if len(p) != 3 or len(p[0]) != 4 or len(p[1]) != 2 or len(p[2]) != 2:
        return False
    if not (p[0].isdigit() and p[1].isdigit() and p[2].isdigit()):
        return False
    return 1 <= int(p[1]) <= 12 and 1 <= int(p[2]) <= 31


def _valid_rule(rule):
    """校验规则。返回 (name, scope, conds, match, window, group, why, days, start_date) 或 None。

    scope      = ("all",None)/("symbols",[..])/("concept",名)——互斥，不写=全清单
    window     = "day"（当天事件/状态）或 "5day"（5 日窗口，bars_per_5_days）
    conds      = 每个条件二选一：field/op/value 或 event（"cross_up"）
    group      = None（逐票）或 {"min": 数字/比例/"all"}（多票累计共振）
    days/start = 有限交易日观察窗，二者必须同时给、互斥 window、条件只能是 daily。
                 "交易日" = 事实表里有已收盘日线的那天，不查日历（仓库没有日历文件）。
    """
    if not isinstance(rule, dict):
        return None
    name = rule.get("name")
    if not isinstance(name, str) or not name.strip():
        return None
    if rule.get("enabled") is False:
        return None

    # scope：symbols 与 concept 互斥，只能写一个
    has_syms = "symbols" in rule
    has_concept = "concept" in rule
    if has_syms and has_concept:
        return None
    if has_syms:
        syms = rule["symbols"]
        if (not isinstance(syms, list) or not syms
                or any(not isinstance(s, str) or not s.strip() for s in syms)):
            return None
        scope = ("symbols", list(syms))
    elif has_concept:
        concept = rule["concept"]
        if not isinstance(concept, str) or not concept.strip():
            return None
        scope = ("concept", concept)
    else:
        scope = ("all", None)

    # window：day=当天（bars_per_day）/ 5day=5 日窗口（bars_per_5_days）
    window = rule.get("window", "day")
    if window not in ("day", "5day"):
        return None

    # group：多票累计共振。min = 正整数 / 0<比例<1 / "all"
    group = rule.get("group")
    if group is not None:
        if not isinstance(group, dict) or set(group) != {"min"}:
            return None
        mn = group["min"]
        if isinstance(mn, bool) or not isinstance(mn, (int, float, str)):
            return None
        if isinstance(mn, str) and mn != "all":
            return None
        if isinstance(mn, (int, float)) and mn <= 0:
            return None
        group = {"min": mn}

    # why：用户为什么盯这条（留档原话 + 推送时展示的精炼原因）。可选。
    # 只校验形状，内容不在这里编——brief 由配规则的人精炼后写进来。
    why = rule.get("why")
    if why is not None:
        if not isinstance(why, dict) or not isinstance(why.get("brief"), str) or not why["brief"].strip():
            return None
        if "notedAt" in why and not isinstance(why["notedAt"], str):
            return None
        if "quote" in why and not isinstance(why["quote"], str):
            return None
        why = {"brief": why["brief"].strip(),
               "notedAt": why.get("notedAt", ""),
               "quote": why.get("quote", "")}

    match = rule.get("match", "all")
    if match not in ("all", "any"):
        return None
    conds = rule.get("conditions")
    if not isinstance(conds, list) or not conds:
        return None
    clean = []
    for c in conds:
        if not isinstance(c, dict):
            return None
        level = c.get("level")
        if not isinstance(level, str):
            return None
        # 周期名必须是 periods 认识的；没抓到数据另算（求值跳过），这里只认语法。
        try:
            periods.bars_per_day(level)
        except (TypeError, ValueError):
            return None

        has_event = "event" in c
        has_field = "field" in c
        if has_event == has_field:  # 二选一，不能都有或都没有
            return None
        if has_event:
            if c["event"] != "cross_up":  # 目前只开放 cross_up
                return None
            clean.append({"level": level, "event": "cross_up"})
            continue

        field, op, value = c.get("field"), c.get("op"), c.get("value")
        if field not in FIELDS or op not in OPS:
            return None
        if isinstance(value, bool) != (field in BOOL_FIELDS):
            return None
        if not isinstance(value, (bool, int, float)):
            return None
        clean.append({"level": level, "field": field, "op": op, "value": value})

    # 有限交易日观察窗：days + startDate 必须同时给，互斥 window。
    # 条件只能是 daily——"交易日"是日线独有的粒度，别的周期没有"天"的语义。
    days = rule.get("days")
    start = rule.get("startDate")
    if (days is None) != (start is None):
        return None
    if days is not None:
        if isinstance(days, bool) or not isinstance(days, int) or days <= 0:
            return None
        if not _is_date(start):
            return None
        # days 自己就是窗口，不跟 5day 并存（两个窗口 = 分叉）。
        # 显式写默认的 day 和没写是一回事，不因此废掉规则——那是给人挖的坑。
        if "window" in rule and rule["window"] != "day":
            return None
        if any(c["level"] != "daily" for c in clean):
            return None

    return name, scope, clean, match, window, group, why, days, start


# ---------------------------------------------------------------------------
# 窗口与跨周期对齐
# ---------------------------------------------------------------------------

def _window(ctx, level, sym, n):
    """一个周期一个票的窗口：REST 历史末 n 根 + 盘中未收盘那根（若有）。

    返回 (rows, live_ts)：rows 是与 ctx.facts() 同形的 dict 列表（按 ts 升序），
    live_ts 是并入的那根 live Bar 的 ts（没有则 None）。
    """
    rows = [dict(r) for r in ctx.facts(level, sym)]
    live_ts = None
    entry = live_state.snapshot().get((sym, level))
    if entry:
        # raw 的键是 time_key（UTC 毫秒）；取最新一根，转成美东 ISO。
        raw = entry.get("raw") or {}
        keys = sorted(k for k in raw if isinstance(k, (int, float)))
        if keys:
            bar = raw[keys[-1]]
            ts = bars.bar_as_of(bar, level)
            if ts:
                live_ts = ts
                row = l2_out.row_of(entry["fact"])
                row["asOf"] = ts
                if rows and rows[-1].get("asOf") == ts:
                    rows[-1] = row
                else:
                    rows.append(row)
    return rows[-n:], live_ts


def _ts_of(row):
    """行的排序键。REST = asOf（美东 ISO）；live 已写成同形 ISO。解析不了返回 None。"""
    return timeutil.parse(row.get("asOf"))


def _holds(row, cond):
    """单条件求值。字段算不出 / 缺字段 / 类型不兼容 → False = 没有信号。"""
    got = row.get(cond["field"])
    want = cond["value"]
    if got is None:
        return False
    if isinstance(got, bool) != isinstance(want, bool):
        return False
    op = cond["op"]
    try:
        if op == "==":
            return got == want
        if op == "!=":
            return got != want
        if op == ">":
            return got > want
        if op == "<":
            return got < want
        if op == ">=":
            return got >= want
        if op == "<=":
            return got <= want
    except TypeError:
        return False
    return False


def _axis_level(conds):
    """轴 = 条件里周期最短（bars_per_day 最大）的那个。

    weekly 的 bars_per_day 是 None（不按天），按 1 根算——轴必须落在规则
    自己的周期上，退回 daily 会因为没有 daily 窗口而永远不命中。
    """
    best = None
    best_n = -1
    for c in conds:
        n = periods.bars_per_day(c["level"])
        if n is None:
            n = 1
        if n > best_n:
            best_n = n
            best = c["level"]
    return best or "daily"


def _window_n(level, window):
    """该周期该窗口取几根——只用 periods 的现成函数，不另存表。"""
    n = (periods.bars_per_5_days(level) if window == "5day"
         else periods.bars_per_day(level))
    return 1 if n is None else n


def _event_hits(ctx, sym, conds, keep_days, now):
    """event 条件（cross_up）：当天相邻两根 → scan.signal_rules 判定。

    cross_up 是"昨收≤昨上沿 且 今收>今上沿"的当天事件，不是状态。
    规则唯一 owner 在 L2 scan.signal_rules——这里只包形状、调它，不重写公式。
    返回 [(ts, texts, is_live), ...]。
    """
    hits = []
    for c in conds:
        if "event" not in c:
            continue
        lv = c["level"]
        rows, live_ts = _window(ctx, lv, sym, 2)  # 相邻两根
        if len(rows) < 2:
            continue
        from types import SimpleNamespace
        prev, cur = SimpleNamespace(**rows[-2]), SimpleNamespace(**rows[-1])
        kinds = scan.signal_rules(prev, cur)  # [(kind, prev_edge, cur_edge)]
        if any(kind == c["event"] for kind, _, _ in kinds):
            t = _ts_of(rows[-1])
            if t is not None and (not now or (now - t).total_seconds() / 86400.0 <= keep_days):
                hits.append((rows[-1]["asOf"], [_event_text(lv, c["event"])], live_ts is not None))
    return hits


def _cd_state_hits(ctx, sym, conds, match, keep_days, now):
    """5day 窗口的 CD 条件 → 用 ctx.window()（5 日窗口唯一 owner）。

    CONVENTIONS 4.2：`ctx.window()` 是 5 日窗口唯一实现，别处不自己切窗口；
    `window_hits()` 是它的布尔视图。告警是只读查询，直接调它合规——
    read_model（显示层）也在调（read_model.py:622/646）。

    这里不逐轴时点求值：CD 状态是"窗口内有没有"，没有轴时点概念。
    ts 取各命中行里最新的那根 asOf（window() 返回命中那一行）。
    """
    passed, texts, stamps = [], [], []
    for c in conds:
        buy_row, sell_row = ctx.window(c["level"], sym)
        want_buy = c["field"] == "cdBuy" and bool(c["value"])
        want_sell = c["field"] == "cdSell" and bool(c["value"])
        row = buy_row if want_buy else sell_row if want_sell else None
        ok = row is not None
        passed.append(ok)
        if ok:
            texts.append(_cond_text(c["level"], c))
            stamps.append(row.get("asOf"))
    hit = all(passed) if match == "all" else any(passed)
    if not hit:
        return []
    # ts = 命中行里最新的 asOf；解析不出就不带时点（仍算命中）
    ts = max((t for t in stamps if t), default=timeutil.now_iso())
    t = timeutil.parse(ts)
    if t is None or (now and (now - t).total_seconds() / 86400.0 > keep_days):
        return []
    return [(ts, texts, False)]  # CD 状态认 REST，不算 live 预览


def _day_window_hits(ctx, sym, conds, match, days, start, keep_days, now):
    """有限交易日观察窗：startDate 起的前 N 个交易日，逐日判一次。

    交易日 = 事实表日线的 asOf[:10]（跟 read_model.recent_dates 同口径：
    有日线 Bar 才算那天交易过，不查日历——仓库没有交易日历文件）。
    每天取那根日线行判条件，命中给一个 ts=当天 asOf，去重天然一天一次；
    不在就不给命中，也不记 seen——下次求值那天在就补推。
    窗口是**固定**的前 N 个交易日：第 N+1 天起不再评估，观察自动结束。
    """
    dates = sorted({r["asOf"][:10] for r in ctx.facts("daily", sym)
                    if r.get("asOf") and r["asOf"][:10] >= start})[:days]
    if not dates:
        return []

    hits = []
    for day in dates:
        rows = [r for r in ctx.facts("daily", sym)
                if r.get("asOf") and r["asOf"][:10] == day]
        for row in rows[-1:]:  # 一天一根日线；取最后一根，不重复
            passed, texts = [], []
            for c in conds:
                ok = _holds(row, c)
                passed.append(ok)
                if ok:
                    texts.append(_cond_text(c["level"], c))
            hit = all(passed) if match == "all" else any(passed)
            if not hit:
                continue
            t = _ts_of(row)
            if t is None or (now and (now - t).total_seconds() / 86400.0 > keep_days):
                continue
            hits.append((row["asOf"], texts, False))
    return hits


def _hits_for(ctx, sym, rule, keep_days, now):
    """一条规则在一只票上命中的时点（ts 倒序）。

    rule = (name, scope, conds, match, window, group, why, days, start)。
    - days + startDate → _day_window_hits（固定交易日观察窗，逐日一次）
    - event 条件 → _event_hits（当天事件，scan.signal_rules 判定）
    - 5day + 纯 CD 条件 → _cd_state_hits（ctx.window()，5 日窗口唯一 owner）
    - day + field 条件 → 跨周期对齐（PLAN-13 §三，bars_per_day）
    """
    name, scope, conds, match, window, group, why, days, start = rule  # why 不影响求值，只随命中带出去
    if days is not None:
        return _day_window_hits(ctx, sym, conds, match, days, start, keep_days, now)
    if any("event" in c for c in conds):
        return _event_hits(ctx, sym, conds, keep_days, now)

    if window == "5day" and all(c.get("field") in ("cdBuy", "cdSell")
                                and c.get("op") == "==" for c in conds):
        return _cd_state_hits(ctx, sym, conds, match, keep_days, now)

    # day 窗口：跨周期对齐（原 PLAN-13 逻辑，保留）
    levels = {}
    live_flags = {}
    for c in conds:
        lv = c["level"]
        if lv in levels:
            continue
        rows, live_ts = _window(ctx, lv, sym, _window_n(lv, window))
        if not rows:
            return []  # 规则引用的周期在这只票上没事实 → 跳过，不报错
        levels[lv] = [(r, _ts_of(r)) for r in rows]
        live_flags[lv] = live_ts is not None

    axis = _axis_level(conds)
    axis_rows = levels.get(axis) or levels.get("daily")
    if not axis_rows:
        return []

    hits = []
    for axis_row, t in reversed(axis_rows):  # 倒序：最新在前
        if t is None:
            continue
        passed, texts = [], []
        for c in conds:
            chosen = None
            for row, ts in levels[c["level"]]:
                if ts is not None and ts <= t:
                    chosen = row
            ok = bool(chosen is not None and _holds(chosen, c))
            passed.append(ok)
            if ok:
                texts.append(_cond_text(c["level"], c))
        hit = all(passed) if match == "all" else any(passed)
        if hit:
            age = (now - t).total_seconds() / 86400.0 if now else 0
            if age > keep_days:
                continue
            hits.append((axis_row["asOf"], texts, any(live_flags.values())))
    return hits


def _event_text(level, event):
    """事件条件 → 富文本片段。口径照 scan.KIND_LABEL，不在告警里另编叫法。"""
    label = {"cross_up": "🟢 **穿出蓝梯上沿**",
             "break_down": "🔴 **跌破蓝梯下沿**"}.get(event, event)
    return "`%s` %s" % (level, label)


def _show(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    return str(v)


# ---------------------------------------------------------------------------
# 去重
# ---------------------------------------------------------------------------

def _dedup_key(name, sym, ts, mtime):
    # mtime 拼进来：改了规则语义允许重推一次（§五）。
    # ts= 前缀是 _prune_seen 找时间戳的锚点，不能省。
    return "%s|%s|ts=%s|mtime=%s" % (name, sym, ts, mtime)


def _group_key(name, hit_symbols, mtime):
    """group 去重 key：**只锚定累计票集合**（§2.3 递增触发）。

    不含 ts——集合相同就是同一个信号，哪怕时间不同（缩小再涨回不重推）。
    时间戳存在 seen 的 value 里，供 _prune_seen 做 7 天清理。
    """
    return "%s|group=%s|mtime=%s" % (name, ",".join(sorted(hit_symbols)), mtime)


def _seen_value(ts_iso):
    """seen 的记录值：带时间戳供清理，但 key 不含它（group 用）。"""
    return {"ts": ts_iso}


def _group_threshold(min_value, total_have_data):
    """min（数字/比例/all）→ 需要几只。算不出返回 None（不猜）。"""
    if min_value == "all":
        return total_have_data if total_have_data > 0 else None
    if isinstance(min_value, float) and 0 < min_value < 1:
        return max(1, int(min_value * total_have_data)) if total_have_data > 0 else None
    if isinstance(min_value, int) and min_value > 0:
        return min_value
    return None


def _key_ts(key):
    """从 seen 的 key 里取回 ts（形如 ts=... 的那一段）。取不到返回 None。"""
    for part in key.split("|"):
        if part.startswith("ts="):
            return timeutil.parse(part[3:])
    return None


def _prune_seen(seen, now, keep_days):
    """丢掉超过 N 天的 seen，防止状态文件无限长大。

    ts 来源两种：逐票 key 里的 ts=... 段；group 记在 value 的 {"ts":...}。
    """
    out = {}
    for key, val in seen.items():
        ts = None
        if isinstance(val, dict) and val.get("ts"):
            ts = timeutil.parse(val["ts"])
        if ts is None:
            ts = _key_ts(key)
        if ts is not None and now is not None:
            age = (now - ts).total_seconds() / 86400.0
            if age > keep_days:
                continue
        out[key] = val
    return out


# ---------------------------------------------------------------------------
# 消息（一次求值只发一条；按时间倒序逐行；附 RS；不写交易建议）
# ---------------------------------------------------------------------------

def _rs_of(ctx, sym):
    """RS 只做展示。没有写 —，不省略、不填 0。PLAN-19 未落地时 ctx 无此口 → —。"""
    getter = getattr(ctx, "rs_of", None)
    if getter is None:
        return None
    try:
        return getter(sym)
    except Exception:  # noqa: BLE001  RS 是附带信息，坏了不影响告警本身
        return None


def _cond_text(level, cond):
    """一条命中条件 → Discord 富文本片段。状态词带红绿灯，周期用小标。

    重点是状态本身（站上/跌破），不是周期名——周期用行内代码小标让位。
    口径照 l2_out.Fact 注释 + PRD，不在告警里另编叫法。
    """
    f, op, v = cond["field"], cond["op"], cond["value"]
    lv = "`%s`" % level
    if f == "position" and op == "==":
        light = {2: "🟢", 1: "⚪", 0: "🔴"}.get(v, "")
        word = {2: "站上蓝梯", 1: "在蓝梯内", 0: "跌破蓝梯"}.get(v, _show(v))
        return "%s %s **%s**" % (lv, light, word)
    if f in ("cdBuy", "cdSell") and op == "==" and v is True:
        light = "🔵" if f == "cdBuy" else "🟠"
        return "%s %s **触发 CD %s信号**" % (lv, light, "买" if f == "cdBuy" else "卖")
    if f == "blueOverYellow" and op == "==":
        light = "🟢" if v else "🔴"
        return "%s %s **蓝梯%s黄梯**" % (lv, light, "在" if v else "不在")
    if f in ("chg", "chg20", "chg60") and op in (">", ">=", "<", "<="):
        label = {"chg": "涨幅", "chg20": "20根涨幅", "chg60": "60根涨幅"}[f]
        words = {">": "超过", ">=": "至少", "<": "低于", "<=": "不超过"}
        return "%s **%s%s%%**" % (lv, label, words[op], _show(v))
    return "%s %s %s %s" % (lv, f, op, _show(v))


def _short_ts(ts):
    """2026-12-10T10:00:00-05:00 → 12-10 10:00 ET。解析不了就原样显示，不猜。"""
    dt = timeutil.parse(ts)
    if dt is None:
        return ts
    return "%s %s ET" % (dt.strftime("%m-%d"), dt.strftime("%H:%M"))


MAX_DESC = 4096          # 单个 embed.description 上限（Discord 官方）
COLOR_ALERT = 0xE67E22   # 告警橙


def _block(hit):
    """一条命中 → 一段 Discord markdown 富文本（放 embed.description 里）。"""
    name, sym, ts, texts, is_live, rs, why = hit
    src = "🟡 盘中预览" if is_live else "⚪ 已收盘"
    rs_txt = "—" if rs is None else _show(rs)
    # 票名做三级标题；条件用引用块；RS/数据性质/时点用行内代码 + 斜体。
    lines = ["### %s · %s" % (sym, name)]
    lines.extend("> " + t for t in texts)
    lines.append("`RS %s` · *%s* · `%s`" % (rs_txt, src, _short_ts(ts)))
    # 用户为什么盯这条——推送时带原因（brief 是配规则时写好的精炼版）
    if why and why.get("brief"):
        lines.append("↳ 关注原因：%s" % why["brief"])
    return "\n".join(lines)


def _embed(group, total=None, page=None, pages=1):
    """一组命中 → 一个 embed 对象。富文本走 description，不塞进纯文本 field。"""
    if pages > 1:
        title = "🚨 告警信号 · 共 %d 条 · 第 %d/%d 页" % (total, page, pages)
    else:
        title = "🚨 告警信号 · 共 %d 条" % len(group)

    # 不在这里截断——超长由 _embeds 分页解决。截断会丢命中，用户明确不要。
    desc = "\n───────────────\n".join(_block(h) for h in group)
    return {"title": title, "color": COLOR_ALERT, "description": desc}


def _embeds(hits):
    """按 description 长度分页：每条命中完整落在一个 embed 里，不丢。

    贪心塞满一个 embed（description ≤4096）再开下一个。
    单条命中就超限时（极端长文案）单独成 embed 并记日志——发出去比丢了强。
    """
    if not hits:
        return []
    groups, cur = [], []
    for h in hits:
        trial = cur + [h]
        desc = "\n───────────────\n".join(_block(x) for x in trial)
        if cur and len(desc) > MAX_DESC:
            groups.append(cur)
            cur = [h]
        else:
            cur = trial
    if cur:
        groups.append(cur)

    total = len(hits)
    out = []
    for i, g in enumerate(groups, 1):
        embed = _embed(g, total, i, len(groups))
        if len(embed["description"]) > MAX_DESC and len(g) == 1:
            # 单条命中就超 4096：不截断、不丢，原样发（Discord 会拒收并留日志）。
            _log("单条命中超出 %d 字符，原样发出：%s" % (MAX_DESC, g[0][1]))
        out.append(embed)
    return out


# ---------------------------------------------------------------------------
# 唯一入口
# ---------------------------------------------------------------------------

def evaluate(ctx, symbols):
    """对给定标的跑一轮告警求值。返回本轮**推送的命中条数**（0 = 没命中/被去重）。

    内部异常抛给调用方，两个调用点各自 try——告警失败不许影响记账。
    """
    state = _read_state(paths.alerts_state_path())
    if not (state and state.get("enabled")):
        return 0  # 页面总开关关：不读规则、不取数、不推

    cfg_path = paths.alerts_config_path()
    rules = _read_rules(cfg_path)
    if rules is None:
        _log("规则文件缺失或格式不对，本轮跳过")
        return 0

    mtime = int(os.path.getmtime(cfg_path)) if os.path.exists(cfg_path) else 0
    now = timeutil.parse(timeutil.now_iso())
    rules_state = state.get("rules") if isinstance(state.get("rules"), dict) else {}

    out_rules = {}
    pending = []
    for raw in rules:
        name = raw.get("name") if isinstance(raw, dict) else None
        st = rules_state.get(name) if isinstance(name, str) else None
        if not isinstance(st, dict):
            st = {}
        seen = st.get("seen") if isinstance(st.get("seen"), dict) else {}
        seen = _prune_seen(seen, now, SEEN_DAYS)

        # 跳过/非法的规则也要把 seen 原样写回：不推可以，但不能丢去重记录——
        # 否则重新启用后旧信号会重推一次（§六）。mtime 不更新：规则没参与求值。
        def keep(old_mtime):
            out_rules[name] = {"seen": seen, "configMtime": old_mtime}

        if isinstance(raw, dict) and raw.get("enabled") is False:
            keep(st.get("configMtime", mtime))
            continue
        parsed = _valid_rule(raw)
        if parsed is None:
            if isinstance(raw, dict) and raw.get("enabled") is not False:
                _log("跳过非法规则：%s" % name)
            if name is not None:
                keep(st.get("configMtime", mtime))
            continue

        name, scope, conds, match, window, group, why, days, start = parsed
        # scope 与数据出口取交集：scope 只缩小范围，不扩大数据来源（PLAN-24 §2.1）
        scope_kind, scope_val = scope
        if scope_kind == "symbols":
            wanted = set(scope_val)
        elif scope_kind == "concept":
            wanted = set(ctx.members_by_concept().get(scope_val) or [])
        else:
            wanted = None  # 不写 scope = 出口全部
        rule_symbols = [s for s in symbols if wanted is None or s in wanted]

        new_seen = dict(seen)
        if group is not None:
            # 多票累计共振：5 日窗口内出信号的票集合，每新增一只推一次（§2.3）
            hit_syms = set()
            for sym in rule_symbols:
                if _hits_for(ctx, sym, parsed, SEEN_DAYS, now):
                    hit_syms.add(sym)
            threshold = _group_threshold(group["min"], len(rule_symbols))
            if threshold is not None and len(hit_syms) >= threshold:
                key = _group_key(name, hit_syms, mtime)
                if key not in seen and key not in new_seen:
                    new_seen[key] = _seen_value(timeutil.now_iso())
                    texts = ["累计 %d 只共振：%s" % (len(hit_syms), " / ".join(sorted(hit_syms)))]
                    # ts 用当前时刻——group 是累计状态，不是某一根 Bar 的事件
                    ts = timeutil.now_iso()
                    pending.append((name, "共振", ts, texts, False, None, why))
        else:
            for sym in rule_symbols:
                for ts, texts, is_live in _hits_for(ctx, sym, parsed, SEEN_DAYS, now):
                    key = _dedup_key(name, sym, ts, mtime)
                    if key in seen or key in new_seen:
                        continue
                    new_seen[key] = True
                    pending.append((name, sym, ts, texts, is_live, _rs_of(ctx, sym), why))
        out_rules[name] = {"seen": new_seen, "configMtime": mtime}

    if pending:
        # 命中按 ts 倒序（最新的在最前），再按 embed 容量打包——
        # 一个 embed 塞多条、装不下才另开一个。不逐条发（刷屏+撞频控），不丢信息。
        pending.sort(key=lambda h: timeutil.parse(h[2]) or timeutil.parse("1970-01-01T00:00:00+00:00"),
                     reverse=True)
        cfg = notify_discord._read_config()
        if cfg is not None:
            notify_discord.push_advice(cfg)  # 每次推送前先发纪律提示
            for embed in _embeds(pending):
                ok, detail = notify_discord.send([embed], cfg)
                if not ok:
                    _log("发送失败：%s" % detail)  # 某个 embed 失败不影响其余
        else:
            _log("Discord 未配置，本轮 %d 条命中只记不推" % len(pending))

    _write_state(paths.alerts_state_path(), state.get("enabled"), out_rules)
    return len(pending)


def status():
    """给页面看的总开关状态。文件不存在 = 关，不编 changedAt。"""
    state = _read_state(paths.alerts_state_path())
    return {"enabled": bool(state and state.get("enabled"))}


def set_enabled(enabled):
    """切总开关。只接受 bool——别把 "false" 字符串当成开。"""
    if not isinstance(enabled, bool):
        raise TypeError("enabled 必须是 bool，收到 %r" % (enabled,))
    state = _read_state(paths.alerts_state_path())
    rules_state = state.get("rules") if isinstance(state, dict) and isinstance(state.get("rules"), dict) else {}
    _write_state(paths.alerts_state_path(), enabled, rules_state)
    return status()
