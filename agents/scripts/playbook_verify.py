"""为 price_action verify 组装离线验算证据。剧本条件均由调用方传入。"""

from datetime import date, datetime, timedelta, timezone
from math import isfinite
from operator import ge, gt, le, lt
from pathlib import Path
from statistics import mean

import indicators
import l2_in
import periods

_COMPARE = {"lt": lt, "le": le, "gt": gt, "ge": ge}
_SIDES = {"up": ("high", "max", "up_sum"), "down": ("low", "min", "down_sum")}


def _number(value, *, minimum=0, inclusive=False):
    if isinstance(value, bool) or not isinstance(value, (float, int)) or not isfinite(value):
        raise ValueError("需要有限数值")
    if value < minimum or (value == minimum and not inclusive):
        raise ValueError(f"数值须{'不小于' if inclusive else '大于'} {minimum}")
    return value


def _timestamp(value):
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        raise ValueError("时间须带 UTC 偏移")
    return int(stamp.timestamp() * 1000)


def _source_time(bar):
    offset = bar.get("time_zone")
    zone = timezone(timedelta(hours=offset)) if offset is not None else timezone.utc
    return datetime.fromtimestamp(bar["time_key"] / 1000, zone).isoformat()


def _date_key(value):
    return int(date.fromisoformat(value).strftime("%Y%m%d"))


def _start_index(bars, anchor, *, exact):
    if not bars:
        raise ValueError("该周期无可用 K 线")
    key, value = ("date", _date_key(anchor)) if len(anchor) == 10 else ("time_key", _timestamp(anchor))
    if value < bars[0][key]:
        raise ValueError(f"锚点 {anchor} 早于本地覆盖范围")
    matches = [i for i, bar in enumerate(bars) if bar[key] == value] if exact else [
        i for i, bar in enumerate(bars) if bar[key] >= value]
    if not matches:
        raise ValueError(f"没有对应锚点 {anchor} 的已落盘 K 线")
    if exact and len(matches) != 1:
        raise ValueError(f"锚点 {anchor} 对应多根 K 线，请提供带偏移的时间")
    return matches[0]


def _check(item, ticker, bars, ref, atr):
    low, high = map(_number, item["band"])
    if high < low:
        raise ValueError("观察带上下沿顺序颠倒")
    start = _start_index(bars, item["from"], exact=False)
    close_test = item.get("close_test")
    if close_test is not None:
        compare = _COMPARE[close_test["op"]]
        threshold = _number(close_test["price"])
    volume_sessions = item.get("volume_sessions")
    if volume_sessions is not None and (type(volume_sessions) is not int or volume_sessions < 1):
        raise ValueError("volume_sessions 须是正整数")
    exclude = {_date_key(day) for day in item.get("exclude_volume_dates", [])}
    rows = []
    for index, bar in enumerate(bars[start:], start):
        op, hi, lo, close = (bar[key] for key in ("open", "high", "low", "close"))
        prior = []
        if volume_sessions and bar.get("time_zone") is not None:
            clock = _source_time(bar)[11:19]
            prior = [old["volume"] for old in bars[:index]
                     if old["date"] < bar["date"] and old["date"] not in exclude
                     and old.get("time_zone") is not None and _source_time(old)[11:19] == clock
                     and old.get("volume") is not None][-volume_sessions:]
        count = len(prior)
        baseline = mean(prior) if count else None
        volume = bar.get("volume")
        rows.append({
            "time": _source_time(bar), "open": op, "high": hi, "low": lo, "close": close,
            "body": close - op, "upper_wick": hi - max(op, close), "lower_wick": min(op, close) - lo,
            "touches": lo <= high and hi >= low,
            "close_position": "below" if close < low else "above" if close > high else "inside",
            "close_test_met": compare(close, threshold) if close_test is not None else None,
            "volume": volume, "comparable_bars": count if volume_sessions else None,
            "comparable_mean_volume": baseline,
            "relative_volume": volume / baseline if baseline and volume is not None else None,
        })
    distances = None
    if ref is not None:
        distances = [{"price": edge, "dollars": edge - ref,
                      "atr": (edge - ref) / atr if atr else None}
                     for edge in (low, high)]
    return {
        "id": item["id"], "symbol": ticker, "role": item["role"], "period": item["period"],
        "band": [low, high], "close_test": close_test, "distance_from_reference": distances,
        "volume_sessions": volume_sessions, "exclude_volume_dates": sorted(exclude), "bars": rows,
    }


