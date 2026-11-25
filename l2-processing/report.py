"""机器原始报告：把 L2 算出的指标原样排版成表格，不加任何判断。

这是"原始报告"，和"AI 分析报告"配对使用，两份缺一不可：
  - 原始报告（本脚本）：只排版有出处的数字，排序也只按字段排序。给人核对用。
  - AI 分析报告：L3 写的判断、理由、结论。给人决策用。
  只有 AI 报告，无法核对它有没有编数字；只有原始报告，看不出结论。

用法：
  python report.py --result ../l2-processing/output/2026-11/R-xxx.jsonl
  python report.py --result ... --sort "池内250日涨幅百分位" --limit 20
  python report.py --result ... --out 输出路径

列从结果单自动识别（不写死），所以任何需求单的结果都能渲染。
⚠️ 2026-11-25 移除四象限：它依赖的"相对强度"无权威出处，已按 ADR-0000 删除。
"""
import sys
import os
import json
import argparse
import subprocess

import paths

ROOT = paths.ROOT
PY = os.path.join(ROOT, ".venv", "Scripts", "python.exe")

MARKET = ["US.SPY", "US.QQQ", "US.DIA", "US.IWM"]
ASSETS = ["US.GLD", "US.TLT", "US.HYG", "US.VXX", "US.SLV", "US.USO"]


def classify(sym):
    if sym in MARKET:
        return "大盘"
    if sym in ASSETS:
        return "跨资产"
    return "行业"


def load_result(path):
    recs, names = {}, {}
    for line in open(path, encoding="utf-8"):
        r = json.loads(line)
        recs.setdefault(r["symbol"], {})[r["field"]] = r["value"]
        names[r["symbol"]] = r["name"]
    return recs, names


def load_realtime():
    r = subprocess.run([PY, os.path.join(ROOT, "l1-base", "datasources", "fetch.py"), "--mode", "quote"],
                       capture_output=True, text=True, timeout=60)
    day = {}
    for line in r.stdout.split("\n"):
        if not line.strip():
            continue
        try:
            x = json.loads(line)
        except Exception:
            continue
        if x["field"] in ("last_price", "prev_close"):
            day.setdefault(x["symbol"], {})[x["field"]] = x["value"]
    return day


def load_kline_change(symbols):
    out = {}
    kdir = os.path.join(ROOT, "data", "kline", "daily")
    for s in symbols:
        p = os.path.join(kdir, s + ".json")
        if not os.path.exists(p):
            continue
        try:
            d = json.load(open(p, encoding="utf-8"))
            bars = d.get("bars", [])
            if len(bars) < 2 or not bars[-2].get("close"):
                continue
            chg = (bars[-1]["close"] / bars[-2]["close"] - 1) * 100
            date = str(bars[-1].get("date", ""))
            ts = date[:4] + "-" + date[4:6] + "-" + date[6:8] if len(date) == 8 else date
            out[s] = (chg, ts)
        except Exception:
            continue
    return out


TRACE = []   # 全局溯源：每个打印的数字都记 (symbol, field, value)


def discover_fields(recs):
    """从结果单里自动识别有哪些字段。机器报告要能渲染任意需求单，不能写死列名。
    按首次出现顺序返回，保证同一份数据每次输出列序一致。"""
    seen = []
    for s in recs:
        for k in recs[s]:
            if k not in seen:
                seen.append(k)
    return seen


def fmt_value(field, v):
    """按源数据的真实精度输出，不自行降精度。

    L2 输出是 4 位小数，这里就写 4 位。曾经压到 2 位，导致 AI 分析引用源数据时
    "对不上"——源有 4 位、报告只显示 2 位，AI 写 4 位看起来像编的。
    压精度是信息损失，且违反《数据规范》第二条"源数据给了几位就用几位"。
    """
    if v is None:
        return "—"
    return "%.4f" % v


