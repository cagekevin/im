"""Fact / Signal 每日落盘。

为什么要有这一层（P4-a 的隐藏前置）：
`scan.py` 是纯函数、不写盘（这是对的）。但没有落盘，`/api/daily?date=2026-12-03`
就只能"用今天的代码重算昨天"——PRD 3.5.1 明令禁止。

落盘规则（和事件流同一套思路，不许换）：
- **只追加**，永不覆盖。
- **写键和读键不是同一个**（2026-12-04 修）：
    写键 `(symbol, level, asOf, calcRev)` —— 不同算法版本的行并存，都留着。
    读键 `(symbol, level, asOf)` —— 取 `calcRev` **最大**那份；同 rev 取最后一行。
  只用写键去读的话，rev=1 和 rev=2 会并排返回，谁在文件里靠后谁赢——
  升级后只要有一次旧代码的跑批落在后面，历史页就会拿旧公式的结果。
- 文件按**跑的日期**分（`facts-YYYY-MM-DD.jsonl`），行里的 `asOf` 是数据截止。
  两者不是一回事：12-04 早上跑，数据可能还停在 12-03。

主键里的 `calcRev` 来自 Fact.rev（当前恒 1）。**改公式必须 +1**，
否则新旧算法的行会被当成同一份，只按"后写胜出"选。
"""
import fcntl
import json
import os
import sys
from dataclasses import asdict

_HERE = os.path.dirname(os.path.abspath(__file__))
# store 是 L3 的落盘层：写 Fact/消息。L2 在 l2-processing/。
_L2 = os.path.abspath(os.path.join(_HERE, "..", "..", "..", "l2-processing"))
sys.path.insert(0, _HERE)                     # server
sys.path.insert(0, os.path.dirname(_HERE))    # trading-system（L3）
sys.path.insert(0, _L2)                       # L2 根（scan / paths）
sys.path.insert(0, os.path.join(_L2, "trading"))  # L2 交易线（events / writer）

import executor
import paths
import scan
import timeutil

WRITE_KEY = ("symbol", "level", "asOf", "calcRev")
READ_KEY = ("symbol", "level", "asOf")


def _lock_path(path):
    return path + ".lock"


def _append(path, rows):
    """追加若干行并 fsync。同一文件的并发写靠 fcntl 排他锁。"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(_lock_path(path), "a+") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        try:
            with open(path, "a", encoding="utf-8") as f:
                for row in rows:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
                f.flush()
                os.fsync(f.fileno())
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def _line(obj, run_id, observed_at):
    d = asdict(obj) if hasattr(obj, "__dataclass_fields__") else dict(obj)
    d["runId"] = run_id
    d["observedAt"] = observed_at
    d["calcRev"] = getattr(obj, "rev", 1)
    return d


def append_run(b, date=None):
    """把一轮 build 的 Fact/Signal 落盘。返回写了多少行。"""
    date = date or b["today"]
    run_id, observed = b["runId"], b["observed_at"]

    facts = [_line(f, run_id, observed) for f in b["facts"]]
    signals = [_line(s, run_id, observed) for s in b["signals"]]

    _append(paths.l2_facts(date), facts)
    _append(paths.l2_signals(date), signals)
    return {"date": date, "runId": run_id,
            "facts": len(facts), "signals": len(signals),
            "path": os.path.relpath(paths.l2_facts(date), paths.ROOT)}


def load_facts(date):
    """读某天的 Fact：同一根 Bar 只留 calcRev 最大的一份。

    rev 相同时后写胜出（同一次跑里出现重复行，属于上层的 bug，但读侧要稳）。
    没有落盘返回 None —— 调用方必须返回 `not_archived`，
    **不许**临时重算一份冒充历史（那是用后见之明伪造当时）。
    """
    path = paths.l2_facts(date)
    if not os.path.exists(path):
        return None

    best = {}
    bad = 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                bad += 1
                continue
            key = tuple(row.get(k) for k in READ_KEY)
            rev = row.get("calcRev")
            rev = rev if isinstance(rev, int) else 0
            cur = best.get(key)
            if cur is None or rev >= cur[0]:
                best[key] = (rev, row)     # rev 大者胜；同 rev 后写胜
    if bad:
        print("[store] 警告：%s 有 %d 行无法解析，已跳过" % (path, bad), file=sys.stderr)
    return [row for _, row in best.values()]


def archive_today(date=None):
    """跑一轮 build 并落盘。这个是 CLI，不是 GET —— 读接口绝不落盘。"""
    b = executor.build("daily", date)
    if not b["facts"]:
        print("没有可落盘的 Fact（缺口：%s）" % (b["gaps"] or "无"))
        return 1
    info = append_run(b, date)
    print("[落盘] %s · %s · Fact %d 行 · Signal %d 行"
          % (info["path"], info["runId"], info["facts"], info["signals"]))
    return 0


def main():
    import argparse
    ap = argparse.ArgumentParser(description="把一轮 Fact/Signal 落盘（只追加）")
    ap.add_argument("--date", default=None, help="跑数日期，默认今天（美东）")
    a = ap.parse_args()
    return archive_today(a.date)


if __name__ == "__main__":
    sys.exit(main())
