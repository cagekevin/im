"""L2 总输出口：**L2 产出的唯一出口，L3 的唯一入口。**

为什么要有它（2026-12-05）：
以前 L3 的 `store.py` 自己 `open(paths.l2_facts(date), "a")` 写 L2 的产物——
L3 在替 L2 决定"我产出放哪、长什么样"。方向反了：
L2 才知道自己算出什么，L3 只该问"给我某天某周期的 Fact"。

规矩：
- **只有本文件能拼 `l2-processing/output/` 下的路径。** 别处一律调这里。
- 本文件不 import 任何 L3 的东西。L2 不认识上层。
- 只追加，永不覆盖（和事件流同一套思路）。
- 写键和读键分开：写键带 calcRev（不同算法版本并存），读键取最大 rev。

产物布局：
    output/trading/YYYY-MM/facts-YYYY-MM-DD.jsonl    ← Fact（一根 Bar 一行）
    output/trading/YYYY-MM/signals-YYYY-MM-DD.jsonl  ← Signal
    output/review/YYYY-MM/<需求单号>.jsonl            ← 复盘线加工结果
    output/review/YYYY-MM/<需求单号>-结果.md          ← 复盘线结果单
"""
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)

import filelock

ROOT = os.path.abspath(os.path.join(_HERE, ".."))

L2_LINES = ("trading", "review")

WRITE_KEY = ("symbol", "level", "asOf", "calcRev")
READ_KEY = ("symbol", "level", "asOf")


def rel(path):
    """项目内相对路径，统一正斜杠；跨盘（隔离目录）时返回绝对路径。"""
    try:
        out = os.path.relpath(path, ROOT)
    except ValueError:
        out = os.path.abspath(path)
    return out.replace(os.sep, "/")


def month_of(date):
    """'2026-11-25' → '2026-11'。只接受 ISO 日期，不猜。"""
    if len(date) < 7 or date[4] != "-":
        raise ValueError("日期必须是 YYYY-MM-DD 格式，收到: %r" % date)
    return date[:7]


def output_dir(date, line):
    """某条线某月的产物目录。line 必须是 trading / review。"""
    if line not in L2_LINES:
        raise ValueError("L2 产物线只能是 %s，收到 %r" % ("/".join(L2_LINES), line))
    d = os.path.join(_HERE, "output", line, month_of(date))
    os.makedirs(d, exist_ok=True)
    return d


# ---------- 路径 ----------

def facts_path(date):
    return os.path.join(output_dir(date, "trading"), "facts-%s.jsonl" % date)


def signals_path(date):
    return os.path.join(output_dir(date, "trading"), "signals-%s.jsonl" % date)


def review_data_path(date, request_id):
    return os.path.join(output_dir(date, "review"), request_id + ".jsonl")


def review_result_path(date, request_id):
    return os.path.join(output_dir(date, "review"), request_id + "-结果.md")


# ---------- 写 ----------

def _append_lines(path, rows):
    """追加若干行并 fsync。并发写靠跨平台文件锁。"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with filelock.exclusive(path + ".lock"):
        with open(path, "a", encoding="utf-8", newline="") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())


def append_facts(date, facts, run_id=None, observed_at=None):
    """追加一批 Fact。返回写入行数。

    `calcRev` 从每条自己的 rev 取（改公式必须 +1），不是调用方传一个全局值——
    同一批里不同指标的版本可能不同。
    """
    rows = []
    for f in facts:
        d = dict(f)
        if run_id is not None:
            d["runId"] = run_id
        if observed_at is not None:
            d["observedAt"] = observed_at
        d["calcRev"] = d.get("rev", 1)
        rows.append(d)
    _append_lines(facts_path(date), rows)
    return len(rows)


def append_signals(date, signals, run_id=None, observed_at=None):
    """追加一批 Signal。"""
    rows = []
    for s in signals:
        d = dict(s)
        if run_id is not None:
            d["runId"] = run_id
        if observed_at is not None:
            d["observedAt"] = observed_at
        d["calcRev"] = d.get("rev", 1)
        rows.append(d)
    _append_lines(signals_path(date), rows)
    return len(rows)


# ---------- 读 ----------

def load_facts(date):
    """读某天的 Fact：同一根 Bar 只留 calcRev 最大的一份。

    没有落盘返回 None —— 调用方必须报 `not_archived`，
    **不许**临时重算一份冒充历史（那是用后见之明伪造当时）。
    """
    path = facts_path(date)
    if not os.path.exists(path):
        return None
    return _load_latest(path, READ_KEY)


def load_signals(date):
    """读某天的 Signal，规则同 `load_facts`。"""
    path = signals_path(date)
    if not os.path.exists(path):
        return None
    return _load_latest(path, READ_KEY)


def _load_latest(path, key_fields):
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
            key = tuple(row.get(k) for k in key_fields)
            rev = row.get("calcRev")
            rev = rev if isinstance(rev, int) else 0
            cur = best.get(key)
            if cur is None or rev >= cur[0]:
                best[key] = (rev, row)     # rev 大者胜；同 rev 后写胜
    if bad:
        print("[l2_out] 警告：%s 有 %d 行无法解析，已跳过" % (path, bad),
              file=sys.stderr)
    return [row for _, row in best.values()]


def archived_dates():
    """落过 Fact 的日期列表（升序）。页面历史导航用。"""
    base = os.path.join(_HERE, "output", "trading")
    out = []
    if not os.path.isdir(base):
        return out
    for month in sorted(os.listdir(base)):
        d = os.path.join(base, month)
        if not os.path.isdir(d):
            continue
        for f in sorted(os.listdir(d)):
            if f.startswith("facts-") and f.endswith(".jsonl"):
                out.append(f[len("facts-"):-len(".jsonl")])
    return out
