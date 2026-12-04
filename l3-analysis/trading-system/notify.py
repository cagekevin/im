"""Message 生成：Decision / Anomaly → messages.jsonl。**只入库，不推送。**

为什么不推送（P5-a）：
推送渠道是 P5-c 的事。先把"生成得对不对"和"推得出去"分开，
否则一条推错的消息收不回来，而你还以为它通知了。

口径（2026-12-04 定死，P5-c 之前不许改）：

1. **只发 `Decision.action ∈ {open, close}`**，`skip` 不发。
   `not_in_pool` / `lifecycle_used` 是"本来没资格"，额度/概念挡的是"排序后放弃"，
   都不是要你做决定的事。今天 9 条穿出全是 skip，发出去就是 9 条噪音。

2. **Anomaly 只发 `warn` 的**。`out_of_scope` 这类常态汇总如果天天发，
   键里的日期一变就是新消息——每天一条，三天后你就开始无视它了。
   **"不发"不等于"不报"**：info 类仍然进 `/api/anomalies`。

3. **dedupKey 按 kind 拼，不含标题、不含"当前时间"**。
   标题改一个字就变成新消息，重复推就是这么来的。

4. **只支持今天**。`executor.build(date)` 的 date 只是标签，扫的仍是今天的数据，
   传一个昨天会生成"昨天的消息 + 今天的行情"——后见之明，而且发出去了收不回。
"""
import fcntl
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
# notify 是 L3：它把 Decision 变成给人看的消息。L2 在 l2-processing/。
_L2 = os.path.abspath(os.path.join(_HERE, "..", "..", "l2-processing"))
sys.path.insert(0, _HERE)
sys.path.insert(0, _L2)
sys.path.insert(0, os.path.join(_L2, "trading"))  # L2 交易线：events / writer

import events
import executor
import paths
import periods
import timeutil

# 异常分等级。**未知 kind 默认 warn**——新加的异常类型不报，等于白加。
ANOMALY_SEVERITY = {
    "position_no_bar": "warn",      # 持仓卡死，平不掉
    "orphan_close": "warn",         # 账本少一笔
    "missing_index": "warn",        # 破位数不可信 → 额度可能算错
    "market_stale": "warn",         # 全市场过期，本轮不开不平
    "duplicate_watch": "warn",      # 同一票被入了两次池
    "open_without_tradeId": "warn", # 无法配对平仓
    "stale_data": "info",           # 逐只落后，页面能看
    "out_of_scope": "info",         # 41 只旧文件的常态
    "missing_data": "info",         # 清单里缺文件，页面能看
    "level_partial": "info",        # 周期覆盖不足，页面能看
    "level_missing": "warn",        # L1 没给、L2 也算不出
    "level_derived": "info",        # L1 没给但 L2 能兜底，不是故障
    "level_invalid": "warn",        # 意图里的周期名不认识
}


def severity_of(kind):
    return ANOMALY_SEVERITY.get(kind, "warn")


def _short(symbol):
    return str(symbol or "").replace("US.", "")


def _decision_msg(d, b):
    """开仓 / 平仓 → 一条消息。标题给人看，用中文级别名。"""
    level_cn = periods.cn(d.level)
    if d.action == "open":
        title = "%s %s 开仓" % (_short(d.symbol), level_cn)
        body = "收盘 %.2f · %s" % (d.price, d.detail or "穿出上沿")
        key = "open|%s|%s|%s" % (d.symbol, d.level, d.signalAt or b["as_of"])
    else:
        title = "%s %s 平仓" % (_short(d.symbol), level_cn)
        body = "收盘 %.2f · %s" % (d.price, d.detail or "跌破下沿")
        key = "close|%s" % d.tradeId

    return {
        "type": "message",
        "kind": d.action,
        "symbol": d.symbol,
        "level": d.level,
        "severity": "action",
        "title": title,
        "body": body,
        "dedupKey": key,
        "read": False,
    }


def _anomaly_msg(a, b):
    kind = a.get("kind") or "unknown"
    sym = a.get("symbol")
    return {
        "type": "message",
        "kind": "anomaly",
        "symbol": sym,
        "level": a.get("level"),
        "severity": severity_of(kind),
        "title": "%s%s" % (kind, (" · " + _short(sym)) if sym else ""),
        "body": a.get("detail") or "",
        # 键里**带日期**：同一天只发一次，跨天是新的提醒。
        # 不带日期的话，异常修好后再复发永远不会再提醒——那比天天吵更糟。
        # （天天吵的问题由 severity 分级解决：常态汇总类根本不到这里）
        "dedupKey": "anomaly|%s|%s|%s" % (kind, sym or "-", b["today"]),
        "read": False,
    }


def from_build(b):
    """`executor.build()` 的结果 → 消息列表。纯函数，不写盘（便于单测）。"""
    out = []
    for d in b["decisions"]:
        if d.action in ("open", "close"):
            out.append(_decision_msg(d, b))
    for a in b["anomalies"]:
        if severity_of(a.get("kind")) == "warn":
            out.append(_anomaly_msg(a, b))
    return out