def print_table(rows, recs, names, day, title, limit=0, kchg=None, fields=None):
    if not rows:
        return
    fields = fields or discover_fields(recs)
    print("\n" + "-" * 66)
    print("%s（%d 个）" % (title, len(rows)))
    print("-" * 66)

    # 列宽：标的 14，当日涨跌 9，其余按字段名长度给足（不截断列名）
    widths = [14, 9] + [max(len(f), 8) + 2 for f in fields]
    labels = ["标的", "当日涨跌"] + fields

    def row_line(cells):
        return "".join(("%-*s" % (w, c)) for w, c in zip(widths, cells))

    print(row_line(labels))
    print("-" * sum(widths))
    shown = rows[:limit] if limit else rows
    for s in shown:
        d = recs.get(s, {})
        dd = day.get(s, {})
        if dd.get("last_price") and dd.get("prev_close"):
            chg = "%.1f%%" % ((dd["last_price"] / dd["prev_close"] - 1) * 100)
        elif kchg and s in kchg:
            chg = "%.1f%%*" % kchg[s][0]
        else:
            chg = "—"
        cells = [names.get(s, s)[:12], chg]
        for f in fields:
            v = d.get(f)
            if v is not None:
                TRACE.append({"symbol": s, "field": f, "value": v})
            cells.append(fmt_value(f, v))
        print(row_line(cells))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", required=True)
    ap.add_argument("--sort", default="",
                    help="排序依据：结果单里的完整字段名。不填则按标的代码顺序")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--no-layers", action="store_true")
    ap.add_argument("--out", default="", help="报告输出路径（同时写溯源 .trace.json）")
    args = ap.parse_args()

    if args.out:
        import io
        import contextlib
        _buf = io.StringIO()
        _ctx = contextlib.redirect_stdout(_buf)
        _ctx.__enter__()

    recs, names = load_result(args.result)
    day = load_realtime()
    kchg = load_kline_change(list(recs))

    fields = discover_fields(recs)
    if args.sort:
        if args.sort not in fields:
            print("⛔ 排序字段不存在: %r" % args.sort, file=sys.stderr)
            print("   本结果单可用字段: %s" % ", ".join(fields), file=sys.stderr)
            sys.exit(1)
        ordered = sorted(recs.keys(),
                         key=lambda x: (recs[x].get(args.sort) is None, -(recs[x].get(args.sort) or 0)))
    else:
        ordered = sorted(recs.keys())

    if kchg:
        dates = sorted(set(v[1] for v in kchg.values()))
        print("数据日期: %s（* = K线收盘价算）" % ",".join(dates[-2:]))

    if args.no_layers:
        print_table(ordered, recs, names, day, "全部", limit=args.limit, kchg=kchg, fields=fields)
    else:
        mk = [x for x in ordered if classify(x) == "大盘"]
        ast = [x for x in ordered if classify(x) == "跨资产"]
        ind = [x for x in ordered if classify(x) == "行业"]
        print("\n" + "=" * 66)
        print("【第一层·大盘】")
        print("=" * 66)
        print_table(mk, recs, names, day, "大盘指数", kchg=kchg, fields=fields)
        if ast:
            print_table(ast, recs, names, day, "跨资产", kchg=kchg, fields=fields)
        print("\n" + "=" * 66)
        print("【第二层·行业】")
        print("=" * 66)
        print_table(ind, recs, names, day, "行业与主题", limit=args.limit, kchg=kchg, fields=fields)

    if args.out:
        _ctx.__exit__(None, None, None)
        open(args.out, "w", encoding="utf-8").write(_buf.getvalue())
        print(_buf.getvalue())


def write_trace(path):
    """把溯源写成 sidecar JSON，供 verify_report.py 核对。"""
    side = os.path.splitext(path)[0] + ".trace.json"
    json.dump({"cells": TRACE}, open(side, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return side


if __name__ == "__main__":
    main()
    # 若指定 --out，则同时写报告和溯源
    import sys as _sys
    if "--out" in _sys.argv:
        out = _sys.argv[_sys.argv.index("--out") + 1]
        side = write_trace(out)
        print("\n[溯源] " + side, file=_sys.stderr)
