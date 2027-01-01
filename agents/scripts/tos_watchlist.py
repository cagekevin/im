#!/usr/bin/env python3
"""给 thinkorswim 生成"趋势在"的 watchlist——趋势判断的唯一入口在仓库。

背景：CD buy 严格状态机在 TOS 侧实现（见 agents/thinkScript/CD_Buy_Alert.ts），
但跨周期 5ATR pivot 状态机在 thinkScript 里无法编译验证。解法是把趋势判断
留在仓库（用已验证的 L2 indicators.swing_pivots），导出"当前趋势在"的票
成 watchlist，TOS 侧只对这批票挂 CD buy alert。

用法（仓库任意目录）：
    python3 agents/scripts/tos_watchlist.py
    python3 agents/scripts/tos_watchlist.py --out-dir agents/thinkScript

输出：
    <out-dir>/watchlist_daily_trend.txt   日线趋势在（高点抬高 且 低点抬高）——给 30m/1h/2h 用
    <out-dir>/watchlist_weekly_trend.txt  周线趋势在——给 4h/日线用

口径（定稿，与回测 agents/回测分析师.md --trend-pullback 一致）：
    - 趋势在 = 最近两个已确认 5ATR 摆动高点抬高 且 最近两个已确认低点抬高
    - 等值闭合：其余（含相等/降低）都算不在
    - 摆动点用 L2 indicators.swing_pivots(ATR14, mult=5)，无未来函数
"""
import argparse
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, "..", ".."))
_L2 = os.path.join(_ROOT, "l2-compute")
if _L2 not in sys.path:
    sys.path.insert(0, _L2)
import indicators  # noqa: E402  L2 公式 owner，唯一实现
import l2_in  # noqa: E402  L2 总输入口


def trend_up(bars, n=14, mult=5):
    """一段 K 线是否"趋势在"：最近两个已确认摆动高点抬高 且 低点抬高。

    返回 (bool, detail)：detail 含最近两个高低点，供核对。
    数据不足（高低点不够两个）返回 False + 说明。
    """
    if not bars or len(bars) < n * 3:
        return False, {"reason": "bars不足"}
    highs = [b["high"] for b in bars]
    lows = [b["low"] for b in bars]
    closes = [b["close"] for b in bars]
    piv = indicators.swing_pivots(highs, lows, closes, n, mult)
    hi = [(idx, price) for d, idx, price, ci in piv if d == 1]
    lo = [(idx, price) for d, idx, price, ci in piv if d == -1]
    if len(hi) < 2 or len(lo) < 2:
        return False, {"reason": "pivot不足", "hi": len(hi), "lo": len(lo)}
    hh = hi[-1][1] > hi[-2][1]
    lh = lo[-1][1] > lo[-2][1]
    detail = {"prev_hi": hi[-2][1], "last_hi": hi[-1][1],
              "prev_lo": lo[-2][1], "last_lo": lo[-1][1],
              "high_up": hh, "low_up": lh}
    return (hh and lh), detail


def build(out_dir, verbose=False):
    result = {}
    for level, fname in (("daily", "watchlist_daily_trend.txt"),
                         ("weekly", "watchlist_weekly_trend.txt")):
        symbols = l2_in.kline_symbols(level)
        keep = []
        for sym in symbols:
            doc = l2_in.kline_doc(sym, level)
            if not doc:
                continue
            up, detail = trend_up(doc.get("bars") or [])
            if up:
                keep.append(sym.replace("US.", ""))
                if verbose:
                    print("  [%s] %s 趋势在 hi %.4g>%.4g lo %.4g>%.4g"
                          % (level, sym, detail["last_hi"], detail["prev_hi"],
                             detail["last_lo"], detail["prev_lo"]))
        path = os.path.join(out_dir, fname)
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(keep))
        result[level] = (len(keep), len(symbols), path)
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description="生成 TOS 用的趋势 watchlist（趋势判断在仓库）")
    ap.add_argument("--out-dir", default=os.path.join(_ROOT, "agents", "thinkScript"),
                    help="输出目录，默认 agents/thinkScript/")
    ap.add_argument("--verbose", action="store_true", help="打印每只票的高低点明细")
    args = ap.parse_args(argv)
    os.makedirs(args.out_dir, exist_ok=True)
    res = build(args.out_dir, args.verbose)
    for level, (n, tot, path) in res.items():
        print("%s 趋势在 %d/%d 只 -> %s" % (level, n, tot, path))
    print("提示：这两份列表是动态快照，趋势变动后重跑本脚本并重新导入 TOS。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
