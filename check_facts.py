"""事实表完整性检查。

查的是"数据在不在、全不全、对不对"，不查业务判断：

  1. 周期覆盖   L1 有 K 线的周期 vs facts 有事实表的周期
  2. 标的覆盖   每个周期里 L1 有 K 线但 facts 缺表的标的
  3. 行数对齐   facts 行数 vs L1 bars 数（MIN_BARS 预热期扣除后应相等）
  4. schema     每行是否含 CORE_FIELDS 全部字段、可选指标字段是否在
  5. 坏行       非 JSON、缺 asOf、asOf 重复、asOf 乱序
  6. 时间新鲜度 每只票最新 asOf vs 该周期全市场最新 asOf
  7. 数值健康   close 为正、OHLC 关系、position 取值、null 比例

用法：
    python check_facts.py                  # 全量检查，打印摘要
    python check_facts.py -v               # 附每只票明细
    python check_facts.py --level daily    # 只查一个周期
    python check_facts.py --json           # 机器可读
"""
import argparse
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
L2 = os.path.join(_HERE, "l2-compute")
L1 = os.path.join(_HERE, "l1-base")
FACTS = os.path.join(L2, "output", "facts")
KLINE = os.path.join(L1, "data", "kline")

MIN_BARS = 90

# 系统认定的周期全集（l2-compute/periods.py 的 KNOWN）。
# L1 和 facts 两边都没有的周期，只对比"磁盘上有什么"是查不出来的——
# 那正是 weekly 消失后脚本仍然报"未发现问题"的原因。
ALL_PERIODS = ("weekly", "daily", "4h", "2h", "60m", "30m")

# 与 l2_out.CORE_FIELDS 一致。不 import 它，是为了让脚本能在 L2 环境坏掉时照样跑。
CORE_FIELDS = ("asOf", "close", "open", "high", "low", "blueUpper", "blueLower",
               "blueMid", "yellowUpper", "yellowLower", "yellowMid", "position",
               "blueOverYellow", "bars", "cdBuy", "cdSell", "chg")
OPTIONAL = ("chg20", "chg60", "distHigh", "pct250", "distBlueUpper")

WATCHLIST = os.path.join(_HERE, "l3-analysis", "trading_system",
                         "config", "watchlist.json")


def watchlist_members():
    """交易清单成员。清单是"我要什么"，事实表是"我有什么"——
    两者对照才知道该有的数据有没有。读不到返回空集（不阻断其它检查）。"""
    if not os.path.exists(WATCHLIST):
        return set()
    try:
        with open(WATCHLIST, encoding="utf-8") as f:
            wl = json.load(f)
    except (OSError, json.JSONDecodeError):
        return set()
    out = set()
    for concept, body in wl.items():
        if concept.startswith("_") or not isinstance(body, dict):
            continue
        for syms in (body.get("subs") or {}).values():
            if isinstance(syms, list):
                out.update(syms)
    return out


def periods_on_disk():
    """L1 实际抓到 K 线的周期（目录非空才算）。"""
    if not os.path.isdir(KLINE):
        return {}
    out = {}
    for name in sorted(os.listdir(KLINE)):
        d = os.path.join(KLINE, name)
        if not os.path.isdir(d):
            continue
        n = sum(1 for f in os.listdir(d)
                if f.endswith(".json") and not f.startswith("_"))
        if n:
            out[name] = n
    return out


def symbols_in(path, ext):
    if not os.path.isdir(path):
        return set()
    return {f[:-len(ext)] for f in os.listdir(path)
            if f.endswith(ext) and not f.startswith("_")}


def load_bars_count(symbol, level):
    """L1 原始文档里的 bars 根数。读不到返回 None。"""
    p = os.path.join(KLINE, level, symbol + ".json")
    if not os.path.exists(p):
        return None
    try:
        with open(p, encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, json.JSONDecodeError):
        return None
    bars = doc.get("bars") or []
    return len(bars)


