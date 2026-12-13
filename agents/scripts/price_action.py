#!/usr/bin/env python3
"""多空视角价格行为工具——技术分析师 SOP 的算数脚本。

只算价格行为事实，不做判断，也不识别任何形态（双底、头肩之类一律不做）。
目标是**防止 AI 漏判**：把观察口径放宽、周期加全，让事实自己摆出来；
"这是不是底、谁占上风、算不算确认"由技术分析师按 SOP 判断。

防漏判靠两件事：
  1. 多周期——weekly/daily/4h/2h/60m/30m 全部可看，默认全跑；
  2. 两套摆动口径——K=5 看主结构方向，K=1 列相邻局部极值（不过滤，
     被 K=5 丢掉的次低点/次高点在这里现形，如 11-25 的 607.74）。

事实项：摆动点抬高/降低、背驰（DIF 在摆动点的对比）、局部极值、量比、
K 线实体与影线、关键位、大盘宽度、RS。取数走 L2 总口，EMA 复用 indicators。
git 根目录自动定位，从任意目录都能跑。

背驰口径：summarize 只报最近一对摆动点（看当下方向）；divergence_history
两个级别(k=5结构级 / k=1敏感级)各扫全部摆动点、列全部背驰不截断（防漏看
历史低点，如 NFLX 11/20 的底背驰曾被 [-2:] 截掉；k=1 比 k=5 多捞回一半）。
判定统一走 _divergence，口径只有一份。只报形态，确认/过滤交给分析层。

用法（子命令）：
    python3 agents/scripts/price_action.py market
    python3 agents/scripts/price_action.py sector 光通信
    python3 agents/scripts/price_action.py symbol US.COHR
    python3 agents/scripts/price_action.py symbol US.COHR daily 4h
    python3 agents/scripts/price_action.py full US.COHR
    python3 agents/scripts/price_action.py full US.COHR --out output/price_action/US.COHR.txt

    market  四大指数日线 + 大盘宽度快照
    sector  某分组全部成员的摆动结构与距高（组名见 watchlist.json）
    symbol  单标的指定周期（默认全部 6 个周期）的完整价格行为
    full    大盘 → 个股所属板块 → 个股全部周期，自上而下一次跑完

    --out 为可选参数（所有子命令通用）：把完整结果写入文件，只在屏幕回显一行路径。
    长输出（full / 多周期全历史背驰）走 --out 落盘后分段读，不会被终端/工具截断，
    也无需为看全内容重跑子命令。不传则照旧打印到屏幕。
"""
import argparse
import contextlib
import io
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, "..", ".."))
_L2 = os.path.join(_ROOT, "l2-compute")
if _L2 not in sys.path:
    sys.path.insert(0, _L2)

import indicators  # noqa: E402  复用 L2 的 EMA
import l2_in       # noqa: E402  L2 总输入口

WATCHLIST = os.path.join(_ROOT, "l3-analysis", "trading_system", "config", "watchlist.json")
BENCH = ["US.SPY", "US.QQQ", "US.DIA", "US.IWM"]
DEFAULT_LEVELS = ["weekly", "daily", "4h", "2h", "60m", "30m"]
SWING_K = 5          # 主摆动点：左右各 5 根，看结构方向
LOCAL_K = 1          # 局部极值：相邻比较，不过滤——防漏判的关键
VOL_WINDOW = 20      # 量能比的均量窗口
LOCAL_SHOW = 12      # 局部极值列表显示最近 N 根


# --------------------------------------------------------------------------- 取数
def load_bars(symbol, level):
    """原始 bars（含 volume），走 L2 总口。缺数据返回 (None, 原因)。"""
    doc = l2_in.kline_doc(symbol, level)
    if doc is None:
        return None, "no_file"
    bars = doc.get("bars") or []
    if not bars:
        return None, "empty"
    return bars, None


def watchlist():
    with open(WATCHLIST, encoding="utf-8") as f:
        return json.load(f)


def group_of(cfg, symbol):
    for name, node in cfg.items():
        if name.startswith("_"):
            continue
        for members in (node.get("subs") or {}).values():
            if symbol in members:
                return name
    return None


def members_of(cfg, group):
    node = cfg.get(group)
    if not node:
        return []
    out = []
    for members in (node.get("subs") or {}).values():
        out.extend(members)
    return out


