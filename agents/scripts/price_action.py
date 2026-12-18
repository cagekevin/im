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
    python3 agents/scripts/price_action.py levels US.COHR
    python3 agents/scripts/price_action.py plan US.COHR --entry 100 --stop 95 --target 112 --target2 120

    market  四大指数日线 + 大盘宽度快照
    sector  某分组全部成员的摆动结构与距高（组名见 watchlist.json）
    symbol  单标的指定周期（默认全部 6 个周期）的完整价格行为（daily 附带静态关键位）
    full    大盘 → 个股所属板块 → 个股全部周期，自上而下一次跑完
    levels  静态关键位：摆动高低点聚类（多次试探带）；蓝梯等均线价不算关键位
    plan    交易计划算数：止损幅度、盈亏比、仓位反推、历史同条件基准胜率/期望 R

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
LEVEL_LOOKBACK = 250  # 静态关键位回看根数
LEVEL_TOL = 0.015     # 同一试探带的价格容差（1.5%）
LEVEL_MIN_TOUCHES = 2 # 至少被摆动点试探 N 次才算多次试探带
LEVEL_SWING_K = 1     # 关键位聚类用的摆动窗口（相邻1根，覆盖更全）
LEVEL_RECENT = 60     # 近期试探窗口（根）：近筹码权重单列，不改 x 总计数
LEVEL_MAX_SHOW = 6    # 上方/下方各最多显示 N 个带
PLAN_HORIZON = 20     # 基准胜率回测的持有窗口（交易日）
PLAN_SLIP_PCT = 0.1   # 真实成交口径：单边滑点%（买加、卖减），成本已计入成交价
                      # owner。同源：backtest.py 的 SLIP（全市场回测），改此处需同步它。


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


# --------------------------------------------------------------------------- 静态关键位 / 赔率
def high_bucket(dh_pct):
    """距 250 日高分档（dh_pct 为百分比负数），分档与 sector_action D 节一致。"""
    if dh_pct > -10:
        return "> -10%"
    if dh_pct > -25:
        return "-25~-10%"
    if dh_pct > -50:
        return "-50~-25%"
    return "< -50%"


def key_level_zones(bars, lookback=LEVEL_LOOKBACK, tol=LEVEL_TOL,
                    min_touches=LEVEL_MIN_TOUCHES, k=LEVEL_SWING_K):
    """静态关键位 = 摆动高低点按价格聚类（多次试探带）。

    只算事实、不做结论：返回 {"above": [...], "below": [...]}，各带含
    avg/lo/hi/touches/highs/lows/last_date。读法由分析层负责：
    上方带若由低点构成（低>高）= 支撑失守变压力；下方带若由高点构成
    （高>低）= 压力收复变支撑。蓝梯/黄梯是 EMA，每天漂移，不算关键位。
    """
    if not bars:
        return {"above": [], "below": []}
    window = bars[-lookback:] if len(bars) > lookback else bars
    if len(window) < 2 * k + 2:
        return {"above": [], "below": []}
    close = bars[-1]["close"]
    recent_dates = {b["date"] for b in bars[-LEVEL_RECENT:]}   # 近窗口日期集合
    pts = sorted((p[3], p[0], p[2]) for p in swings(window, k))
    clusters = []
    for price, kind, date in pts:
        placed = False
        for c in clusters:
            if abs(price - c["avg"]) / c["avg"] <= tol:
                c["vals"].append(price)
                c["dates"].append(date)
                c["avg"] = sum(c["vals"]) / len(c["vals"])
                c["highs"] += 1 if kind == "高" else 0
                c["lows"] += 1 if kind == "低" else 0
                c["touches"] += 1
                c["last_date"] = max(c["last_date"], date)
                placed = True
                break
        if not placed:
            clusters.append({"vals": [price], "dates": [date], "avg": price,
                             "highs": 1 if kind == "高" else 0,
                             "lows": 1 if kind == "低" else 0,
                             "touches": 1, "last_date": date})
    zones = []
    for c in clusters:
        if c["touches"] < min_touches:
            continue
        zones.append({"avg": c["avg"], "lo": min(c["vals"]), "hi": max(c["vals"]),
                      "touches": c["touches"], "highs": c["highs"],
                      "lows": c["lows"], "last_date": c["last_date"],
                      "recent_touches": sum(1 for d in c["dates"] if d in recent_dates)})
    above = sorted([z for z in zones if z["avg"] > close], key=lambda z: z["avg"])
    below = sorted([z for z in zones if z["avg"] <= close], key=lambda z: -z["avg"])
    return {"above": above[:LEVEL_MAX_SHOW], "below": below[:LEVEL_MAX_SHOW]}