def check_file(path):
    """逐行检查一个事实表文件。返回统计字典。"""
    r = {
        "rows": 0, "bad_json": 0, "missing_asof": 0, "dup_asof": 0,
        "out_of_order": 0, "missing_core": {}, "null_optional": {},
        "bad_ohlc": 0, "bad_position": 0, "bad_close": 0,
        "first": None, "last": None, "max_asof": None,
    }
    seen = set()
    prev = None
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r["rows"] += 1
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                r["bad_json"] += 1
                continue

            ts = d.get("asOf")
            if not ts:
                r["missing_asof"] += 1
            else:
                if r["first"] is None:
                    r["first"] = ts
                r["last"] = ts
                if ts in seen:
                    r["dup_asof"] += 1
                seen.add(ts)
                if prev is not None and ts < prev:
                    r["out_of_order"] += 1
                prev = ts
                if r["max_asof"] is None or ts > r["max_asof"]:
                    r["max_asof"] = ts

            for k in CORE_FIELDS:
                if k not in d:
                    r["missing_core"][k] = r["missing_core"].get(k, 0) + 1
            for k in OPTIONAL:
                if k in d and d[k] is None:
                    r["null_optional"][k] = r["null_optional"].get(k, 0) + 1

            o, h, l, c = d.get("open"), d.get("high"), d.get("low"), d.get("close")
            if all(isinstance(x, (int, float)) for x in (o, h, l, c)):
                if not (h >= l and h >= o and h >= c and l <= o and l <= c):
                    r["bad_ohlc"] += 1
            else:
                r["bad_ohlc"] += 1
            if isinstance(c, (int, float)):
                if c <= 0:
                    r["bad_close"] += 1
            else:
                r["bad_close"] += 1
            if d.get("position") not in (0, 1, 2):
                r["bad_position"] += 1
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--level", default=None)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()

    l1_periods = periods_on_disk()
    members = watchlist_members()
    if not os.path.isdir(FACTS):
        print("事实表目录不存在：%s" % FACTS)
        return 2
    fact_periods = {n for n in os.listdir(FACTS)
                    if os.path.isdir(os.path.join(FACTS, n))}

    levels = sorted(set(l1_periods) | fact_periods | set(ALL_PERIODS))
    if args.level:
        levels = [lv for lv in levels if lv == args.level]

    report = {"periods": {}, "problems": []}

    # 0. 周期全集覆盖：两边都没有的周期，只比磁盘差集发现不了
    absent = [lv for lv in ALL_PERIODS if lv not in l1_periods and lv not in fact_periods]
    if absent:
        report["problems"].append(
            "周期完全缺失（L1 无 K 线、facts 无事实表）：%s —— 需先抓数再补表"
            % ", ".join(absent))

    # 1. 周期覆盖
    only_l1 = sorted(set(l1_periods) - fact_periods)
    only_facts = sorted(fact_periods - set(l1_periods))
    if only_l1:
        report["problems"].append(
            "L1 有 K 线但 facts 无事实表的周期：%s" % ", ".join(only_l1))
    if only_facts:
        report["problems"].append(
            "facts 有事实表但 L1 无 K 线的周期：%s" % ", ".join(only_facts))

    for lv in levels:
        l1_syms = symbols_in(os.path.join(KLINE, lv), ".json")
        fact_syms = symbols_in(os.path.join(FACTS, lv), ".jsonl")
        missing = sorted(l1_syms - fact_syms)
        orphan = sorted(fact_syms - l1_syms)
        wl_missing = sorted(members - fact_syms) if members else []

        p = {
            "l1_symbols": len(l1_syms), "fact_symbols": len(fact_syms),
            "missing_facts": missing, "orphan_facts": orphan,
            "watchlist_missing": wl_missing,
            "files": {}, "max_asof": None, "stale": [],
            "row_mismatch": [],
        }

        if wl_missing:
            report["problems"].append(
                "%s：%d 只清单成员无事实表（%s）"
                % (lv, len(wl_missing),
                   ", ".join(wl_missing[:8]) + ("..." if len(wl_missing) > 8 else "")))

        if missing:
            report["problems"].append(
                "%s：%d 只 L1 有 K 线但无事实表（%s）"
                % (lv, len(missing), ", ".join(missing[:8]) + ("..." if len(missing) > 8 else "")))
        if orphan:
            report["problems"].append(
                "%s：%d 只事实表存在但 L1 无 K 线（%s）"
                % (lv, len(orphan), ", ".join(orphan[:8]) + ("..." if len(orphan) > 8 else "")))

        for sym in sorted(fact_syms):
            path = os.path.join(FACTS, lv, sym + ".jsonl")
            try:
                st = check_file(path)
            except OSError as e:
                report["problems"].append("%s/%s：读不了（%s）" % (lv, sym, e))
                continue
            p["files"][sym] = st
            if st["max_asof"] and (p["max_asof"] is None or st["max_asof"] > p["max_asof"]):
                p["max_asof"] = st["max_asof"]

            if st["rows"] == 0:
                report["problems"].append("%s/%s：空文件" % (lv, sym))
            if st["bad_json"]:
                report["problems"].append("%s/%s：%d 行不是合法 JSON" % (lv, sym, st["bad_json"]))
            if st["missing_asof"]:
                report["problems"].append("%s/%s：%d 行缺 asOf" % (lv, sym, st["missing_asof"]))
            if st["dup_asof"]:
                report["problems"].append("%s/%s：%d 行 asOf 重复" % (lv, sym, st["dup_asof"]))
            if st["missing_core"]:
                ks = ", ".join("%s(%d行)" % (k, v) for k, v in sorted(st["missing_core"].items()))
                report["problems"].append("%s/%s：缺核心字段 %s" % (lv, sym, ks))
            if st["bad_ohlc"]:
                report["problems"].append("%s/%s：%d 行 OHLC 关系不成立" % (lv, sym, st["bad_ohlc"]))
            if st["bad_close"]:
                report["problems"].append("%s/%s：%d 行 close 非正数" % (lv, sym, st["bad_close"]))
            if st["bad_position"]:
                report["problems"].append("%s/%s：%d 行 position 不是 0/1/2" % (lv, sym, st["bad_position"]))

            # 3. 行数对齐
            nbars = load_bars_count(sym, lv)
            if nbars is not None:
                expect = nbars - (MIN_BARS - 1) if nbars >= MIN_BARS else nbars
                if st["rows"] != expect:
                    p["row_mismatch"].append((sym, st["rows"], expect, nbars))

        # 6. 新鲜度
        if p["max_asof"]:
            for sym, st in p["files"].items():
                if st["max_asof"] and st["max_asof"] < p["max_asof"]:
                    p["stale"].append((sym, st["max_asof"]))
            p["stale"].sort(key=lambda x: x[1])
            if p["stale"]:
                worst = p["stale"][:5]
                report["problems"].append(
                    "%s：%d 只最新 asOf 落后全市场最新（%s）；最落后 %s"
                    % (lv, len(p["stale"]), p["max_asof"],
                       ", ".join("%s@%s" % (s, t) for s, t in worst)))

        if p["row_mismatch"]:
            report["problems"].append(
                "%s：%d 只行数与 L1 bars 不对齐（%s）"
                % (lv, len(p["row_mismatch"]),
                   ", ".join("%s 有%d期望%d(bars %d)" % (s, a, b, c)
                             for s, a, b, c in p["row_mismatch"][:5])))

        report["periods"][lv] = p

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
        return 0

    # 摘要
    print("=" * 68)
    print("事实表完整性检查")
    print("=" * 68)
    print("L1 K 线周期：%s" % (", ".join("%s(%d)" % (k, v) for k, v in l1_periods.items()) or "无"))
    print("facts 周期：%s" % (", ".join("%s(%d)" % (k, len(symbols_in(os.path.join(FACTS, k), '.jsonl')))
                                     for k in sorted(fact_periods)) or "无"))
    print()
    print("%-8s %6s %6s %8s %8s %6s %6s %8s" % ("周期", "L1", "facts", "缺表", "孤儿", "落后", "行数不符", "清单缺"))
    print("-" * 76)
    for lv in levels:
        p = report["periods"][lv]
        print("%-8s %6d %6d %8d %8d %6d %8d %8d" % (
            lv, p["l1_symbols"], p["fact_symbols"], len(p["missing_facts"]),
            len(p["orphan_facts"]), len(p["stale"]), len(p["row_mismatch"]),
            len(p["watchlist_missing"])))
    print()
    if members:
        print("清单成员：%d 只" % len(members))

    total_rows = sum(st["rows"] for p in report["periods"].values() for st in p["files"].values())
    print("事实表总行数：%d" % total_rows)

    if report["problems"]:
        print("\n发现 %d 类问题：" % len(report["problems"]))
        for i, msg in enumerate(report["problems"], 1):
            print("  %2d. %s" % (i, msg))
    else:
        print("\n未发现问题。")

    if args.verbose:
        print("\n" + "=" * 68)
        print("明细")
        for lv in levels:
            p = report["periods"][lv]
            print("\n-- %s --" % lv)
            for sym in sorted(p["files"]):
                st = p["files"][sym]
                nulls = ", ".join("%s:%d" % (k, v) for k, v in sorted(st["null_optional"].items()))
                print("  %-10s %5d 行  %s ~ %s%s" % (
                    sym, st["rows"], (st["first"] or "?")[:10], (st["last"] or "?")[:10],
                    ("  null[%s]" % nulls) if nulls else ""))

    return 0 if not report["problems"] else 1


if __name__ == "__main__":
    sys.exit(main())
