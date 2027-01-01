#!/usr/bin/env python3
"""大盘宽度事实表：读 stock-screener breadth 快照，输出可判读的事实，不下结论。

只搬运算好并落盘的事实 + 极少量统计（峰值/谷值），不写"好/坏""顺风/逆风"——
判读归 `agents/技术分析师.md`，与 `sector_action.py` 同构。

数据源：l1-base/data/market-breadth/{date}.json（adapter.py 同步外部数据落盘），
payload 含 current（当天全部宽度列）+ history_90d（64天，倒序）+ chart_data/spy_overlay（21天）。

五节输出（--out 落盘）：
  0 覆盖自检   快照日期/历史天数/字段缺口（缺就报缺，不填0）
  1 近期会话表 最近 N 天逐日：4%涨跌、5/10日比率、25%/50%月/季、13%34天、
              10X ATR、T2108、站上20/50/200日线%、20%+off high、broad universe
              另附 3 列机器算的派生事实：净4%、比率连日、均线Δ5（都不解释含义）
  2 1M 曲线   21天逐日 up4/down4/SPY收盘 + up4/down4 区间峰值谷值（事实统计）
  3 口径红线  数据源/日期/eligible 口径/倒序转正序/非连续日历日
  4 判读提示  一句启发，判读交给读表的模型

用法：
  python3 agents/scripts/breadth_action.py
  python3 agents/scripts/breadth_action.py --days 20 --out agents/output/breadth/analysis.txt
"""
import argparse
import contextlib
import io
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, "..", ".."))
_L1 = os.path.join(_ROOT, "l1-base")
if _L1 not in sys.path:
    sys.path.insert(0, _L1)
import l1_out  # noqa: E402  L1 总输出口（路径）

DEFAULT_DAYS = 20

# 近期会话表的列：(中文表头, payload key)。一处定义，输出与缺字段自检共用。
SESSION_COLS = [
    ("涨4%+", "stocks_up_4pct"),
    ("跌4%+", "stocks_down_4pct"),
    ("5日比率", "ratio_5day"),
    ("10日比率", "ratio_10day"),
    ("季涨25%+", "stocks_up_25pct_quarter"),
    ("季跌25%+", "stocks_down_25pct_quarter"),
    ("月涨25%+", "stocks_up_25pct_month"),
    ("月跌25%+", "stocks_down_25pct_month"),
    ("月涨50%+", "stocks_up_50pct_month"),
    ("月跌50%+", "stocks_down_50pct_month"),
    ("34日涨13%+", "stocks_up_13pct_34days"),
    ("34日跌13%+", "stocks_down_13pct_34days"),
    ("10X ATR", "atr_10x_extension_count"),
    ("T2108%", "t2108_pct"),
    ("站上20日%", "above_sma20_pct"),
    ("站上50日%", "above_sma50_pct"),
    ("站上200日%", "above_sma200_pct"),
    ("离高20%+%", "down_20pct_from_high_pct"),
    ("52周新高", "new_high_52week_count"),
    ("52周新低", "new_low_52week_count"),
    ("全池", "broad_universe_count"),
]

# 派生列（机器算的事实，不是判断）。口径写死在这里，输出不解释含义。
DERIVED_HEADERS = ["净4%", "比率连日", "均线5日Δ(20/50/200)"]


def _isnum(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def derive_rows(hist):
    """按完整 history（已按日期升序）算每天的派生事实，返回 {date: tuple}。

    基于完整历史计算连续性/变化，再按显示窗口截取——不能因只显示 N 天就把
    连日在窗口第一天重新从 1 算起。算不出写"缺"，不填 0。
    - 净4%    = 涨4%+ − 跌4%+（家数差）
    - 比率连日 = 5日比率连续同侧的天数，正=连续>1、负=连续<1、0=正好=1或缺
    - 均线Δ5  = 20/50/200 日线占比相对 5 个交易日前的变化（百分点）
    """
    out = {}
    sign = 0
    streak = 0
    for i, r in enumerate(hist):
        u, d = r.get("stocks_up_4pct"), r.get("stocks_down_4pct")
        net = (u - d) if (_isnum(u) and _isnum(d)) else None

        ratio = r.get("ratio_5day")
        if not _isnum(ratio) or ratio == 1:
            cur_sign = 0
        else:
            cur_sign = 1 if ratio > 1 else -1
        if cur_sign == 0 or cur_sign != sign:
            streak = cur_sign          # 换侧或归零，从 ±1 起
        else:
            streak += cur_sign          # 同侧累加
        sign = cur_sign

        deltas = []
        for key in ("above_sma20_pct", "above_sma50_pct", "above_sma200_pct"):
            cur, prev = r.get(key), (hist[i - 5].get(key) if i >= 5 else None)
            deltas.append("%+.1f" % (cur - prev) if (_isnum(cur) and _isnum(prev)) else "缺")

        out[r.get("date")] = (
            fmt(net) if net is not None else "缺",
            str(streak) if streak else "0",
            "/".join(deltas),
        )
    return out


def load():
    """最新一期快照 + 数据源路径。没有返回 (None, None)。"""
    path = l1_out.latest_breadth_path()
    if not path:
        return None, None
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f), path
    except (OSError, json.JSONDecodeError):
        return None, path


