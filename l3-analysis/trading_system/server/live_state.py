"""OpenD 临时 facts 的唯一内存 store；不落盘、不进入正式事实表。"""
import threading
import l2_out

_store = {}
_lock = threading.Lock()


def snapshot():
    return _store


def set_snapshot(next_store):
    global _store
    with _lock:
        _store = next_store


def clear():
    set_snapshot({})


def merge_facts(snap, symbol, level, official):
    """共享正式/临时合并：同 asOf 正式优先；只有实际新增的行标为预览。"""
    rows = {r["asOf"]: r for r in (official or []) if r.get("asOf")}
    official_last = max(rows, default=None)
    entry = snap.get((symbol, level), {})
    live_ts = None
    if entry.get("state") != "error":
        for fact in entry.get("facts", []):
            if official_last is None or fact.asOf > official_last:
                rows[fact.asOf] = l2_out.row_of(fact)
                if live_ts is None or fact.asOf > live_ts:
                    live_ts = fact.asOf
    return [rows[t] for t in sorted(rows)], live_ts
