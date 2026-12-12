"""OpenD 盘中 live 的**唯一内存 store**。不落盘、不进判定/账本。

读写约定：写时整体换 reference（`set_snapshot`），读无锁。
app.py 的轮询线程写，read_model 的 HTTP 线程读——两边都只认这个模块。
"""
import threading

# dict[(symbol, period)] = {"raw": {time_key: bar}, "fact": Fact, "fetched_at": str}
# 键名是 raw（app.py 的 `_opend_kline_tick` 读写都用它）；PLAN-13 求值取 time_key 从这里取，
# 不用 fact.asOf——后者被换成 fetched_at，每分钟变。
_store = {}
_lock = threading.Lock()


def snapshot():
    """当前 live 快照（只读，调用方不许原地改）。"""
    return _store


def set_snapshot(next_store):
    """整体换 reference——读方拿到的要么是旧、要么是新，不会读到半更新状态。"""
    global _store
    with _lock:
        _store = next_store


def clear():
    set_snapshot({})
