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

_HERE = os.path.dirname(os.path.abspath(__file__))
_L2 = os.path.abspath(os.path.join(_HERE, "..", "..", "..", "l2-processing"))
sys.path.insert(0, _HERE)                     # server
sys.path.insert(0, os.path.dirname(_HERE))    # trading-system（L3）
sys.path.insert(0, _L2)                       # L2 根（l2_out / scan / paths）

import executor
import l2_out
import paths


def append_run(b, date=None):
    """把一轮 build 的 Fact/Signal 落盘。返回写了多少行。

    写盘细节（锁、fsync、rev、追加）全在 `l2_out`，这里只管传数据。
    """
    date = date or b["today"]
    run_id, observed = b["runId"], b["observed_at"]

    n_facts = l2_out.append_facts(date, b["facts"], run_id, observed)
    n_signals = l2_out.append_signals(date, b["signals"], run_id, observed)
    return {"date": date, "runId": run_id,
            "facts": n_facts, "signals": n_signals,
            "path": l2_out.rel(l2_out.facts_path(date))}


def load_facts(date):
    """读某天的 Fact（rev 最大者胜）。没落盘返回 None。

    调用方必须返回 `not_archived`，**不许**临时重算一份冒充历史
    （那是用后见之明伪造当时）。
    """
    return l2_out.load_facts(date)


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