def _segment(bars, section):
    first = _start_index(bars, section["start"], exact=True)
    last = _start_index(bars, section["end"], exact=True) if section.get("end") else len(bars) - 1
    if first >= last:
        raise ValueError("比较段至少需要两根 K 线且起点须早于终点")
    rows = bars[first:last + 1]
    volumes = [bar.get("volume") for bar in rows]
    return (first, last), {
        "role": section["role"], "start": _source_time(rows[0]), "end": _source_time(rows[-1]),
        "bars": len(rows), "high": max(bar["high"] for bar in rows),
        "low": min(bar["low"] for bar in rows),
        "mean_volume": mean(volumes) if all(volume is not None for volume in volumes) else None,
    }


def _comparison(direction, first, second):
    if first is None or second is None or first["macd"] is None or second["macd"] is None:
        return None
    extreme, line, area = _SIDES[direction]
    price_extends = _COMPARE["gt" if direction == "up" else "lt"](second[extreme], first[extreme])
    dif_weaker = _COMPARE["lt" if direction == "up" else "gt"](
        second["macd"]["dif"][line], first["macd"]["dif"][line])
    return {
        "price_extends": price_extends, "dif_weaker": bool(dif_weaker),
        "same_direction_area_smaller": bool(second["macd"]["hist"][area] < first["macd"]["hist"][area]),
    }


def _scenario(spec, closes, active_span, active, baseline, direction, calculate):
    if "closes" in spec:
        future = [_number(value) for value in spec["closes"]]
        if not future:
            raise ValueError("假设路径至少需要一根收盘")
    else:
        target = _number(spec["to"])
        count = spec["bars"]
        if type(count) is not int or count < 1:
            raise ValueError("模拟根数须是正整数")
        future = [closes[-1] + (target - closes[-1]) * step / count for step in range(1, count + 1)]
    if "recovery_close" in spec:
        future.append(_number(spec["recovery_close"]))
    high = max(active["high"], *future)
    low = min(active["low"], *future)
    if "extreme" in spec:
        extreme = _number(spec["extreme"])
        if (direction == "down" and extreme > min(future)) or (direction == "up" and extreme < max(future)):
            raise ValueError("假设极值与假设收盘路径矛盾")
        high, low = max(high, extreme), min(low, extreme)
    span = active_span[0], len(closes) + len(future) - 1
    macd, future_macd = calculate(closes + future, [span, (len(closes), span[1])])
    projected = {"high": high, "low": low, "macd": macd}
    if macd is None:
        projected["error"] = "假设段不在可计算的 MACD 覆盖范围内"
    return {
        "id": spec["id"], "kind": "hypothetical", "closes": future,
        "assumed_extreme": spec.get("extreme"), "result": projected, "future_macd": future_macd,
        "comparison": _comparison(direction, baseline, projected),
    }


def _momentum(item, bars, calculate):
    if item["direction"] not in _SIDES:
        raise ValueError("direction 须是 up 或 down")
    if not item.get("basis"):
        raise ValueError("缺少分析师给出的可比结构依据")
    if not item["baseline"].get("end"):
        raise ValueError("比较基准须有明确终点")
    old_span, baseline = _segment(bars, item["baseline"])
    active_span, active = _segment(bars, item["active"]) if item.get("active") else (None, None)
    if active_span and active_span[0] <= old_span[1]:
        raise ValueError("两段不可重叠，且当前段须在基准段之后")
    closes = [bar["close"] for bar in bars]
    spans = [old_span] + ([active_span] if active_span else [])
    macd = calculate(closes, spans)
    baseline["macd"] = macd[0]
    if macd[0] is None:
        baseline["error"] = "基准段缺少可计算的 MACD"
    if active is not None:
        active["macd"] = macd[1]
        if macd[1] is None:
            active["error"] = "当前段缺少可计算的 MACD"
    scenarios = []
    for spec in item.get("scenarios", []):
        if active_span is None or active_span[1] != len(bars) - 1:
            scenarios.append({"id": spec.get("id"), "error": "模拟要求当前段延伸到行情截止 K 线"})
            continue
        scenarios.append(_attempt(
            spec, lambda spec=spec: _scenario(spec, closes, active_span, active, baseline,
                                               item["direction"], calculate)))
    return {
        "id": item["id"], "period": item["period"], "direction": item["direction"],
        "basis": item["basis"], "baseline": baseline, "active": active,
        "comparison": _comparison(item["direction"], baseline, active), "scenarios": scenarios,
        "macd_source": "chanlun_engine",
    }


