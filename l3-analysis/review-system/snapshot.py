"""L3 快照 + diff：落六区快照，并和上次比出"动静"。只记录事实与判断，不自行判断。

用法：
  python snapshot.py --save --request R-xxx --light 黄 --act 第2幕 ...
  python snapshot.py --diff          # 和上一次快照比

六区（数据规范第七节）：数据/缺口/信号/噪音/剧本/结论。
"动静"定义：与上次快照的 delta（坡度从正转负、RS 从-18%收窄到-5% 等），不是绝对值。
"""
import sys
import os
import json
import argparse
import datetime

_HERE = os.path.dirname(os.path.abspath(__file__))
# review-system 是复盘线 L3：六区快照（判断留痕）。L2 在 l2-processing/。
_TL3 = os.path.abspath(os.path.join(_HERE, "..", "trading-system"))
sys.path.insert(0, _TL3)   # 交易线 L3：paths_l3（L3 的路径都在这）
sys.path.insert(0, os.path.abspath(os.path.join(_HERE, "..", "..", "l2-processing")))

import paths
import paths_review


def all_snapshot_paths():
    """快照按天存在各自的日期目录里，遍历所有日期目录。按路径排序（= 按日期排序）。"""
    return paths_review.all_snapshots()


def latest_snapshots(n=2):
    return all_snapshot_paths()[-n:]


def load_snapshot(path):
    return json.load(open(path, encoding="utf-8"))


def save_snapshot(data):
    """按天存：快照_YYYY-MM-DD.json。同一天重跑覆盖（当日以最后一次为准）。
    历史日期不覆盖——那会改历史（ADR-0000 诚实）。"""
    date = data.get("日期") or datetime.date.today().isoformat()
    path = paths_review.snapshot_path(date)
    json.dump(data, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return path


def diff():
    """比"最新一份"和"它之前的一份"——即今天 vs 昨天。"""
    snaps = latest_snapshots(2)
    if len(snaps) < 2:
        print("[diff] 只有 %d 份快照，无昨日基准（这是第一次）" % len(snaps))
        return
    old, new = load_snapshot(snaps[0]), load_snapshot(snaps[1])
    print("[diff] %s → %s" % (snaps[0], snaps[1]))
    # 观察集不同 → 数量不可比，必须先声明（ADR-0000 诚实）
    os_, ns_ = old.get("观察集"), new.get("观察集")
    if os_ != ns_:
        print("  ⚠️ 观察集不同（%s → %s），只比路况灯/幕次（池内百分位不可跨池比）" % (os_ or "未记录", ns_ or "未记录"))
        incomparable = True
    else:
        incomparable = False
    # 比关键字段（注意嵌套路径：结论区.路况灯 / 剧本区.幕次）
    pairs = [("路况灯", ("结论区", "路况灯")), ("剧本幕次", ("剧本区", "幕次"))]
    for label, path in pairs:
        o = old.get(path[0], {}).get(path[1])
        n = new.get(path[0], {}).get(path[1])
        if o != n:
            print("  ★ %s: %s → %s" % (label, o, n))
        else:
            print("  = %s: %s（未变）" % (label, n))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--save", action="store_true")
    ap.add_argument("--diff", action="store_true")
    ap.add_argument("--evidence", default="",
                    help="证据区：本报告结论引用的数字，格式 '标的|字段|值|来源文件;...'")
    ap.add_argument("--scope", default="", help="观察集标识,如 futu:ETF组 / shepherd:核心")
    ap.add_argument("--light", default="")
    ap.add_argument("--act", default="")

    ap.add_argument("--bignews", default="无")
    ap.add_argument("--noise", default="")
    ap.add_argument("--conclusion", default="")
    ap.add_argument("--gaps", default="")
    ap.add_argument("--data-date", default="",
                    help="数据截止日（K线最后一个交易日）。不填则等于日期——但复盘常在次日早上做，"
                         "那时两者不同，必须分开记，否则以后会把'11-26 的快照'读成'11-26 的数据'")
    args = ap.parse_args()

    if args.diff:
        diff()
        return

    if args.save:
        # 证据区：只记结论真正引用的那几个数字，不是全量 dump。
        # 全量 dump 会和 L2 输出重复成两份真相，必然漂移（ADR-0004 一个东西只有一份）。
        # 每条格式 '标的|字段|值|来源文件'，来源文件是相对路径，指向真实存在的 L2 输出。
        evidence = []
        for chunk in args.evidence.split(";"):
            chunk = chunk.strip()
            if not chunk:
                continue
            cells = [c.strip() for c in chunk.split("|")]
            if len(cells) != 4:
                print("[snapshot] ⛔ 证据格式错（要 标的|字段|值|来源文件）: %r" % chunk, file=sys.stderr)
                sys.exit(1)
            evidence.append({"标的": cells[0], "字段": cells[1], "值": cells[2], "来源文件": cells[3]})

        data = {
            "日期": datetime.date.today().isoformat(),
            "数据截止": args.data_date or datetime.date.today().isoformat(),
            "观察集": args.scope,
            "证据区": evidence,
            "缺口区": args.gaps.split(";") if args.gaps else [],
            "信号区": {"BigNews": args.bignews, "理由": args.conclusion},
            "噪音区": args.noise,
            "剧本区": {"幕次": args.act},
            "结论区": {"路况灯": args.light, "结论": args.conclusion},
        }
        path = save_snapshot(data)
        print("[snapshot] 已保存:", path)


if __name__ == "__main__":
    main()