def _zone_text(z):
    return "%.2f-%.2f x%d(高%d/低%d) 近%d根:%d 最近%s" % (
        z["lo"], z["hi"], z["touches"], z["highs"], z["lows"],
        LEVEL_RECENT, z.get("recent_touches", 0), str(z["last_date"])[4:])


def flip_levels(bars, lookback=LEVEL_LOOKBACK, k=LEVEL_SWING_K):
    """支撑/压力翻转候选（事实）：前摆动低点被后续收盘跌破且当前仍低于它
    → 支撑失守变上方压力；前摆动高点被后续收盘站上且当前仍高于它
    → 压力收复变下方支撑。只列离现价最近的不重复价位。
    """
    window = bars[-lookback:] if len(bars) > lookback else bars
    out = {"lost_support": [], "reclaimed_resistance": []}
    if len(window) < 2 * k + 2:
        return out
    close = window[-1]["close"]
    for kind, i, date, price in swings(window, k):
        later = window[i + 1:]
        if kind == "低" and close < price and any(x["close"] < price for x in later):
            out["lost_support"].append((price, date))
        elif kind == "高" and close > price and any(x["close"] > price for x in later):
            out["reclaimed_resistance"].append((price, date))
    for key in out:
        kept = []
        for price, date in sorted(out[key], key=lambda x: abs(x[0] - close)):
            if any(abs(price - q) / q <= LEVEL_TOL for q, _ in kept):
                continue
            kept.append((price, date))
            if len(kept) >= 5:
                break
        out[key] = kept
    return out


def static_levels_lines(bars, level="daily"):
    zones = key_level_zones(bars)
    lines = ["  静态关键位(%s: 近%d根摆动聚类 k=%d ±%.1f%% ≥%d次; x=全窗试探, 近%d根:N=近期试探):" % (
        level, min(len(bars), LEVEL_LOOKBACK), LEVEL_SWING_K,
        LEVEL_TOL * 100, LEVEL_MIN_TOUCHES, LEVEL_RECENT)]
    if len(bars) >= 20:
        hi20 = max(b["high"] for b in bars[-20:])
        lo20 = min(b["low"] for b in bars[-20:])
        lines.append("    近20日高/低: %g / %g" % (hi20, lo20))
    sw = swings(bars, SWING_K)
    highs = [p for p in sw if p[0] == "高"]
    lows = [p for p in sw if p[0] == "低"]
    last_high = max(highs, key=lambda p: p[1]) if highs else None
    last_low = max(lows, key=lambda p: p[1]) if lows else None
    if last_high or last_low:
        lines.append("    最近主摆动(k=%d): 高 %s / 低 %s" % (
            SWING_K,
            ("%g(%s)" % (last_high[3], str(last_high[2])[4:])) if last_high else "无",
            ("%g(%s)" % (last_low[3], str(last_low[2])[4:])) if last_low else "无"))
    up = "  ".join(_zone_text(z) for z in zones["above"]) or "无"
    dn = "  ".join(_zone_text(z) for z in zones["below"]) or "无"
    lines.append("    上方带: " + up)
    lines.append("    下方带: " + dn)
    flips = flip_levels(bars)
    if flips["lost_support"]:
        lines.append("    支撑失守→上方压力: " + "  ".join(
            "%g(%s)" % (p, str(d)[4:]) for p, d in flips["lost_support"]))
    if flips["reclaimed_resistance"]:
        lines.append("    压力收复→下方支撑: " + "  ".join(
            "%g(%s)" % (p, str(d)[4:]) for p, d in flips["reclaimed_resistance"]))
    return lines


