"""唯一写入口：锁 + 按类型幂等 + 原子追加。

为什么必须只有这一个入口（架构 6.2）：
- 三处各写各的（脚本 / 页面 / 机器人），格式迟早分叉
- 幂等靠约定管不住，必须靠代码
- 并发追加没有锁，一定会写出半行

规矩：
- 任何写事件的地方，只能调 writer.append()，不许 open(path, "a")
- 这个模块不推导状态（那是 events.derive 的事）
- 这个模块不下判断（那是 L3 的事）
"""
import json
import os
import sys
import time
import uuid

import _boot_trading  # noqa: E402,F401  sys.path 只在这里设一次

import appendlog
import events
import filelock
import paths_l3 as paths
import timeutil

def _lock_path():
    """锁文件跟着事件文件走（而不是模块级常量），这样测试里改 EVENTS_PATH 也生效。"""
    return os.path.join(os.path.dirname(events.EVENTS_PATH), ".events.lock")


# ---------------------------------------------------------------------------
# 幂等键：按事件类型定义，不是一套通用键（架构 3.6.1）
# ---------------------------------------------------------------------------

def idempotent_key(event):
    """返回该事件的幂等键元组。类型不认识就抛错，不许静默放过。"""
    t = event.get("type")
    if t == "watch_add":
        # 同一天补跑时可能先补到旧 CD，再遇到新 CD。按 CD 日期区分入池。
        return (t, event.get("date"), event.get("symbol"), event.get("level"),
                event.get("cdDate") or event.get("date"))
    if t == "watch_remove":
        return (t, event.get("date"), event.get("symbol"), event.get("level"))
    if t in ("open", "close"):
        return (t, event.get("tradeId"))
    if t == "review":
        return (t, event.get("tradeId"), event.get("rule"))
    if t == "skipped":
        return (t, event.get("date"), event.get("symbol"),
                event.get("level"), event.get("asOf"))
    raise ValueError("未知事件类型，无法计算幂等键: %r" % t)