# --------------------------------------------------------------------------- 计算（事实，非判断）
def dif_series(bars):
    """DIF = EMA12 - EMA26。背驰比较用的动能序列。"""
    closes = [b["close"] for b in bars]
    return [a - b for a, b in zip(indicators.ema(closes, 12), indicators.ema(closes, 26))]


def swings(bars, k):
    """摆动高低点：左右各 k 根都更低/更高的那根。返回 (类型, 下标, 日期, 价格)。"""
    out = []
    for i in range(k, len(bars) - k):
        hi, lo = bars[i]["high"], bars[i]["low"]
        if all(hi > bars[j]["high"] for j in range(i - k, i)) and \
           all(hi > bars[j]["high"] for j in range(i + 1, i + k + 1)):
            out.append(("高", i, bars[i]["date"], hi))
        if all(lo < bars[j]["low"] for j in range(i - k, i)) and \
           all(lo < bars[j]["low"] for j in range(i + 1, i + k + 1)):
            out.append(("低", i, bars[i]["date"], lo))
    return out


def _divergence(kind, p1, p2, d1, d2):
    """相邻两个同类摆动点的背驰判定。唯一口径，summarize 与全历史清单共用。

    高(顶背驰): 价格抬高但动能没跟上(dif 降低)；低(底背驰): 价格降低但动能没创新低(dif 抬高)。
    """
    if kind == "高":
        return "★顶背驰(买方动能衰减)" if p2 > p1 and d2 < d1 else "动能同步"
    return "★底背驰(卖方动能衰减)" if p2 < p1 and d2 > d1 else "动能同步"


def summarize(sw, dif, kind):
    """最近一对同类摆动点：价格方向 + DIF 是否同步 → 抬高/降低、背驰。"""
    pts = [p for p in sw if p[0] == kind][-2:]
    if len(pts) < 2:
        return "%s点: 数据不足" % kind
    (_, i1, d1, p1), (_, i2, d2, p2) = pts
    price = "抬高" if p2 > p1 else ("降低" if p2 < p1 else "持平")
    div = _divergence(kind, p1, p2, dif[i1], dif[i2])
    return "%s点: %s %s [%s→%s %g→%g, DIF %+.2f→%+.2f]" % (
        kind, price, div, str(d1)[4:], str(d2)[4:], p1, p2, dif[i1], dif[i2])


def divergence_history(bars, dif, k, kind):
    """某级别(k)下扫全部同类摆动点，逐对比对，列全部背驰——不截断、不过滤。

    为什么两个级别都跑：
      k=5 结构级——隔5根，滤掉噪声，看大结构背驰；
      k=1 敏感级——相邻比，把 k=5 丢掉的次低点背驰捞回来（实测 NFLX 日线
      k=5 低背驰7次、k=1 有13次，只跑 k=5 会漏一半）。
    判定统一走 _divergence，没有第二套口径。没有背驰写"无"。
    """
    pts = [p for p in swings(bars, k) if p[0] == kind]
    hits = []
    for prev, cur in zip(pts, pts[1:]):
        _, i1, d1, p1 = prev
        _, i2, d2, p2 = cur
        div = _divergence(kind, p1, p2, dif[i1], dif[i2])
        if div == "动能同步":
            continue
        hits.append("%s→%s %g→%g (DIF %+.2f→%+.2f)" % (
            str(d1)[4:], str(d2)[4:], p1, p2, dif[i1], dif[i2]))
    label = "主摆动5根" if k == SWING_K else "局部相邻1根"
    return "  %s·%s背驰全历史(%d次): %s" % (
        label, kind, len(hits), "  ".join(hits) if hits else "无")


def local_extremes(bars, dif, k=LOCAL_K, show=LOCAL_SHOW):
    """最近 show 根里的全部局部高低点，相邻比较、不过滤。

    与 k=5 的摆动点互补：5 根窗口会把'左侧不远处有更低点'的次低点过滤掉，
    这里按相邻两根比较，把每一次探底/冲高都列出来，防止 AI 漏看被过滤的结构。
    只列事实，不归纳形态（是不是双底/头肩由分析师判断）。
    """
    pts = swings(bars, k)
    recent = [p for p in pts if p[1] >= len(bars) - show]
    if not recent:
        return "  局部高低(相邻%d根, 近%d根): 无" % (k, show)
    items = ["%s%s:%g/D%+.1f" % (t, str(d)[4:], v, dif[i]) for t, i, d, v in recent]
    return "  局部高低(相邻%d根, 近%d根): %s" % (k, show, "  ".join(items))