def plan_rr(entry, stop, target):
    """单目标盈亏比：风险=入场-失效，R/R=(目标-入场)/(入场-失效)。"""
    risk = entry - stop
    if risk <= 0:
        return None
    return {"risk_pct": risk / entry * 100,
            "reward_pct": (target - entry) / entry * 100,
            "rr": (target - entry) / risk}


def position_pct(risk_budget_pct, stop_pct):
    """仓位反推：仓位占资金% = 单笔风险预算% / 止损幅度% × 100。

    只在止损幅度 > 0 时有定义；不引入杠杆。
    """
    if not stop_pct or stop_pct <= 0:
        return None
    return risk_budget_pct / stop_pct * 100


def _watchlist_symbols(cfg):
    out = set()
    for name, node in cfg.items():
        if name.startswith("_") or not isinstance(node, dict):
            continue
        for members in (node.get("subs") or {}).values():
            if isinstance(members, list):
                out.update(members)
    return sorted(out)


def _summarize_r(rows):
    """rows: [(结果, R)]；结果取 win/stop/timeout。"""
    n = len(rows)
    if not n:
        return None
    wins = sum(1 for k, _ in rows if k == "win")
    stops = sum(1 for k, _ in rows if k == "stop")
    tos = sum(1 for k, _ in rows if k == "timeout")
    return {"n": n, "win": wins / n * 100, "stop": stops / n * 100,
            "timeout": tos / n * 100,
            "avg_r": sum(r for _, r in rows) / n}


def _is_confirm_bar(bars, i):
    """确认过滤：阳线 + 收盘位置>=0.6 + 量比>=1.2x（前20根均量）。"""
    b = bars[i]
    rng = b["high"] - b["low"]
    if rng <= 0 or b["close"] <= b["open"]:
        return False
    if (b["close"] - b["low"]) / rng < 0.6:
        return False
    if i < VOL_WINDOW:
        return False
    avg = sum(x.get("volume", 0) for x in bars[i - VOL_WINDOW:i]) / VOL_WINDOW
    return bool(avg) and b.get("volume", 0) / avg >= 1.2


