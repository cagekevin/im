"""事件流：只追加，状态由事件推导。这是唯一真相。

为什么单独一个模块（ADR-0004）：
  观察池、持仓、账本都从同一份事件推导出来。
  如果各自维护一份列表，必然漂移（改了观察池忘了改账本）。

推导规则：
  观察池 = 有 cd 且无对应 remove 的 (symbol, level)
  持仓   = 有 open 且无对应 close 的 (symbol, level)
  账本   = 所有 close + 对应 open

配对键是 (symbol, level) —— 同一只票的不同周期是独立的两条线。
"""
import json
import os

import paths

EVENTS_PATH = os.path.join(paths.ROOT, "l3-analysis", "trading-system", "state", "events.jsonl")

VALID_TYPES = ("cd", "remove", "open", "close")
VALID_LEVELS = ("daily", "30m", "2h", "4h", "weekly")


def load_events():
    """读全部事件，按日期升序。文件不存在返回空列表。"""
    if not os.path.exists(EVENTS_PATH):
        return []
    out = []
    for line in open(EVENTS_PATH, encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        if e.get("type") in VALID_TYPES and e.get("symbol") and e.get("level"):
            out.append(e)
    out.sort(key=lambda e: e.get("date", ""))
    return out


def append_event(event):
    """追加一条事件。只校验必填字段，不修改历史。"""
    for k in ("date", "type", "symbol", "level"):
        if not event.get(k):
            raise ValueError("事件缺字段 %s: %r" % (k, event))
    if event["type"] not in VALID_TYPES:
        raise ValueError("未知事件类型: %s" % event["type"])
    if event["level"] not in VALID_LEVELS:
        raise ValueError("未知级别: %s" % event["level"])
    os.makedirs(os.path.dirname(EVENTS_PATH), exist_ok=True)
    with open(EVENTS_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")


def derive(events=None, as_of=None):
    """从事件推导当前状态。

    返回 {
      "watchlist": [{symbol, level, cdDate, direction, days}],
      "positions": [{symbol, level, openDate, entry, resonance}],
      "ledger":    [{symbol, level, openDate, entry, closeDate, exit, ret, days, reason}]
    }
    """
    if events is None:
        events = load_events()
    # 观察天数要算到"今天"。不传就用事件流里最新的日期。
    if as_of is None and events:
        as_of = max(e.get("date", "") for e in events)

    watch = {}      # (sym, level) -> cd 事件
    removed = set()
    positions = {}  # (sym, level) -> open 事件
    ledger = []

    for e in events:
        key = (e["symbol"], e["level"])
        t = e["type"]
        if t == "cd":
            watch[key] = e
            removed.discard(key)
        elif t == "remove":
            removed.add(key)
            watch.pop(key, None)
        elif t == "open":
            positions[key] = e
        elif t == "close":
            op = positions.pop(key, None)
            if op:
                entry = op.get("price") or 0
                exit_ = e.get("price") or 0
                ledger.append({
                    "symbol": e["symbol"],
                    "level": e["level"],
                    "openDate": op.get("date"),
                    "entry": entry,
                    "closeDate": e.get("date"),
                    "exit": exit_,
                    "ret": round((exit_ / entry - 1) * 100, 2) if entry else None,
                    "days": _days_between(op.get("date"), e.get("date")),
                    "reason": e.get("reason", ""),
                    "resonance": op.get("resonance"),
                })

    watchlist = []
    for (sym, level), cd in watch.items():
        watchlist.append({
            "symbol": sym,
            "level": level,
            "cdDate": cd.get("date"),
            "direction": cd.get("direction", "buy"),
            "days": _days_between(cd.get("date"), as_of),
        })
    watchlist.sort(key=lambda x: (x["cdDate"] or ""))

    pos_list = [{
        "symbol": k[0], "level": k[1],
        "openDate": v.get("date"),
        "entry": v.get("price"),
        "resonance": v.get("resonance"),
    } for k, v in positions.items()]

    return {"watchlist": watchlist, "positions": pos_list, "ledger": ledger}


def _days_between(d1, d2):
    """两个日期相差几天。d2 为空时算到今天（用最后一条事件日期近似）。"""
    import datetime
    if not d1:
        return None
    a = datetime.date.fromisoformat(d1)
    if not d2:
        return None
    b = datetime.date.fromisoformat(d2)
    return (b - a).days


def main():
    """命令行入口：记录事件 / 查看状态。

    用法：
      python events.py show
      python events.py cd      US.QQQ daily buy   [--date 2026-12-03]
      python events.py remove  US.QQQ daily 跌破下沿
      python events.py open    US.QQQ daily 672.16 [--resonance 2]
      python events.py close   US.QQQ daily 690.00 破下沿
    """
    import sys
    import datetime
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    opts = {}
    for i, a in enumerate(sys.argv[1:]):
        if a.startswith("--") and i + 2 <= len(sys.argv) - 1:
            opts[a[2:]] = sys.argv[i + 2]

    if not args or args[0] == "show":
        print(json.dumps(derive(), ensure_ascii=False, indent=2))
        return

    cmd = args[0]
    date = opts.get("date") or datetime.date.today().isoformat()
    if len(args) < 3:
        print("缺参数。用法见 python events.py 无参数")
        sys.exit(1)
    symbol, level = args[1], args[2]

    if cmd == "cd":
        direction = args[3] if len(args) > 3 else "buy"
        append_event({"date": date, "type": "cd", "symbol": symbol,
                      "level": level, "direction": direction})
        print("已记录 CD：%s %s %s %s" % (symbol, level, direction, date))
    elif cmd == "remove":
        reason = args[3] if len(args) > 3 else ""
        append_event({"date": date, "type": "remove", "symbol": symbol,
                      "level": level, "reason": reason})
        print("已移除观察：%s %s（原因：%s）" % (symbol, level, reason or "未填"))
    elif cmd == "open":
        price = float(args[3]) if len(args) > 3 else 0.0
        ev = {"date": date, "type": "open", "symbol": symbol, "level": level, "price": price}
        if opts.get("resonance"):
            ev["resonance"] = int(opts["resonance"])
        append_event(ev)
        print("已记录开仓：%s %s @ %.2f" % (symbol, level, price))
    elif cmd == "close":
        price = float(args[3]) if len(args) > 3 else 0.0
        reason = args[4] if len(args) > 4 else ""
        append_event({"date": date, "type": "close", "symbol": symbol,
                      "level": level, "price": price, "reason": reason})
        print("已记录平仓：%s %s @ %.2f（%s）" % (symbol, level, price, reason or "未填"))
    else:
        print("未知命令: %s" % cmd)
        sys.exit(1)


if __name__ == "__main__":
    main()
