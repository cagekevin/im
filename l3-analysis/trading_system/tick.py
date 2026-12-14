"""一轮的唯一实现。定时和手动跑**同一段代码**，区别只有 trigger。

    scheduler  看开关、看档位窗口（睡觉时段零请求）
    manual     都不看——人按的就是"现在跑"

顺序不可换：
    锁 → 抓 → 补表 → 判定 → 写事件 → 快照 → 通知

刷新的时刻（`slots`）和推送的时刻（`notifyAt`）是两件事：
刷新档只管抓数补表，只有正好落在 `notifyAt` 的那一档才发消息；
`notifyAt` 不在任何刷新档上时，走 `_push_only`——只读事实表发消息，不抓盘。

**锁覆盖整轮，包括抓数。** 抓数几分钟，分段会多出"抓到一半被插进来"的状态；
两轮同时读-判-写时，`writer` 的锁只包单行写入，挡不住两笔 open。
撞上就返回 busy，让页面说一句"上一轮还在跑"——不排队，排队才是复杂的那个方案。

为什么抓数走子进程：L3 看不见 L1（`_boot_trading` 的 sys.path 里没有它），
所以只能敲门。脚本路径经 `l2_in.adapter_dir` 取，不在 L3 里拼 `l1-base/`。
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

import _boot_trading  # noqa: E402,F401  sys.path 只在这里设一次

import alert_service  # noqa: E402
import data_ctx     # noqa: E402
import executor     # noqa: E402
import filelock     # noqa: E402
import notify       # noqa: E402
import notify_discord  # noqa: E402
import paths_l3 as paths  # noqa: E402
import periods      # noqa: E402
import scheduler    # noqa: E402
import snapshot_page  # noqa: E402
import store        # noqa: E402
import timeutil     # noqa: E402

# 档位表住在 intent.json（意图），唯一读者是 `decide.intent()`。
# 档位只有时刻——每档都抓全周期，没有"这档刷这些、那档刷那些"。
# 这里一行常量都不留——写死就是分叉的起点。


# ---------------------------------------------------------------------------
# 判据（纯函数，可测）
# ---------------------------------------------------------------------------

def _minutes(hhmm):
    return int(hhmm[:2]) * 60 + int(hhmm[3:5])


def _schedule():
    """档位表。唯一来源是意图配置，本文件不缓存、不兜底。"""
    import decide
    return decide.intent()["schedule"]


def in_window(hhmm, slots=None, delay=None, width=None):
    """这个时刻落在哪个档位的窗口里？不在返回 None。

    窗口 = 档位时刻 + `delayMinutes`（数据有几十秒延迟，卡整点会拿到上一根），
    宽度 `windowMinutes` 分钟。

    四个参数都能显式传（纯函数、可测）；省略时从配置取。调用方一次读配置后
    全部传入，避免同一轮里读两遍。
    """
    if slots is None or width is None:
        sked = _schedule()
        slots = sked["slots"] if slots is None else slots
        width = sked["windowMinutes"] if width is None else width
    if delay is None:
        delay = _delay_minutes()

    now = _minutes(hhmm)
    for slot in slots:
        start = _minutes(slot) + delay
        if start <= now <= start + width:
            return slot
    return None


# ---------------------------------------------------------------------------
# 抓数（子进程，不 import L1）
# ---------------------------------------------------------------------------

def _kline_script():
    import l2_in
    return os.path.join(l2_in.adapter_dir("futu-rest"), "kline.mjs")


def fetch(symbols, levels):
    """调 L1 的脚本抓 K 线。返回 {ok, periods, failed}。

    成败**不看退出码的细节、不解析日志文本**——只看进程是否报错，
    有没有新数据交给 `scan.fill` 去判断（它按 asOf 决定补哪几根或重算末根，这是正常，不是失败）。
    """
    if not symbols or not levels:
        return {"ok": True, "periods": [], "failed": []}

    script = _kline_script()
    tmpdir = tempfile.mkdtemp(prefix="tick-list-")
    failed = []
    try:
        list_path = os.path.join(tmpdir, "list.json")
        with open(list_path, "w", encoding="utf-8") as f:
            # 清单是一次性投影：交易清单是意图，落一份静态副本必然和它分叉。
            json.dump({"symbols": [{"code": s} for s in symbols]}, f)

        for lv in levels:
            proc = subprocess.run(
                ["node", script, "--list", list_path, "--period", lv],
                cwd=paths.ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace")
            if proc.returncode != 0:
                failed.append({"level": lv, "code": proc.returncode})
                print("[tick] 抓数失败 %s（退出码 %d）" % (lv, proc.returncode),
                      file=sys.stderr)
    finally:
        import shutil
        shutil.rmtree(tmpdir, ignore_errors=True)

    return {"ok": not failed, "periods": list(levels), "failed": failed}


# ---------------------------------------------------------------------------
# 一轮
# ---------------------------------------------------------------------------

def tick(trigger="manual", now=None):
    """跑一轮。返回结果字典；`skipped` 非空表示这一轮什么都没做。"""
    now_et = now or timeutil.now_iso()

    # 先判"要不要跑"，再拿锁。不需要跑的时候连锁都不碰——
    # 而且这一步不建 ctx，不开文件，是真正的零成本。
    slot = None
    sked = None
    if trigger == "scheduler":
        if not scheduler.is_enabled():
            return {"trigger": trigger, "skipped": "paused", "now": now_et}
        sked = _schedule()
        hhmm = now_et[11:16]
        slot = in_window(hhmm, sked["slots"], _delay_minutes(),
                         sked["windowMinutes"])
        if slot is None:
            # 推送时刻可以独立于刷新档：那一分钟不抓数，只把现成的事实表发出去。
            at = in_window(hhmm, sked["notifyAt"], _delay_minutes(),
                           sked["windowMinutes"])
            if at is not None:
                return _push_only(trigger, now_et, sked, at)
            return {"trigger": trigger, "skipped": "no_slot", "now": now_et}

    try:
        with filelock.exclusive(paths.tick_lock(), blocking=False):
            return _round(trigger, now_et, slot, sked)
    except filelock.LockBusy:
        return {"trigger": trigger, "skipped": "busy", "now": now_et}


def _push_only(trigger, now_et, sked, at):
    """只发不抓：刷新档之外的推送时刻走这里。

    数据用现成的事实表，**不碰 L1**——收盘后那批数据已经在表里了，
    为了发一条消息再抓一遍盘，是把"打扰用户"和"抓数据"又混成一件事。
    """
    try:
        with filelock.exclusive(paths.tick_lock(), blocking=False):
            b = data_ctx.RoundContext().build()
            snap = snapshot_page.generate()
            doc = None if (snap or {}).get("skipped") else (snap or {}).get("path")
            telegram = notify_discord.push(b, at, document=doc)
            return {
                "trigger": trigger, "slot": at, "now": now_et,
                "symbols": 0, "levels": [],
                "fetch": {"ok": True, "periods": [], "failed": []},
                "factsWritten": 0, "asOf": b.get("as_of"),
                "decisions": len(b.get("decisions") or []),
                "events": {}, "messages": [], "telegram": telegram,
                "snapshot": snap, "skipped": None, "pushOnly": True,
            }
    except filelock.LockBusy:
        return {"trigger": trigger, "skipped": "busy", "now": now_et}


def _delay_minutes():
    """`delayMinutes`（调度口径，在 `intent.json` 的 schedule 里）。

    **缺键就报错，不兜默认值。** 兜了就是"配置删掉这一项，
    系统照样按 3 分钟跑"——配置说了不算，而且没人会发现。
    """
    return _schedule()["delayMinutes"]


def _round(trigger, now_et, slot, sked=None):
    sked = sked or _schedule()
    # 两阶段 ctx：意图 ctx 只读清单/参数/账户状态；补表后新建读取 ctx。
    # facts/bars 是内存缓存，复用补表前的 ctx 就可能读到旧表——
    # 这里用结构（新对象）保证顺序，不靠"记得别提前读"。
    intent_ctx = data_ctx.RoundContext()

    # 每档都抓全周期：档位只决定"几点刷"，不决定"刷什么"。
    # 手动与定时同一份——人手按下去要的就是完整数据。
    levels = periods.order(periods.KNOWN)

    # 标的 = 清单全部 ∪ 持仓。持仓票即使被移出清单也必须盯，否则永远平不掉。
    symbols = list(intent_ctx.watch_symbols)
    for p in intent_ctx.state["positions"]:
        if p["symbol"] not in symbols:
            symbols.append(p["symbol"])

    fetched = fetch(symbols, levels)

    # 先补表再判定。build 读的是事实表，所以顺序不能反。
    facts_written = executor.fill_facts(intent_ctx)
    store.clear_cache()             # 同一进程里（网页按钮）也保证读到新表

    read_ctx = data_ctx.RoundContext()   # 补表后新建，杜绝旧缓存
    b = read_ctx.build()                 # 整轮只 build 一次，通知用同一份
    events = executor.commit(b, read_ctx)
    messages = notify.generate(b)

    # 告警（PLAN-13）：数据驱动，REST 补表后求值。独立 try——告警失败不影响记账。
    try:
        alert_service.evaluate(read_ctx, symbols)
    except Exception:  # noqa: BLE001
        import traceback
        traceback.print_exc(file=sys.stderr)

    # 每一轮都出快照：同一天里后一轮覆盖前一轮，最后留下的就是当天定稿。
    # 历史日不覆盖（由 snapshot_page.generate 判）。快照要先于推送生成，
    # 那条消息的附件就是它。
    snap = None
    if slot:
        snap = snapshot_page.generate()
    doc = None if (snap or {}).get("skipped") else (snap or {}).get("path")

    # 推送只认 notifyAt 那几个时刻：其它档刷完只是把数据落进事实表，不打扰用户。
    # 手动点按钮不发——人按下去是取数，不是发频道。
    if not slot:
        telegram = {"skipped": "manual"}
    elif slot in sked["notifyAt"]:
        telegram = notify_discord.push(b, slot, document=doc)
    else:
        telegram = {"skipped": "not_notify_slot"}

    result = {
        "trigger": trigger, "slot": slot, "now": now_et,
        "symbols": len(symbols), "levels": list(levels),
        "fetch": fetched, "factsWritten": facts_written,
        "asOf": b.get("as_of"), "decisions": len(b.get("decisions") or []),
        "events": events, "messages": messages, "telegram": telegram,
        "snapshot": snap, "skipped": None,
    }
    return result


def main():
    ap = argparse.ArgumentParser(description="跑一轮：抓数 → 补表 → 判定 → 记账 → 通知")
    ap.add_argument("--trigger", default="manual", choices=("scheduler", "manual"),
                    help="scheduler 看开关和档位；manual 都不看（默认）")
    ap.add_argument("--now", default=None,
                    help="ISO8601（美东）。只影响档位判断，不改抓数闸门——验收用")
    ap.add_argument("--json", action="store_true", help="输出完整 JSON（调试用）")
    args = ap.parse_args()

    r = tick(args.trigger, args.now)

    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    elif r.get("skipped") == "no_slot":
        # 每分钟敲一次，这是常态。写进来就是一天 1440 行噪音，把真事埋掉。
        pass
    else:
        print(_one_line(r))

    # 抓数失败 → 退出码非 0。launchd 会把它记进 launchctl list 的 last exit status，
    # 这是"跑挂了"最省事、也不需要新状态文件的留痕方式。
    return 1 if (r.get("fetch") or {}).get("failed") else 0


def _one_line(r):
    """一轮一行。日志就是给人看的，别让人去 JSON 里找结论。"""
    if r.get("skipped"):
        return "[tick] %s %s" % (r["now"][:16], r["skipped"])

    ev = r.get("events") or {}
    failed = (r.get("fetch") or {}).get("failed") or []
    parts = [
        "[tick] %s" % r["now"][:16],
        "%s/%s" % (r["trigger"], r["slot"] or "-"),
        "抓 %d 周期 %d 只" % (len(r["levels"]), r["symbols"]),
        "补 %s 行" % r["factsWritten"],
        "判定 %s 条" % r["decisions"],
        "入池%d 开%d 平%d 跳%d" % (ev.get("watch_add", 0), ev.get("open", 0),
                                   ev.get("close", 0), ev.get("skip", 0)),
    ]
    tg = r.get("telegram") or {}
    if tg.get("ok"):
        parts.append("TG ok")
    elif tg.get("ok") is False:
        parts.append("!! TG 失败")
    if r.get("snapshot"):
        parts.append("快照 ok" if r["snapshot"].get("path") else "快照跳过")
    if failed:
        parts.append("!! 抓数失败 %s" % ",".join(f["level"] for f in failed))
    return " · ".join(parts)


if __name__ == "__main__":
    sys.exit(main())