def base_rates_for_plan(symbol, stop_pct, target_pct, horizon=PLAN_HORIZON):
    """真实成交口径的同条件首达基准（池内日线，非预测）。

    人不可能精确买在信号收盘：信号日 i 收盘确认 → 下一交易日开盘成交（+单边滑点）；
    收盘先到目标/止损 → 下一交易日开盘成交（-滑点）；都没到 = 第 horizon 日收盘判定，
    次日开盘卖。成交价与成本都计入 R，不是"收盘首达"的理想价。
    按 exposure 档分层（复用 sector_action 的唯一口径）；同一标的入场间隔 >= horizon，
    不再把同一段行情重复计成独立样本。
    """
    from sector_action import _exp_bucket, load_market_health  # 延迟 import：复用唯一分档口径

    bars, gap = load_bars(symbol, "daily")
    if gap:
        return None
    closes = [b["close"] for b in bars]
    cur_dh = indicators.distance_from_high(closes, 250)
    if cur_dh is None:
        return None
    bucket = high_bucket(cur_dh)

    mh = load_market_health()
    cur_date = max(mh) if mh else None
    cur_e = mh.get(cur_date) if cur_date else None
    cur_bkt = _exp_bucket(cur_e)

    def norm_date(d):
        s = str(d)
        return "%s-%s-%s" % (s[:4], s[4:6], s[6:]) if len(s) == 8 else s

    cfg = watchlist()
    all_bars = []
    for s in _watchlist_symbols(cfg):
        b, g = load_bars(s, "daily")
        if not g and b:
            all_bars.append(b)

    groups = {}          # bkt -> {"base":[...], "confirm":[...]}
    day_sets = {}        # bkt -> 有 exposure 的交易日集合（不是标的×天）
    for b_list in all_bars:
        cl = [x["close"] for x in b_list]
        op = [x["open"] for x in b_list]
        dates = [norm_date(x["date"]) for x in b_list]
        last_i = -10 ** 9
        for i in range(250, len(cl) - horizon - 2):
            if i - last_i < horizon:      # 非重叠：同一标的入场间隔 >= 持有窗口
                continue
            dh = indicators.distance_from_high(cl[:i + 1], 250)
            if dh is None or high_bucket(dh) != bucket:
                continue
            e = mh.get(dates[i])
            if e is None:                  # 没有 exposure 的日期不进分层（与 H 节同口径）
                continue
            bkt = _exp_bucket(e)
            day_sets.setdefault(bkt, set()).add(dates[i])
            entry = op[i + 1] * (1 + PLAN_SLIP_PCT / 100)
            sp = entry * (1 + stop_pct / 100)
            tp = entry * (1 + target_pct / 100)
            risk = entry - sp
            if risk <= 0:
                continue
            res = None
            for j in range(i + 1, i + horizon + 1):
                c = cl[j]
                if c <= sp:
                    ex = op[j + 1] * (1 - PLAN_SLIP_PCT / 100)
                    res = ("stop", (ex - entry) / risk)
                    break
                if c >= tp:
                    ex = op[j + 1] * (1 - PLAN_SLIP_PCT / 100)
                    res = ("win", (ex - entry) / risk)
                    break
            if res is None:
                j = i + horizon
                ex = op[j + 1] * (1 - PLAN_SLIP_PCT / 100)
                res = ("timeout", (ex - entry) / risk)
            last_i = i
            for key in ("base", "confirm"):
                if key == "confirm" and not _is_confirm_bar(b_list, i):
                    continue
                groups.setdefault(bkt, {"base": [], "confirm": []})[key].append(res)
                groups.setdefault("ALL", {"base": [], "confirm": []})[key].append(res)

    summary = {}
    for bkt, g in groups.items():
        summary[bkt] = {k: _summarize_r(v) for k, v in g.items()}
    days = {bkt: len(ds) for bkt, ds in day_sets.items()}
    days["ALL"] = len(mh)
    return {"bucket": bucket, "cur_dh": cur_dh,
            "cur_date": cur_date, "cur_exposure": cur_e, "cur_exp_bucket": cur_bkt,
            "days": days, "summary": summary}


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
    if level == "daily":
        for line in static_levels_lines(bars, level):
            print(line)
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


def cmd_levels(symbol, level):
    bars, gap = load_bars(symbol, level)
    if gap:
        print("%s [%s] 缺数据: %s" % (symbol, level, gap))
        return
    print("=== 静态关键位：%s %s 收%g ===" % (symbol, level, bars[-1]["close"]))
    for line in static_levels_lines(bars, level):
        print(line)


