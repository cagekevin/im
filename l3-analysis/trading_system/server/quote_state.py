"""全标的实时快照的**唯一内存 store**。不落盘、不进判定/账本。

和 `live_state` 的分工（两者别混）：
- `quote_state`：价格/涨跌，全标的，**给页面显示**（PLAN-20）
- `live_state`：K 线 LiveFact（梯子/CD/位置），给图表预览及既有告警求值（PLAN-42）

读写约定：写时整体换 reference（`set_snapshot`），读无锁。
app.py 广覆盖快照及订阅报价合并写，RoundContext 单请求取快照。
"""
import threading

# dict[symbol] = {"symbol": str, "price": float, "chgPct": float, "asOf": str, "source": str}
_store = {}
_lock = threading.Lock()


def snapshot():
    """当前快照（只读，调用方不许原地改）。"""
    return _store


def set_snapshot(next_store):
    """整体换 reference——读方拿到的要么是旧、要么是新，不会读到半更新状态。"""
    global _store
    with _lock:
        _store = next_store


def merge(records, symbols=None):
    """慢快报价共用现有 store，按真实行情时刻更新，拒绝迟到快照覆盖。"""
    global _store
    from timeutil import parse
    with _lock:
        nxt = {s: v for s, v in _store.items() if symbols is None or s in symbols}
        for sym, rec in records.items():
            ts = parse(rec.get("asOf"))
            prev = nxt.get(sym, {})
            prev_ts = parse(prev.get("asOf"))
            if ts is not None and (prev_ts is None or ts > prev_ts or
                    (ts == prev_ts and rec.get("source") == "futu_push")):
                nxt[sym] = rec
        _store = nxt


def clear():
    set_snapshot({})
