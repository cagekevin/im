"""板块比较的纯计算。输入由调用方提供，所有窗口按已观察交易日计算。"""
from statistics import mean

import indicators


def _average(values):
    return mean(values) if values else None


def _latest_day(facts):
    return max((rows[-1]["asOf"][:10] for rows in facts.values()
                if rows and rows[-1].get("asOf")), default=None)


def _benchmark_returns(facts, benchmark_rows):
    """基准（SPY）在比较日的 20/60 日收益；基准最后一天对不上比较日就全为 None。"""
    day = _latest_day(facts)
    rows = [r for r in (benchmark_rows or []) if r.get("asOf")]
    out = {"20": None, "60": None}
    if not day or not rows or rows[-1]["asOf"][:10] != day:
        return out
    for n in (20, 60):
        tail = [r.get("close") for r in rows[-(n + 1):]]
        if len(tail) == n + 1 and all(c is not None for c in tail):
            out[str(n)] = indicators.return_over_n(tail, n)
    return out


def benchmark_snapshot(facts, benchmark_rows):
    """基准（SPY）同期收益的展示形状：日期对不上比较日时 date 与 returns 全为 None。"""
    day = _latest_day(facts)
    rows = [r for r in (benchmark_rows or []) if r.get("asOf")]
    aligned = bool(day and rows and rows[-1]["asOf"][:10] == day)
    return {"date": day if aligned else None, "returns": _benchmark_returns(facts, benchmark_rows)}


def _rs_group(symbols, snapshots):
    points = []
    for doc in snapshots:
        by = doc.get("bySymbol") or {}
        vals = [by[s].get("rs") for s in symbols if isinstance(by.get(s), dict)
                and isinstance(by[s].get("rs"), (int, float))]
        points.append({"date": doc.get("date"), "value": _average(vals), "n": len(vals)})
    return points


def compare(groups, snapshots, facts, benchmark_rows=None):
    """groups 为 {名称: [代码]}，facts 为 {代码: 日线事实行}。

    benchmark_rows 为基准（SPY）日线事实行；不传时超额（returns[n].excess）
    与基准曲线（curveBenchmark）全为 None，不猜。
    """
    groups = {name: list(dict.fromkeys(symbols)) for name, symbols in groups.items()}
    if snapshots:
        last_rs = snapshots[-1].get("date")
        days = sorted({r["asOf"][:10] for rows in facts.values() for r in rows
                       if r.get("asOf") and r["asOf"][:10] <= last_rs})[-21:]
        by_date = {doc.get("date"): doc for doc in snapshots}
        snapshots = [by_date.get(day) or {"date": day} for day in days]
    series = {name: _rs_group(set(symbols), snapshots) for name, symbols in groups.items()}
    ranks = []
    for i in range(len(snapshots)):
        ordered = sorted(((name, points[i]["value"]) for name, points in series.items()
                          if points[i]["value"] is not None), key=lambda item: -item[1])
        rank_map, previous, rank = {}, None, 0
        for j, (name, value) in enumerate(ordered):
            if value != previous:
                rank = j + 1
            rank_map[name] = rank
            previous = value
        ranks.append(rank_map)
    latest_day = _latest_day(facts)
    bench_returns = _benchmark_returns(facts, benchmark_rows)
    bench_close = {r["asOf"][:10]: r.get("close") for r in (benchmark_rows or [])
                   if r.get("asOf") and r.get("close") is not None}
    result = []
    for name, symbols in groups.items():
        points = series[name]
        current = points[-1] if points else {}
        changes = {}
        for n in (5, 20):
            old = points[-n-1].get("value") if len(points) > n else None
            new = current.get("value")
            changes[str(n)] = new - old if old is not None and new is not None else None
        rank = ranks[-1].get(name) if ranks else None
        old_rank = ranks[-21].get(name) if len(ranks) > 20 else None
        valid = [facts[s] for s in symbols if facts.get(s) and
                 facts[s][-1].get("asOf", "")[:10] == latest_day]
        daily = [r[-1].get("chg") for r in valid if isinstance(r[-1].get("chg"), (int, float))]
        returns = {}
        for n in (20, 60):
            vals = [indicators.return_over_n([f["close"] for f in rows], n)
                    for rows in valid if all(f.get("close") is not None for f in rows[-n-1:])]
            vals = [v for v in vals if v is not None]
            value, bench = _average(vals), bench_returns[str(n)]
            returns[str(n)] = {"value": value, "n": len(vals),
                               "excess": value - bench if value is not None and bench is not None else None}
        maps = [{r["asOf"][:10]: r["close"] for r in rows if r.get("close") is not None}
                for rows in valid]
        common = sorted(set.intersection(*(set(m) for m in maps)))[-120:] if maps else []
        curve = []
        if common and all(m[common[0]] for m in maps):
            curve = [{"date": d, "value": mean(m[d] / m[common[0]] for m in maps), "n": len(maps)}
                     for d in common]
        curve_benchmark = None
        if curve and all(bench_close.get(p["date"]) for p in curve):
            base = bench_close[curve[0]["date"]]
            curve_benchmark = [{"date": p["date"], "value": bench_close[p["date"]] / base} for p in curve]
        overlaps = []
        for other, other_symbols in groups.items():
            if other == name:
                continue
            other_set = set(other_symbols)
            shared = [s for s in symbols if s in other_set]
            if shared:
                overlaps.append({"name": other, "shared": len(shared), "members": shared})
        result.append({"name": name, "members": symbols, "total": len(symbols),
                       "rs": current.get("value"), "rsN": current.get("n"),
                       "rsDate": current.get("date"), "changes": changes,
                       "rank": rank,
                       "curveN": len(maps), "curveReason": None if len(curve) >= 2 else
                           ("缺少当日日线" if not maps else "成员共同交易日不足"),
                       "curveBenchmark": curve_benchmark,
                       "rankChange": old_rank - rank if old_rank is not None and rank is not None else None,
                       "rankCounts": [len(ranks[-21]), len(ranks[-1])] if len(ranks) > 20 else None,
                       "returns": returns, "up": sum(v > 0 for v in daily),
                       "down": sum(v < 0 for v in daily), "dailyN": len(daily),
                       "dailyAvg": _average(daily),
                       "overlaps": overlaps,
                       "dailyDate": latest_day, "rsHistory": points, "curve": curve})
    return result
