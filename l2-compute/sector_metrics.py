"""板块比较的纯计算。输入由调用方提供，所有窗口按已观察交易日计算。"""
from statistics import mean

import indicators


def _average(values):
    return mean(values) if values else None


def _rs_group(symbols, snapshots):
    points = []
    for doc in snapshots:
        by = doc.get("bySymbol") or {}
        vals = [by[s].get("rs") for s in symbols if isinstance(by.get(s), dict)
                and isinstance(by[s].get("rs"), (int, float))]
        points.append({"date": doc.get("date"), "value": _average(vals), "n": len(vals)})
    return points


def compare(groups, snapshots, facts):
    """groups 为 {名称: [代码]}，facts 为 {代码: 日线事实行}。"""
    # 用日线交易日定位比较日，缺快照保留空位。
    if snapshots:
        last_rs = snapshots[-1].get("date")
        days = sorted({r["asOf"][:10] for rows in facts.values() for r in rows
                       if r.get("asOf") and r["asOf"][:10] <= last_rs})[-21:]
        by_date = {doc.get("date"): doc for doc in snapshots}
        snapshots = [by_date.get(day) or {"date": day} for day in days]
    series = {name: _rs_group(set(symbols), snapshots) for name, symbols in groups.items()}
    universes = [{s for s, v in (doc.get("bySymbol") or {}).items()
                  if isinstance(v, dict) and isinstance(v.get("rs"), (int, float))}
                 for doc in snapshots]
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
    latest_day = max((rows[-1]["asOf"][:10] for rows in facts.values()
                      if rows and rows[-1].get("asOf")), default=None)
    result = []
    for name, symbols in groups.items():
        symbols = list(dict.fromkeys(symbols))
        points = series[name]
        current = points[-1] if points else {}
        changes = {}
        for n in (5, 20):
            old = points[-n-1].get("value") if len(points) > n else None
            new = current.get("value")
            changes[str(n)] = new - old if old is not None and new is not None else None
        comparisons = {}
        for n in (5, 20):
            if len(points) <= n:
                continue
            old, new = points[-n-1], points[-1]
            old_rank, new_rank = ranks[-n-1], ranks[-1]
            comparisons[str(n)] = {
                "dates": [old["date"], new["date"]],
                "members": [old["n"], new["n"]],
                "universe": [len(universes[-n-1]), len(universes[-1])],
                "ranked": [len(old_rank), len(new_rank)],
                "coverageChanged": universes[-n-1] != universes[-1] or
                    set(old_rank) != set(new_rank),
            }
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
            returns[str(n)] = {"value": _average(vals), "n": len(vals)}
        maps = [{r["asOf"][:10]: r["close"] for r in rows if r.get("close") is not None}
                for rows in valid]
        common = sorted(set.intersection(*(set(m) for m in maps)))[-120:] if maps else []
        curve = []
        if common and all(m[common[0]] for m in maps):
            curve = [{"date": d, "value": mean(m[d] / m[common[0]] for m in maps), "n": len(maps)}
                     for d in common]
        result.append({"name": name, "members": symbols, "total": len(symbols),
                       "rs": current.get("value"), "rsN": current.get("n"),
                       "rsDate": current.get("date"), "changes": changes, "comparisons": comparisons,
                       "curveN": len(maps), "curveReason": None if len(curve) >= 2 else
                           ("缺少当日日线" if not maps else "成员共同交易日不足"),
                       "rankChange": old_rank - rank if old_rank is not None and rank is not None else None,
                       "rankCounts": [len(ranks[-21]), len(ranks[-1])] if len(ranks) > 20 else None,
                       "returns": returns, "up": sum(v > 0 for v in daily),
                       "down": sum(v < 0 for v in daily), "dailyN": len(daily),
                       "dailyDate": latest_day, "rsHistory": points, "curve": curve})
    return result