def _risk(item, ref, atr, plan_rr):
    direction = item["direction"]
    if direction not in ("long", "short"):
        raise ValueError("direction 须是 long 或 short")
    use_ref = item["entry"] == "reference"
    if use_ref and ref is None:
        raise ValueError("缺少参考价")
    entry = ref["price"] if use_ref else item["entry"]
    entry_source = ref if use_ref else {"price": entry, "source": item["entry_source"]}
    entry = _number(entry)
    stop = _number(item["stop"])
    if not item.get("cost_source"):
        raise ValueError("缺少滑点或缓冲口径")
    if ("stop_buffer" in item) == ("stop_buffer_atr" in item):
        raise ValueError("须在 stop_buffer 与 stop_buffer_atr 之间选一种缓冲口径")
    multiple = None
    if "stop_buffer_atr" in item:
        if atr is None or atr["value"] is None:
            raise ValueError("缺少用于计算止损缓冲的 ATR")
        multiple = _number(item["stop_buffer_atr"], inclusive=True)
        buffer = multiple * atr["value"]
    else:
        buffer = _number(item["stop_buffer"], inclusive=True)
    floor = _number(item["min_rr"]) if "min_rr" in item else None
    targets = []
    for target in item["targets"]:
        value = _number(target)
        numbers = plan_rr(entry, stop, value, direction=direction, stop_buffer=buffer, min_rr=floor)
        if numbers is None:
            raise ValueError("结构止损须位于入场价的风险一侧")
        targets.append({"price": value, **numbers})
    if not targets:
        raise ValueError("缺少目标")
    return {
        "id": item["id"], "direction": direction, "entry": entry_source, "stop": stop,
        "stop_buffer": buffer, "stop_buffer_atr": multiple, "cost_source": item["cost_source"],
        "min_rr": floor, "targets": targets,
    }


def _attempt(item, fn):
    try:
        return fn()
    except (KeyError, ValueError, TypeError, OverflowError) as exc:
        return {"id": item.get("id") if isinstance(item, dict) else None, "error": str(exc)}


def _sequence_event(rule, checks, session_closes):
    kind = rule["event"]
    if kind in ("review", "fill"):
        evidence = rule.get("evidence")
        if evidence is None:
            return [], None
        if not isinstance(evidence.get("source"), str) or not evidence["source"].strip():
            raise ValueError("人工确认或成交记录须注明证据来源")
        if kind == "fill":
            _number(evidence["price"])
        time = _timestamp(evidence["time"])
        record = {key: evidence[key] for key in ("time", "source", "price") if key in evidence}
        return [((time, time), {"id": rule["id"], "event": kind, **record})], None

    if kind not in ("touch", "close"):
        raise ValueError("event 须是 touch、close、review 或 fill")
    check = checks[rule["check"]]
    if check.get("error"):
        return [], check["error"]
    if kind == "close" and check["close_test"] is None:
        raise ValueError(f"关口 {check['id']} 缺 close_test")
    minimum_volume = rule.get("min_relative_volume")
    if minimum_volume is not None:
        if kind != "close":
            raise ValueError("量比只用于已经收盘的条件")
        _number(minimum_volume)
    period = check["period"]
    if period != "daily" and not period.endswith(("m", "h")):
        raise ValueError("顺序核验只支持日线、分钟线和小时线")
    events = []
    prior = None
    for bar in check["bars"]:
        stamp = datetime.fromisoformat(bar["time"])
        time = _timestamp(bar["time"])
        day = stamp.date().isoformat()
        if period == "daily":
            midnight = stamp.replace(hour=0, minute=0, second=0, microsecond=0)
            start = int(midnight.timestamp() * 1000)
            next_day = int((midnight + timedelta(days=1)).timestamp() * 1000)
            end = session_closes.get(day)
            close_window = (end, end) if end is not None else (start, next_day - 1)
            window = (start, close_window[1]) if kind == "touch" else close_window
        else:
            start = time - periods.minutes(period) * 60_000
            if prior and prior[0] == day:
                start = max(start, prior[1])
            window = (start, time) if kind == "touch" else (time, time)
        prior = day, time
        if not bar["touches" if kind == "touch" else "close_test_met"]:
            continue
        missing_volume = False
        if minimum_volume is not None:
            expected = check.get("volume_sessions")
            missing_volume = (bar["relative_volume"] is None or not expected
                              or (bar.get("comparable_bars") or 0) < expected)
            if not missing_volume and bar["relative_volume"] < minimum_volume:
                continue
        evidence = {"id": rule["id"], "event": kind, "check": check["id"],
                    "symbol": check["symbol"], "period": period, "time": bar["time"],
                    "high": bar["high"], "low": bar["low"], "close": bar["close"],
                    "relative_volume": bar["relative_volume"]}
        if kind == "touch":
            low, high = check["band"]
            evidence["before_bar_close"] = not low <= bar["close"] <= high
        elif missing_volume:
            evidence["error"] = "收盘价通过，但量比或指定的比较样本不足"
        events.append((window, evidence))
    return events, None


