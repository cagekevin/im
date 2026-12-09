"""全标的实时快照的**唯一内存 store**。不落盘、不进判定/账本。

和 `live_state` 的分工（两者别混）：
- `quote_state`：价格/涨跌，全标的，**给页面显示**（PLAN-20）
- `live_state`：K 线 LiveFact（梯子/CD/位置），只给告警求值（PLAN-13）

读写约定：写时整体换 reference（`set_snapshot`），读无锁。
app.py 的轮询线程写，read_model 的 HTTP 线程读。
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


def clear():
    set_snapshot({})