def _scan_ledger():
    """扫一遍事件流，一次 IO 同时服务两件事：查重 + 生成 tradeId。

    以前 append 里读两遍（`_make_trade_id` 一遍、`_load_keys` 一遍）。
    事件少时看不出代价，但那是"同一份数据读两次"的典型——
    只要有两个读者，就会有一天一个改了一个没改。

    返回 (keys, open_by_sig, count_by_day)：
      keys          幂等键集合
      open_by_sig   (symbol, level, signalAt) → 已有 tradeId（重试要复用）
      count_by_day  (symbol, level, date) → 当日已开笔数（算 seq）
    """
    keys = set()
    open_by_sig = {}
    count_by_day = {}
    if not os.path.exists(events.EVENTS_PATH):
        return keys, open_by_sig, count_by_day

    bad = 0
    with open(events.EVENTS_PATH, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                bad += 1
                continue

            try:
                keys.add(idempotent_key(e))
            except ValueError:
                pass

            if e.get("type") != "open":
                continue
            day = (e.get("symbol"), e.get("level"), e.get("date"))
            count_by_day[day] = count_by_day.get(day, 0) + 1
            sig = (e.get("symbol"), e.get("level"),
                   e.get("signalAt") or e.get("date"))
            if sig not in open_by_sig:
                open_by_sig[sig] = e.get("tradeId")

    if bad:
        # 半行/损坏行：跳过，但不能不吭声
        print("[writer] 警告：events.jsonl 有 %d 行无法解析，已跳过" % bad,
              file=sys.stderr)
    return keys, open_by_sig, count_by_day


def _next_trade_id(event, open_by_sig, count_by_day):
    """{symbol}-{level}-{date}-{seq}。

    **同一信号的重试必须复用旧 tradeId**（审计第 1 条）：
    否则崩了重启再跑一轮，seq 涨到 2、幂等键跟着变，同一笔就开了两次。
    信号身份 = (symbol, level, signalAt)，没有 signalAt 时退化成 date。

    换信号才是第二笔：平仓后因新 CD 再开，seq 自然 +1，各自独立配对。
    """
    sym, lv, d = event["symbol"], event["level"], event["date"]
    sig = (sym, lv, event.get("signalAt") or d)

    if sig in open_by_sig:
        return open_by_sig[sig] or "%s-%s-%s-1" % (sym, lv, d)

    n = count_by_day.get((sym, lv, d), 0)
    return "%s-%s-%s-%d" % (sym, lv, d, n + 1)


# ---------------------------------------------------------------------------
# 唯一写入口
# ---------------------------------------------------------------------------

def append(event):
    """追加一条事件。返回 {"appended":0|1, "deduped":bool, "eventId":str}。

    流程：校验 → 拿锁 → 查重 → 追加 + fsync → 放锁
    """
    events.validate_event(event)

    os.makedirs(os.path.dirname(events.EVENTS_PATH), exist_ok=True)
    os.makedirs(os.path.dirname(_lock_path()), exist_ok=True)

    with filelock.exclusive(_lock_path()):
        event = dict(event)  # 不改调用方的对象

        # 一遍扫描拿到全部上下文（查重 + 生成 tradeId）
        keys, open_by_sig, count_by_day = _scan_ledger()

        # 先生成 tradeId，再算幂等键。
        # 顺序反了会让不带 tradeId 的 open 的键一直是 ("open", None)，
        # 写进去之后键变成带 tradeId 的，第二次查不到 → 同一笔开两次（审计第 1 条）
        if event["type"] == "open" and not event.get("tradeId"):
            event["tradeId"] = _next_trade_id(event, open_by_sig, count_by_day)

        key = idempotent_key(event)
        if key in keys:
            return {"appended": 0, "deduped": True,
                    "eventId": event.get("eventId", ""),
                    # tradeId 让回显能说出"记到了哪一笔"。
                    # 不返回它，调用方只能再读一遍文件去猜。
                    "tradeId": event.get("tradeId")}

        if not event.get("eventId"):
            event["eventId"] = "evt-%s-%s" % (
                time.strftime("%Y%m%d%H%M%S"), uuid.uuid4().hex[:6])
        if not event.get("recordedAt"):
            event["recordedAt"] = timeutil.now_iso()

        # 追加与 fsync 的实现在 appendlog，和 notify 共用同一份。
        appendlog.append_lines(events.EVENTS_PATH, [event])

        return {"appended": 1, "deduped": False,
                "eventId": event["eventId"],
                "tradeId": event.get("tradeId")}


def truncate():
    """把账本清空成 0 字节文件（不是删掉）。

    为什么由 writer 提供而不是让调用方 open(path, "w")：
    账本文件只有一个 owner。连"清空"也在锁里做，才不会有
    "reset 正在截断、同时有人 append" 这种半行。
    保留文件本身（而不是 unlink）是因为很多地方靠"文件存在"判断，
    缺文件比空文件更容易走到意外分支。
    """
    os.makedirs(os.path.dirname(events.EVENTS_PATH), exist_ok=True)
    with filelock.exclusive(_lock_path()):
        with open(events.EVENTS_PATH, "w", encoding="utf-8") as f:
            f.flush()
            os.fsync(f.fileno())


# ---------------------------------------------------------------------------
# 一行命令行（补录用，与页面共用同一个 append）
# ---------------------------------------------------------------------------

def main():
    import argparse
    ap = argparse.ArgumentParser(description="写一条事件（唯一写入口）")
    ap.add_argument("type", choices=events.VALID_TYPES)
    ap.add_argument("symbol")
    ap.add_argument("level", choices=events.VALID_LEVELS)
    ap.add_argument("--date", default=None)
    ap.add_argument("--price", type=float, default=None)
    ap.add_argument("--qty", type=float, default=None)
    ap.add_argument("--trade-id", default=None)
    ap.add_argument("--reason", default="")
    ap.add_argument("--source", default="user")
    a = ap.parse_args()

    ev = {
        "date": a.date or timeutil.today(),
        "type": a.type,
        "symbol": a.symbol,
        "level": a.level,
        "source": a.source,
    }
    if a.price is not None:
        ev["price"] = a.price
    if a.qty is not None:
        ev["qty"] = a.qty
    if a.trade_id:
        ev["tradeId"] = a.trade_id
    if a.reason:
        ev["reason"] = a.reason

    print(json.dumps(append(ev), ensure_ascii=False))


if __name__ == "__main__":
    main()