def _event_order(first, second):
    """-1 = 严格在前，1 = 严格在后，0 = 先后无法从时间窗证明。"""
    (a0, a1), a = first
    (b0, b1), b = second
    if a1 < b0 or (a1 == b0 and a.get("before_bar_close")):
        return -1
    if a0 > b1 or (a0 == b1 and b.get("before_bar_close")):
        return 1
    if a.get("check") and b.get("check") and all(a[key] == b[key] for key in ("symbol", "period", "time")):
        if a.get("before_bar_close") and b["event"] == "close":
            return -1
        if b.get("before_bar_close") and a["event"] == "close":
            return 1
    return 0


def _next_event(events, after):
    """返回第一个有证据的后续事件，并保留无法定序或缺数据的候选。"""
    uncertain = []
    for event in events:
        order = _event_order(after, event) if after else -1
        if order == 1:
            continue
        if order == 0 or event[1].get("error"):
            uncertain.append(event)
        else:
            return event, uncertain
    return None, uncertain


def _replay(path, checks, session_closes, through):
    steps = path["steps"]
    stops = path.get("invalidations", [])
    if not isinstance(steps, list) or not steps or not isinstance(stops, list):
        raise ValueError("steps 须是非空数组，invalidations 须是数组")
    step_ids = {step["id"] for step in steps}
    rules = steps + stops
    if len({rule["id"] for rule in rules}) != len(rules):
        raise ValueError("路径中的步骤和证伪条件 id 须唯一")
    if any(stop.get("after") is not None and stop["after"] not in step_ids for stop in stops):
        raise ValueError("证伪启用条件须引用本路径的一步")
    observations = {rule["id"]: _sequence_event(rule, checks, session_closes) for rule in rules}
    completed = {}
    result = {"id": path["id"], "completed": [], "status": "waiting"}
    origin = None
    if "from" in path:
        start = _timestamp(path["from"]) - 1
        origin = (start, start), {"id": "start", "event": "start"}

    def pick(rule, after):
        events, missing = observations[rule["id"]]
        if through is not None and rule["event"] in ("review", "fill"):
            events = [event for event in events if _date_key(event[1]["time"][:10]) <= through]
        event, uncertain = _next_event(events, after or origin)
        return event, uncertain, missing

    last = None
    for step in steps + [None]:
        result["next_step"] = step["id"] if step else None
        event, uncertain, missing = pick(step, last) if step else (None, [], None)
        invalidations = []
        active_stop_uncertain = []
        for stop in stops:
            after_id = stop.get("after")
            if after_id is not None and after_id not in completed:
                continue
            hit, unclear, absent = pick(stop, completed.get(after_id))
            if hit is not None:
                invalidations.append(hit)
            active_stop_uncertain.extend(unclear)
            missing = missing or absent
        first_stop = min(invalidations, key=lambda hit: hit[0][1], default=None)
        if first_stop is not None:
            rank = _event_order(first_stop, event) if event else -1
            if rank == -1:
                result.update(status="invalidated", invalidation=first_stop[1])
                return result
            if rank == 0:
                active_stop_uncertain.append(first_stop)
        pending = [hit for hit in active_stop_uncertain if event is None or _event_order(hit, event) != 1]
        if event is None:
            pending.extend(uncertain)
        if missing or pending:
            result["status"] = "evidence_missing" if missing or any(hit[1].get("error") for hit in pending) else "order_uncertain"
            if missing:
                result["error"] = missing
            result["pending_evidence"] = [hit[1] for hit in pending]
            if event is not None:
                result["pending_step"] = event[1]
            return result
        if event is None:
            if step is None:
                result["status"] = "conditions_met"
            elif step["event"] in ("review", "fill"):
                result["status"] = "waiting_for_" + step["event"]
            return result
        completed[step["id"]] = event
        result["completed"].append(event[1])
        last = event


def _level_price(scene, role):
    for level in scene.get("price_levels", []):
        if role in (level.get("roles") or []):
            return level.get("price")
    return None


