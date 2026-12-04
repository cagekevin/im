"""按日期查看 L3：某一天 / 某一周，L3 都产出了什么。

为什么有这个：L1/L2 是机器读的，人不看；L3 是人看的，且意识是按天发生的。
所以 L3 按天建目录，看"上周"就是看几个文件夹。这个命令只是把它们列出来，
不复制、不移动、不产生第二份真相。

用法：
  python day.py 2026-11-25              # 这一天
  python day.py 2026-11-17 2026-11-21   # 这一周（含两端）
  python day.py --recent 7              # 最近 7 天有记录的
"""
import sys
import os
import json
import argparse
import datetime

_HERE = os.path.dirname(os.path.abspath(__file__))
# review-system 是复盘线 L3：按日期查看 L3 产出。L2 在 l2-processing/。
sys.path.insert(0, os.path.abspath(os.path.join(_HERE, "..", "..", "l2-processing")))

import paths

L3 = paths.L3_REVIEW_OUTPUT


def is_date(name):
    """'2026-11-25' → True。不用正则，逐位判断。"""
    if len(name) != 10:
        return False
    if name[4] != "-" or name[7] != "-":
        return False
    return name[:4].isdigit() and name[5:7].isdigit() and name[8:].isdigit()


def date_dirs():
    if not os.path.isdir(L3):
        return []
    return sorted(e for e in os.listdir(L3) if is_date(e) and os.path.isdir(os.path.join(L3, e)))


def describe(day):
    """列出某天目录里的东西。只读，不改。"""
    d = os.path.join(L3, day)
    if not os.path.isdir(d):
        return None
    items = {"需求单": [], "快照": None, "原始报告": [], "AI分析": [], "其他": []}
    for f in sorted(os.listdir(d)):
        p = os.path.join(d, f)
        if not os.path.isfile(p):
            continue
        if f.startswith("需求单_"):
            items["需求单"].append(f)
        elif f.startswith("快照_"):
            # 快照带证据条数，直接读出来，省得再开文件
            try:
                snap = json.load(open(p, encoding="utf-8"))
                ev = len(snap.get("证据区") or [])
                light = (snap.get("结论区") or {}).get("路况灯", "")
                items["快照"] = {"文件": f, "证据条数": ev, "路况灯": light,
                                "观察集": snap.get("观察集", "")}
            except Exception as e:
                items["快照"] = {"文件": f, "读取失败": str(e)}
        elif f.startswith("原始报告_") and not f.endswith(".trace.json"):
            # .trace.json 是原始报告的溯源附件（每个数字的来源），不是报告本身
            items["原始报告"].append(f)
        elif f.startswith("AI分析_"):
            items["AI分析"].append(f)
        else:
            items["其他"].append(f)
    return items


def show(day):
    items = describe(day)
    print(day)
    if items is None:
        print("  （无 L3 记录）")
        return
    if items["需求单"]:
        print("  需求单   %s" % ", ".join(items["需求单"]))
    if items["快照"]:
        s = items["快照"]
        if "读取失败" in s:
            print("  快照     %s ⛔ %s" % (s["文件"], s["读取失败"]))
        else:
            print("  快照     %s（观察集=%s，路况灯=%s，证据 %d 条）"
                  % (s["文件"], s["观察集"], s["路况灯"], s["证据条数"]))
    # 原始报告 和 AI分析 必须配对，缺一份就报出来
    def key_of(f):
        # 原始报告_2026-11-25_多周期强度.md -> 2026-11-25_多周期强度.md
        for pre in ("原始报告_", "AI分析_"):
            if f.startswith(pre):
                return f[len(pre):]
        return f

    raws = {key_of(f): f for f in items["原始报告"]}
    ais = {key_of(f): f for f in items["AI分析"]}
    for k in sorted(set(raws) | set(ais)):
        if k in raws and k in ais:
            print("  配对     ✅ %s ↔ %s" % (raws[k], ais[k]))
        elif k in ais:
            print("  配对     ❌ %s 缺原始报告（无法核对数字有没有编）" % ais[k])
        else:
            print("  配对     ⚠️  %s 无 AI 分析（只有数据，没结论）" % raws[k])

    if items["其他"]:
        print("  其他     %s" % ", ".join(items["其他"]))
    if not any([items["需求单"], items["快照"], items["原始报告"], items["AI分析"], items["其他"]]):
        print("  （空目录）")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("start", nargs="?", help="起始日期 YYYY-MM-DD")
    ap.add_argument("end", nargs="?", help="结束日期 YYYY-MM-DD（含）")
    ap.add_argument("--recent", type=int, default=0, help="最近 N 个有记录的日期")
    args = ap.parse_args()

    dirs = date_dirs()
    if not dirs:
        print("l3-analysis/review-system 下还没有任何日期目录。")
        return

    if args.recent:
        for d in dirs[-args.recent:]:
            show(d)
        return

    if not args.start:
        # 不给参数就列所有有记录的日期
        print("L3 有记录的日期（共 %d 天）:" % len(dirs))
        for d in dirs:
            print("  " + d)
        print()
        print("看某天: python day.py 2026-11-25")
        print("看一周: python day.py 2026-11-17 2026-11-21")
        return

    end = args.end or args.start
    if args.end and args.end < args.start:
        print("⛔ 结束日期早于起始日期: %s < %s" % (args.end, args.start), file=sys.stderr)
        sys.exit(1)

    hit = [d for d in dirs if args.start <= d <= end]
    if not hit:
        print("%s ~ %s 之间没有 L3 记录。" % (args.start, end))
        print("有记录的日期: %s" % ", ".join(dirs))
        return
    for d in hit:
        show(d)


if __name__ == "__main__":
    main()