def vol_ratio(bars):
    if len(bars) < VOL_WINDOW + 1:
        return None
    avg = sum(b["volume"] for b in bars[-VOL_WINDOW - 1:-1]) / VOL_WINDOW
    return bars[-1]["volume"] / avg if avg else None


def ret(bars, n):
    return (bars[-1]["close"] / bars[-n - 1]["close"] - 1) * 100 if len(bars) > n else None


def dist_high(bars, n=250):
    hi = max(b["close"] for b in bars[-n:])
    return (bars[-1]["close"] / hi - 1) * 100 if hi else None


def pct(v, digits=2):
    return "%+.2f%%" % v if v is not None else "NA"


# --------------------------------------------------------------------------- 子命令
def print_symbol(symbol, level):
    bars, gap = load_bars(symbol, level)
    if gap:
        print("  [%s] 缺数据: %s" % (level, gap))
        return
    dif = dif_series(bars)
    sw = swings(bars, SWING_K)
    last = bars[-1]
    print("  === %s %s 收%g DIF%+.2f (%d根, 截至 %s) ===" % (
        symbol, level, last["close"], dif[-1], len(bars), last["date"]))
    print("  主摆动(左右%d根): %s | %s" % (
        SWING_K, summarize(sw, dif, "高"), summarize(sw, dif, "低")))
    print(divergence_history(bars, dif, SWING_K, "高"))
    print(divergence_history(bars, dif, SWING_K, "低"))
    print(divergence_history(bars, dif, LOCAL_K, "高"))
    print(divergence_history(bars, dif, LOCAL_K, "低"))
    print(local_extremes(bars, dif))
    hi20 = max(b["high"] for b in bars[-20:])
    lo20 = min(b["low"] for b in bars[-20:])
    vr = vol_ratio(bars)
    print("  关键位: 近20日高/低=%g/%g  距250日高(收)=%s  量比(末根/前%d均)=%s" % (
        hi20, lo20, pct(dist_high(bars), 1), VOL_WINDOW,
        ("%.2fx" % vr) if vr is not None else "NA"))
    highs = [b["high"] for b in bars]
    lows = [b["low"] for b in bars]
    closes = [b["close"] for b in bars]
    ld = indicators.ladder(highs, lows)
    print("  梯子: 蓝[%.3f/%.3f] 黄[%.3f/%.3f] (上沿/下沿)" % (
        ld["blue_upper"][-1], ld["blue_lower"][-1],
        ld["yellow_upper"][-1], ld["yellow_lower"][-1]))
    fib = indicators.fib_levels(highs, lows, closes)
    if fib is None:
        print("  斐波那契: 算不出(段不足)")
    else:
        lv = fib["levels"]
        print("  斐波那契: 段%g→%g  0.382=%g 0.5=%g 0.618=%g 黄金带=[%g,%g]" % (
            fib["start"], fib["end"], lv["0.382"], lv["0.500"], lv["0.618"],
            fib["golden"][0], fib["golden"][1]))
    print("  涨跌(按本周期根数计): 5=%s 20=%s 60=%s" % (
        pct(ret(bars, 5)), pct(ret(bars, 20)), pct(ret(bars, 60))))
    print("  近5根 (日期 开 高 低 收 量M 实体):")
    for b in bars[-5:]:
        body = "阳" if b["close"] >= b["open"] else "阴"
        print("    %s %g %g %g %g %.1fM %s实体%g" % (
            b["date"], b["open"], b["high"], b["low"], b["close"],
            b["volume"] / 1e6, body, abs(b["close"] - b["open"])))