def cmd_plan(symbol, entry, stop, target, target2, horizon, risk_budget):
    if entry <= stop:
        print("[ERROR] 多头计划要求 entry > stop")
        return
    if target <= entry:
        print("[ERROR] 目标 T1 必须 > entry")
        return
    m1 = plan_rr(entry, stop, target)
    if m1 is None:
        print("[ERROR] 无法计算盈亏比（entry <= stop）")
        return
    print("=== 交易计划算数：%s ===" % symbol)
    pos = position_pct(risk_budget, m1["risk_pct"])
    pos_txt = ("%.1f%%资金" % pos) if pos is not None else "算不出"
    print("  入场 %g | 收盘失效 %g | 风险 %.2f%% | 仓位(单笔风险%.2f%%资金)=%s" % (
        entry, stop, m1["risk_pct"], risk_budget, pos_txt))
    print("  T1 %g: %s R/R %.2f" % (target, pct(m1["reward_pct"]), m1["rr"]))
    if target2 is not None:
        if target2 > entry:
            m2 = plan_rr(entry, stop, target2)
            print("  T2 %g: %s R/R %.2f" % (target2, pct(m2["reward_pct"]), m2["rr"]))
        else:
            print("  T2 %g: 无效（必须 > entry）" % target2)
    rates = base_rates_for_plan(symbol, (stop / entry - 1) * 100,
                                (target / entry - 1) * 100, horizon)
    if rates is None:
        print("  基准胜率: 无数据（缺该标的日线或距250日高算不出）")
        return
    print("  基准胜率（真实成交口径；同距250日高分档 %s；池内日线；%d个交易日；T1；非预测）:" % (
        rates["bucket"], horizon))
    print("  当前 exposure=%s (%s) -> 档位 %s" % (
        rates["cur_exposure"], rates["cur_date"], rates["cur_exp_bucket"]))
    print("  %-7s %4s | %-27s | %s" % (
        "档位", "天数", "无确认: N/T1先到/止损先到/平均R", "确认: N/T1先到/止损先到/平均R"))
    for bkt in ("<20", "20-40", "40-60", "60-80", ">=80", "ALL"):
        st = rates["summary"].get(bkt)
        if not st:
            continue
        b = st["base"]
        c = st["confirm"]
        b_txt = ("%d / %.1f%% / %.1f%% / %+.2f" % (
            b["n"], b["win"], b["stop"], b["avg_r"])) if b else "样本 0"
        c_txt = ("%d / %.1f%% / %.1f%% / %+.2f" % (
            c["n"], c["win"], c["stop"], c["avg_r"])) if c else "样本 0"
        print("  %-7s %4d | %-27s | %s" % (
            bkt, rates["days"].get(bkt, 0), b_txt, c_txt))
    print("  口径: 信号收盘确认→次日开盘成交(单边滑点%.1f%%)；收盘触发→次日开盘成交；"
          "同一标的入场间隔>=%d日；成本已计入R；非个股预测、样本含噪声。"
          % (PLAN_SLIP_PCT, horizon))
    print("  盈亏比公式: R/R=(目标-入场)/(入场-收盘失效)；仓位%=单笔风险预算%/止损幅度%。")


def dispatch(args):
    if args.cmd == "market":
        cmd_market()
    elif args.cmd == "sector":
        cmd_sector(args.group)
    elif args.cmd == "symbol":
        cmd_symbol_levels(args.symbol, args.levels)
    elif args.cmd == "full":
        cmd_full(args.symbol)
    elif args.cmd == "levels":
        cmd_levels(args.symbol, args.period)
    elif args.cmd == "plan":
        cmd_plan(args.symbol, args.entry, args.stop, args.target, args.target2,
                 args.horizon, args.risk_budget)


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
    p_levels = sub.add_parser("levels", help="静态关键位：摆动点聚类的多次试探带")
    p_levels.add_argument("symbol", help="统一代码，如 US.COHR")
    p_levels.add_argument("--period", default="daily", help="周期，默认 daily")
    parsers.append(p_levels)
    p_plan = sub.add_parser("plan", help="交易计划算数：盈亏比/仓位/基准胜率期望值")
    p_plan.add_argument("symbol", help="统一代码，如 US.COHR")
    p_plan.add_argument("--entry", type=float, required=True, help="入场价（静态关键位）")
    p_plan.add_argument("--stop", type=float, required=True, help="收盘失效位（静态关键位）")
    p_plan.add_argument("--target", type=float, required=True, help="T1 目标位")
    p_plan.add_argument("--target2", type=float, default=None, help="T2 目标位（可选）")
    p_plan.add_argument("--horizon", type=int, default=PLAN_HORIZON,
                        help="基准胜率回测持有窗口（交易日，默认 %d）" % PLAN_HORIZON)
    p_plan.add_argument("--risk-budget", type=float, default=0.5,
                        help="单笔风险预算占总资金%%（默认 0.5）")
    parsers.append(p_plan)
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
