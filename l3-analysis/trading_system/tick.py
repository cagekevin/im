"""一轮的唯一实现。定时和手动跑**同一段代码**，区别只有 trigger。

    scheduler  看开关、看档位窗口（睡觉时段零请求）
    manual     都不看——人按的就是"现在跑"

顺序不可换：
    锁 → 抓 → 补表 → 判定 → 写事件 → 通知 →（收盘档）快照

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

import data_ctx     # noqa: E402
import executor     # noqa: E402
import filelock     # noqa: E402
import notify       # noqa: E402
import notify_telegram  # noqa: E402
import paths_l3 as paths  # noqa: E402
import scheduler    # noqa: E402
import snapshot_page  # noqa: E402
import store        # noqa: E402
import timeutil     # noqa: E402

# 用户的档位：哪几个时刻要开门。**这张表就是调度表本身。**
# 11:33 之后到 16:03 之间不开门——用户在睡觉，30m 信号在下一根收盘就过期（PRD 4.5），
# 那段时间不交易。这是口径，不是漏跑。
SLOTS = ("10:03", "10:33", "11:03", "11:33", "16:03")

SLOT_LEVELS = {
    "10:03": ("30m", "60m"),
    "10:33": ("30m", "60m"),
    "11:03": ("30m", "60m"),
    "11:33": ("30m", "60m", "2h"),
    # 收盘档：判定要用的全部周期。周线还没实测过 time_key，先不加。
    "16:03": ("daily", "30m", "60m", "2h", "4h"),
}

CLOSE_SLOT = "16:03"
MANUAL_LEVELS = SLOT_LEVELS[CLOSE_SLOT]   # 手动 = 全部周期

# 窗口宽限（分钟）。launchd 睡眠期间不累积计时，唤醒后只保证下一次叫醒，
# 不留宽限就会错过收盘档。
WINDOW_MIN = 15


# ---------------------------------------------------------------------------
# 判据（纯函数，可测）
# ---------------------------------------------------------------------------

def _minutes(hhmm):
    return int(hhmm[:2]) * 60 + int(hhmm[3:5])


def in_window(hhmm, slots=SLOTS, delay=3, width=WINDOW_MIN):
    """这个时刻落在哪个档位的窗口里？不在返回 None。

    窗口 = 档位时刻 + `tickDelayMinutes`（数据有几十秒延迟，卡整点会拿到上一根），
    宽度 `width` 分钟。
    """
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
    有没有新数据交给 `scan.fill` 去判断（它已最新就 skip，那是正常，不是失败）。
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
    if trigger == "scheduler":
        if not scheduler.is_enabled():
            return {"trigger": trigger, "skipped": "paused", "now": now_et}
        slot = in_window(now_et[11:16], delay=_delay_minutes())
        if slot is None:
            return {"trigger": trigger, "skipped": "no_slot", "now": now_et}

    try:
        with filelock.exclusive(paths.tick_lock(), blocking=False):
            return _round(trigger, now_et, slot)
    except filelock.LockBusy:
        return {"trigger": trigger, "skipped": "busy", "now": now_et}


def _delay_minutes():
    """`tickDelayMinutes`。只读配置，不建 ctx。"""
    import decide
    params, _version = decide.load_params()
    return int((params or {}).get("tickDelayMinutes") or 3)


def _round(trigger, now_et, slot):
    # 两阶段 ctx：意图 ctx 只读清单/参数/账户状态；补表后新建读取 ctx。
    # facts/bars 是内存缓存，复用补表前的 ctx 就可能读到旧表——
    # 这里用结构（新对象）保证顺序，不靠"记得别提前读"。
    intent_ctx = data_ctx.RoundContext()

    levels = SLOT_LEVELS[slot] if slot else MANUAL_LEVELS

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

    # 快照要先于推送生成：收盘档那条消息的附件就是它。
    snap = None
    if slot == CLOSE_SLOT:
        snap = snapshot_page.generate()
    doc = None if (snap or {}).get("skipped") else (snap or {}).get("path")

    # 只跟定时档位走：手动点按钮不该往频道里发。
    telegram = (notify_telegram.push(b, slot, document=doc)
                if slot else {"skipped": "manual"})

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