def _existing(path, prefix=""):
    """返回 (已有 dedupKey 集合, 该秒已用到的最大序号)。

    序号必须接着已有的往下数——同一秒内两次 append 各自有新消息时，
    都从 01 开始就会撞 id，而 id 是 read / delivery 的唯一引用。
    """
    keys, seq = set(), 0
    if not os.path.exists(path):
        return keys, seq
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if row.get("type") != "message":
                continue
            keys.add(row.get("dedupKey"))
            mid = row.get("id") or ""
            if prefix and mid.startswith(prefix):
                tail = mid.rsplit("-", 1)[-1]
                if tail.isdigit():
                    seq = max(seq, int(tail))
    return keys, seq


def append(messages, now=None):
    """只追加写。返回 {appended, deduped, total}。

    锁 + 幂等 + fsync，和 writer 同一套思路——只是另一个文件。
    """
    # 一条都没有就别碰文件：0 条却建出 .lock，看起来像"写过了"
    if not messages:
        return {"appended": 0, "deduped": 0, "total": 0}

    path = paths.messages_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    stamp = (now or timeutil.now_iso())
    day = stamp[:10].replace("-", "")
    hhmmss = stamp[11:19].replace(":", "")

    prefix = "msg-%s-%s-" % (day, hhmmss)

    with open(path + ".lock", "a+") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        try:
            seen, seq = _existing(path, prefix)
            fresh = []
            for m in messages:
                if m["dedupKey"] in seen:
                    continue
                seen.add(m["dedupKey"])
                fresh.append(m)

            rows = []
            for i, m in enumerate(fresh, 1):
                row = dict(m)
                row["id"] = "%s%02d" % (prefix, seq + i)
                row["createdAt"] = stamp
                rows.append(row)

            if rows:
                with open(path, "a", encoding="utf-8") as f:
                    for row in rows:
                        f.write(json.dumps(row, ensure_ascii=False) + "\n")
                    f.flush()
                    os.fsync(f.fileno())

            return {"appended": len(rows),
                    "deduped": len(messages) - len(rows),
                    "total": len(messages)}
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def _summary(b, info):
    opens = sum(1 for d in b["decisions"] if d.action == "open")
    closes = sum(1 for d in b["decisions"] if d.action == "close")
    skips = sum(1 for d in b["decisions"] if d.action == "skip")
    warn = sum(1 for a in b["anomalies"] if severity_of(a.get("kind")) == "warn")
    info.update({"date": b["today"], "runId": b["runId"],
                 "open": opens, "close": closes, "skip": skips,
                 "warnAnomaly": warn, "infoAnomaly": len(b["anomalies"]) - warn})
    return info


def generate(b):
    """**主入口**：拿一次 build 的结果生成并入库。

    tick 里必须用这个，把 executor 用的**同一个 b** 传进来。
    再 build 一次的话，derive() 看到的是"已经持仓"，
    decide 会给 already_open，过滤后 0 条——账本记了、通知没发。
    """
    return _summary(b, append(from_build(b)))


def run(date=None):
    """CLI：自己 build 一次。**只用于 executor 写事件之前**。

    为什么保留：手动补发、调试、看"如果现在跑会开哪几只"。
    为什么不能放进 tick：executor 写完之后再跑它，事件流里已经有一笔 open，
    derive → decide 得到 already_open，action ∈ {open, close} 过滤后是 0 条。
    下面的 `afterExecutor` 就是用来让这种误用现形的。
    """
    today = timeutil.today()
    if date and date != today:
        raise ValueError(
            "notify 只支持今天（收到 %s，今天是 %s）。"
            "build(date) 的 date 只是标签，扫的仍是今天的数据——"
            "生成历史消息等于后见之明。" % (date, today))

    b = executor.build("daily")
    info = generate(b)

    # 今天已经有 open/close 事件 = executor 已经跑过 = 这次 run 漏了通知
    done = [e for e in events.load_events()
            if e.get("date") == b["today"] and e.get("type") in ("open", "close")]
    info["afterExecutor"] = len(done)
    return info


def explain(info):
    """人话。0 条也要说清楚为什么是 0，不许静默。"""
    text = ("notify %s：生成 %d 条（新增 %d，去重 %d）｜open %d / close %d，"
            "warn 异常 %d｜未发：skip %d 条、info 异常 %d 条"
            % (info["date"], info["total"], info["appended"], info["deduped"],
               info["open"], info["close"], info["warnAnomaly"],
               info["skip"], info["infoAnomaly"]))
    if info.get("afterExecutor"):
        text += ("\n  ⚠ 今天已有 %d 笔 open/close 事件，executor 可能已经跑过。"
                 "tick 里应调 notify.generate(b) 复用同一份 build，不要再跑 run()。"
                 % info["afterExecutor"])
    return text


def main():
    if len(sys.argv) > 1:
        print("notify 不接受参数（--date 会生成历史消息，属于后见之明）",
              file=sys.stderr)
        return 2
    try:
        info = run()
    except ValueError as exc:
        print("[notify] %s" % exc, file=sys.stderr)
        return 2
    print(explain(info))
    return 0


if __name__ == "__main__":
    sys.exit(main())