def cmd_market():
    print("=== 大盘：四大指数日线摆动结构 ===")
    for s in BENCH:
        bars, gap = load_bars(s, "daily")
        if gap:
            print("  %s 缺数据: %s" % (s, gap))
            continue
        dif, sw = dif_series(bars), swings(bars, SWING_K)
        print("  %-7s 收%-8g %s | %s | 距高%s" % (
            s[3:], bars[-1]["close"], summarize(sw, dif, "高"),
            summarize(sw, dif, "低"), pct(dist_high(bars), 1)))
        print("   " + local_extremes(bars, dif).strip())
    doc = l2_in.market_health_doc()
    if not doc:
        print("\n=== 大盘宽度: 无快照 ===")
        return
    bd = doc.get("breadth_divergence", {})
    print("\n=== 大盘宽度 (快照 %s) ===" % doc.get("date"))
    print("  站上200日线=%s%%  52周新高=%s 新低=%s  派发日=%s  exposure=%s  cycle=%s" % (
        bd.get("above_sma200_pct"), bd.get("new_high_52week_count"),
        bd.get("new_low_52week_count"), doc.get("distribution_day_count"),
        doc.get("exposure_score"), doc.get("cycle_state")))


def cmd_sector(group):
    cfg = watchlist()
    members = members_of(cfg, group)
    if not members:
        print("分组 '%s' 不存在或无成员。可用组名见 watchlist.json。" % group)
        return
    print("=== 板块：%s (%d只) 日线摆动结构 ===" % (group, len(members)))
    for s in members:
        bars, gap = load_bars(s, "daily")
        if gap:
            print("  %-8s 缺数据: %s" % (s, gap))
            continue
        dif, sw = dif_series(bars), swings(bars, SWING_K)
        print("  %-8s 收%-9g %s | %s | 距高%s 20d=%s" % (
            s[3:], bars[-1]["close"], summarize(sw, dif, "高"),
            summarize(sw, dif, "低"), pct(dist_high(bars), 1), pct(ret(bars, 20))))
        print("   " + local_extremes(bars, dif).strip())


def cmd_symbol_levels(symbol, levels):
    print("=== 个股：%s ===" % symbol)
    for level in levels:
        print_symbol(symbol, level)
    rs = l2_in.rs_doc()
    if rs:
        row = (rs.get("bySymbol") or {}).get(symbol)
        if row:
            print("  RS (快照 %s): rs=%s 1m=%s 3m=%s 12m=%s stage=%s" % (
                rs.get("date"), row.get("rs"), row.get("rs1m"),
                row.get("rs3m"), row.get("rs12m"), row.get("stage")))


def cmd_full(symbol):
    cfg = watchlist()
    group = group_of(cfg, symbol)
    cmd_market()
    print()
    if group:
        cmd_sector(group)
    else:
        print("=== 板块：%s 不在任何分组 ===" % symbol)
    print()
    cmd_symbol_levels(symbol, DEFAULT_LEVELS)


def dispatch(args):
    if args.cmd == "market":
        cmd_market()
    elif args.cmd == "sector":
        cmd_sector(args.group)
    elif args.cmd == "symbol":
        cmd_symbol_levels(args.symbol, args.levels)
    elif args.cmd == "full":
        cmd_full(args.symbol)


def main():
    ap = argparse.ArgumentParser(description="多空视角价格行为工具（只算事实，不做判断；多周期+双口径防漏判）")
    sub = ap.add_subparsers(dest="cmd", required=True)
    parsers = []
    parsers.append(sub.add_parser("market", help="四大指数日线 + 大盘宽度"))
    p_sector = sub.add_parser("sector", help="某分组全部成员")
    p_sector.add_argument("group", help="组名，如 光通信 / 半导体 / 存储")
    parsers.append(p_sector)
    p_symbol = sub.add_parser("symbol", help="单标的指定周期")
    p_symbol.add_argument("symbol", help="统一代码，如 US.COHR")
    p_symbol.add_argument("levels", nargs="*", default=DEFAULT_LEVELS,
                          help="周期 weekly/daily/4h/2h/60m/30m，默认全部 6 个")
    parsers.append(p_symbol)
    p_full = sub.add_parser("full", help="大盘→板块→个股 自上而下一次跑完")
    p_full.add_argument("symbol", help="统一代码，如 US.COHR")
    parsers.append(p_full)
    for p in parsers:
        p.add_argument("--out", help="把完整结果写入文件，屏幕只回显一行路径；长输出用它避免截断")
    args = ap.parse_args()

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        dispatch(args)
    text = buf.getvalue()
    if args.out:
        path = os.path.abspath(args.out)
        parent = os.path.dirname(path)
        if parent and not os.path.isdir(parent):
            os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        print("完整结果已写入 %s (%d 字节)" % (path, len(text)))
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
