"""Fact / Signal 的落盘调度。

为什么还要这一层（P4-a 的隐藏前置）：
`scan.py` 是纯函数、不写盘（这是对的）。但没有落盘，`/api/daily?date=2026-12-03`
就只能"用今天的代码重算昨天"——PRD 3.5.1 明令禁止。

**落盘这件事本身归 L2**（`l2_out.append_facts`）：写哪、怎么写、幂等键、rev 取舍，
都是 L2 产物的定义。本文件只负责"什么时候写"——那是编排，归 L3。

2026-12-05 改：
以前这里自己 `open(paths.l2_facts(date), "a")`，等于 L3 在决定 L2 的产物长什么样。
现在只调 `l2_out`，L3 不再碰 L2 的目录结构和文件格式。
"""
import sys
import os
import json

# 直接运行本文件时 sys.path[0] 是 server/，找不到上一级的 _boot_trading。
# 只加这一行（父目录），加完立刻交给 _boot_trading——路径规则仍只有一处。
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _boot_trading  # noqa: E402,F401  sys.path 只在这里设一次

import executor
import l2_out
import paths


def append_run(b, date=None):
    """把一轮 build 的 Fact 落盘。

    写盘细节（锁、fsync、按 symbol 累积、asOf 幂等）全在 `l2_out`，
    这里只管传数据。
    """
    date = date or b["today"]
    n = l2_out.append_facts(b["facts"])
    return {"date": date, "runId": b["runId"], "facts": n}


def archive_today(date=None):
    """跑一轮 build 并落盘。这个是 CLI，不是 GET —— 读接口绝不落盘。"""
    b = executor.build("daily", date)
    if not b["facts"]:
        print("没有可落盘的 Fact（缺口：%s）" % (b["gaps"] or "无"))
        return 1
    info = append_run(b, date)
    print("[落盘] %s · %s · 新增 %d 行"
          % (info["date"], info["runId"], info["facts"]))
    return 0


def main():
    import argparse
    ap = argparse.ArgumentParser(description="把一轮 Fact/Signal 落盘（只追加）")
    ap.add_argument("--date", default=None, help="跑数日期，默认今天（美东）")
    a = ap.parse_args()
    return archive_today(a.date)


if __name__ == "__main__":
    sys.exit(main())


# ---------------------------------------------------------------------------
# 读事实表（L3 的读取层）
#
# L2 只写不读（l2_out 只提供 append_facts + facts_path）。
# 读是读者的事——L3 需要什么形状，就在这里组装。
#
# 事实表是"一根 Bar 一行"的 jsonl，按 asOf 升序。
# 这里不重算任何东西，只读文件、排序、切片。
# ---------------------------------------------------------------------------

def read_facts(level, symbol):
    """读某只票某个周期的全部事实，按 asOf 升序。

    文件不存在返回 []（"还没算"由调用方判断，不是这里编一个空）。
    """
    path = l2_out.facts_path(level, symbol)
    if not os.path.exists(path):
        return []
    rows, bad = [], 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                bad += 1
    if bad:
        print("[store] 警告：%s 有 %d 行无法解析，已跳过" % (path, bad),
              file=sys.stderr)
    rows.sort(key=lambda r: r.get("asOf") or "")
    return rows


def facts_in_window(level, symbol, n):
    """最近 n 根事实。窗口 = 5 个交易日，n 由 periods.bars_per_5_days 换算。"""
    rows = read_facts(level, symbol)
    return rows[-n:] if n > 0 else rows


def has_facts(level, symbol):
    """这只票这个周期算过没有。"""
    return bool(read_facts(level, symbol))