def registered_risk(playbook):
    """只搬注册剧本明确给出的数值，不从触发文字推导条件。"""
    risk, gaps = [], []
    for scene in playbook["scenes"]:
        if scene.get("dir") == "watch":
            continue
        rank = scene["rank"]
        entry = _level_price(scene, "entry")
        stop = _level_price(scene, "stop")
        targets = [price for level in scene.get("price_levels", [])
                   if "target" in (level.get("roles") or [])
                   for price in (level.get("price"), level.get("high")) if price is not None]
        missing = [name for name, value in (("entry", entry), ("stop.price", stop),
                   ("stop_buffer", scene.get("stop_buffer")), ("targets", targets))
                   if value is None or value == []]
        if missing:
            gaps.append({"rank": rank, "missing": missing})
            continue
        risk.append({"id": str(rank), "direction": scene["dir"], "entry": entry,
                     "entry_source": "注册剧本 entry（计划价）", "stop": stop, "targets": targets,
                     "stop_buffer": scene["stop_buffer"],
                     "cost_source": scene.get("cost_source") or "注册剧本 stop_buffer"})
    return risk, gaps


def verify(symbol, spec, plan_rr):
    if not isinstance(spec, dict):
        raise ValueError("输入须是 JSON 对象")
    checks, momentum, risk, paths = (spec.get(group, []) for group in ("checks", "momentum", "risk", "paths"))
    if not all(isinstance(items, list) for items in (checks, momentum, risk, paths)) or not any((checks, momentum, risk, paths)):
        raise ValueError("checks / momentum / risk / paths 须为数组，至少提交一项")
    through = _date_key(spec["through"]) if "through" in spec else None
    sources = {}
    cached = {}

    def bars_for(period, ticker=symbol):
        for value in (ticker, period):
            if not isinstance(value, str) or not value or Path(value).name != value or value == "..":
                raise ValueError("标的和周期须为落盘名称")
        key = ticker, period
        if key not in cached:
            doc = l2_in.kline_doc(ticker, period)
            rows = doc["bars"] if doc else []
            rows = [row for row in rows if row["date"] <= through] if through is not None else rows
            cached[key] = rows
            sources[key] = {"symbol": ticker, "period": period, "bars": len(rows),
                            "first": _source_time(rows[0]) if rows else None,
                            "as_of": _source_time(rows[-1]) if rows else None,
                            "fetched_at": doc.get("fetched_at") if doc else None,
                            "error": None if rows else "截止日期内无已落盘 K 线"}
        return cached[key]

    ref = None
    if "reference_price" in spec:
        source = spec["reference_price"]
        ref = {"price": _number(source["price"]), "as_of": source["as_of"], "source": source["source"]}
        _timestamp(ref["as_of"])
    elif "reference_period" in spec:
        period = spec["reference_period"]
        bars = bars_for(period)
        if bars:
            ref = {"price": bars[-1]["close"], "as_of": _source_time(bars[-1]), "source": period}
    atr = None
    if "atr_period" in spec:
        period = spec["atr_period"]
        bars = bars_for(period)
        if bars:
            values = indicators.atr(*[[bar[key] for bar in bars] for key in ("high", "low", "close")])
            atr = {"period": period, "as_of": _source_time(bars[-1]), "value": values[-1] if values else None}
    def check(item):
        ticker = item.get("symbol", symbol)
        reference = ref["price"] if ticker == symbol and ref else None
        return _check(item, ticker, bars_for(item["period"], ticker), reference, atr["value"] if atr else None)

    evidence = [_attempt(item, lambda: check(item)) for item in checks]
    comparisons = []
    if momentum:
        import chanlun
        from data_ctx import RoundContext

        config = RoundContext().chanlun_config

        def calculate(closes, spans):
            return chanlun.macd_segment_strength(closes, spans, config)

        comparisons = [_attempt(item, lambda: _momentum(item, bars_for(item["period"]), calculate))
                       for item in momentum]
    result = {
        "symbol": symbol, "through": spec.get("through"), "reference": ref, "atr": atr,
        "sources": list(sources.values()), "checks": evidence, "momentum": comparisons,
        "risk": [_attempt(item, lambda: _risk(item, ref, atr, plan_rr)) for item in risk],
    }
    if paths:
        by_id = {check["id"]: check for check in evidence}
        if len(by_id) != len(evidence):
            raise ValueError("时序核验引用的关口 id 须唯一")
        session_closes = {}
        for day, value in spec.get("session_closes", {}).items():
            session_date = date.fromisoformat(day)
            if datetime.fromisoformat(value).date() != session_date:
                raise ValueError("日线收盘时刻与交易日期不一致")
            session_closes[session_date.isoformat()] = _timestamp(value)
        result["paths"] = [_attempt(path, lambda: _replay(path, by_id, session_closes, through)) for path in paths]
    return result