def fmt(v):
    if v is None:
        return "缺"
    if isinstance(v, float):
        return "%g" % v
    return str(v)


def section0(doc, path):
    print("=== 0 覆盖自检 ===")
    if not doc:
        print("  无快照：%s。先点「同步外部数据」。" % (path or l1_out.breadth_dir()))
        return
    cur = doc.get("current") or {}
    hist = doc.get("history_90d") or []
    chart = doc.get("chart_data") or []
    spy = doc.get("spy_overlay") or []
    print("  数据源: %s" % path)
    print("  快照日期: %s  market: %s" % (
        cur.get("date"), doc.get("market") or cur.get("market")))
    print("  history_90d: %d 天  chart_data: %d 天  spy_overlay: %d 天" % (
        len(hist), len(chart), len(spy)))
    all_keys = set(cur)
    for r in hist:
        all_keys |= set(r)
    missing = [k for _, k in SESSION_COLS if k not in all_keys]
    print("  会话表字段缺口: %s" % (", ".join(missing) if missing else "无"))


def section1(doc, days):
    print("\n=== 1 近期会话表（最近 %d 天，逐日） ===" % days)
    hist = sorted(doc.get("history_90d") or [], key=lambda r: r.get("date") or "")
    rows = hist[-days:] if days else hist
    if not rows:
        print("  无 history_90d 数据")
        return
    derived = derive_rows(hist)   # 用完整历史算，再按窗口截取
    print("  " + "日期".ljust(12)
          + "".join(h.ljust(11) for h, _ in SESSION_COLS)
          + "".join(h.ljust(24) for h in DERIVED_HEADERS))
    for r in rows:
        print("  " + str(r.get("date")).ljust(12)
              + "".join(fmt(r.get(k)).ljust(11) for _, k in SESSION_COLS)
              + "".join(v.ljust(24) for v in derived.get(r.get("date"), ("缺",) * 3)))


def section2(doc):
    print("\n=== 2 1M 曲线事实（21天，chart_data + SPY overlay） ===")
    chart = sorted(doc.get("chart_data") or [], key=lambda r: r.get("date") or "")
    spy = {r.get("date"): r.get("close") for r in (doc.get("spy_overlay") or [])}
    if not chart:
        print("  无 chart_data 数据")
        return
    print("  " + "日期".ljust(12) + "涨4%+".ljust(10) + "跌4%+".ljust(10) + "SPY收盘".ljust(10))
    for r in chart:
        d = r.get("date")
        print("  " + str(d).ljust(12)
              + fmt(r.get("stocks_up_4pct")).ljust(10)
              + fmt(r.get("stocks_down_4pct")).ljust(10)
              + fmt(spy.get(d)).ljust(10))
    for label, key in (("涨4%+", "stocks_up_4pct"), ("跌4%+", "stocks_down_4pct")):
        pts = [(r.get("date"), r.get(key)) for r in chart if r.get(key) is not None]
        if not pts:
            continue
        hi = max(pts, key=lambda x: x[1])
        lo = min(pts, key=lambda x: x[1])
        print("  %s 区间峰值: %s @ %s；谷值: %s @ %s" % (
            label, hi[1], hi[0], lo[1], lo[0]))


def section3(doc, path):
    print("\n=== 3 口径红线 ===")
    summ = doc.get("summary") or {}
    print("  数据源: stock-screener markets/us/breadth.json（盘后静态快照，非实时）")
    print("  快照日期: %s；对方数据区间: %s ~ %s（%s 条）" % (
        (doc.get("current") or {}).get("date"),
        summ.get("date_range_start"), summ.get("date_range_end"),
        summ.get("total_records")))
    print("  快照日期 vs 本地最新 bar 可能差一天，两处日期分开看，不冒充同一天。")
    print("  history_90d 原始倒序，本表已转正序；64天是稀疏交易日，非连续日历日。")
    print("  eligible 口径（各 *_eligible_count / eligibility_signature）跨日可能变，")
    print("  跨日比较家数/比例前先看 eligible 是否同口径。")
    print("  本表只有事实与事实统计，不含任何好/坏、顺风/逆风判断。")


def section4():
    print("\n=== 4 判读提示 ===")
    print("  上面是宽度的逐日事实与区间统计——它们彼此是否印证、市场处在什么状态、")
    print("  这种状态下风险是否可控，留给你读表自行判断。")
    print("  判断时可参照 agents/技术分析师.md 与 advice.txt 的原则。")


def main(argv=None):
    ap = argparse.ArgumentParser(description="大盘宽度事实表（只给事实，不判断）")
    ap.add_argument("--days", type=int, default=DEFAULT_DAYS,
                    help="近期会话表取最近 N 天，默认 %d" % DEFAULT_DAYS)
    ap.add_argument("--out", help="落盘路径（长输出建议落盘再读，不裸跑）")
    args = ap.parse_args(argv)

    doc, path = load()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        print("大盘宽度事实表（stock-screener 快照，事实非判断）")
        print("数据源: l1-base/data/market-breadth/{date}.json · 工具只出事实，判读见 agents/技术分析师.md")
        section0(doc, path)
        if doc:
            section1(doc, max(args.days, 0))
            section2(doc)
            section3(doc, path)
            section4()
    text = buf.getvalue()
    if args.out:
        os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text)
        print(args.out)
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
