#!/usr/bin/env python3
"""全市场日线回测：固定数据 + 固定口径，任何机器跑出同一结果。

数据源（唯一，禁止替换）：GitHub `xang1234/stock-screener` 的 release
`daily-price-data`（"Daily Price Data"，tag= daily-price-data），资产
`daily-price-us-20261217.json.gz`，下载地址：

  https://github.com/xang1234/stock-screener/releases/download/daily-price-data/daily-price-us-20261217.json.gz

落在本仓库 `l1-base/data/backtest/`。这是全市场 10040 只 × 每只 502 根日线
OHLCV（含 open/high/low/close/adj_close，2024-12-17 ~ 2026-12-17）。
换机器先跑 `--fetch` 下载；sha256 对不上直接报错——"固定用这份数据"由校验保证，
不靠 git 追踪 120MB 二进制。来源全貌、下载步骤、勿用错的数据见
`agents/回测分析师.md`「数据：固定、唯一、可校验」一节。

用法（仓库任意目录可跑）：
    python3 agents/scripts/backtest.py                 # 默认跑主策略结论
    python3 agents/scripts/backtest.py --confirm 0 2   # 改次日确认区间
    python3 agents/scripts/backtest.py --stops         # 止损止盈网格
    python3 agents/scripts/backtest.py --fetch         # 下载并校验数据

口径（改动前先读 agents/回测分析师.md，别在这里偷改）：
- 复权：factor = adj_close/close，open/high/low 同乘 factor，收入用 adj_close。
  原始 open/high/low 未复权，直接混用会在除权日造出假高开/假暴跌。
- 信号"高开低走"：当日涨幅>=5% 且收盘位置 (close-low)/(high-low)<0.6。
- 排除：收盘 <1 美元、当日振幅>100%（多为数据错误/仙股噪音）。
- 买点：次日开盘买（T+1），或次日收涨确认后第三天开盘买（T+2）。
- 滑点：单边 0.1%，买卖各扣一次。
- 持有到信号日第 N 个交易日收盘卖出；止损止盈日内双触保守算止损。

两个子命令（数据源不同，各管各的，别混）：
- 默认 / --stops：全市场固定快照，回答"某类形态后买、持有 N 天表现"。
- plan-base：本地清单 kline，回答"某个具体交易计划（entry/stop/target）的
  同条件历史基准胜率/期望R"，供技术分析师出计划时参考（非判决）。
"""
import argparse
import gzip
import hashlib
import json
import os
import statistics
import sys
import urllib.request
from collections import Counter

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, "..", ".."))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)   # plan-base 复用 price_action 的公共口径
_L2 = os.path.join(_ROOT, "l2-compute")
if _L2 not in sys.path:
    sys.path.insert(0, _L2)     # ladder-cross 复用 L2 的梯子公式（不重写）
import indicators  # noqa: E402  公式 owner = l2-compute/indicators.py，唯一实现
DATA_DIR = os.path.join(_ROOT, "l1-base", "data", "backtest")
NAME = "daily-price-us-20261217.json.gz"
PATH = os.path.join(DATA_DIR, NAME)
URL = ("https://github.com/xang1234/stock-screener/releases/download/"
       "daily-price-data/" + NAME)
SHA256 = "3b7492e5de4cef144b59cc7340e459ba6e5ffb66c558982da751967ca8c07c03"
SLIP = 0.001   # 单边滑点 0.1%。与 owner price_action.py::PLAN_SLIP_PCT 是同一真实成交口径，
               # 改那边必须同步这里（技术分析师.md 第六节写明口径）。
MIN_PRICE = 1.0
MAX_AMP = 1.0          # 当日振幅 >100% 排除
SIGNAL_PCT = 5.0       # 信号日涨幅下限
CLOSE_POS = 0.6        # 收盘位置上限


def fetch():
    os.makedirs(DATA_DIR, exist_ok=True)
    if os.path.exists(PATH):
        h = hashlib.sha256()
        with open(PATH, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        if h.hexdigest() == SHA256:
            print("[fetch] 已存在且校验通过：%s" % PATH)
            return 0
        print("[fetch] 校验不符，重新下载", file=sys.stderr)
    req = urllib.request.Request(URL, headers={"User-Agent": "im-backtest"})
    print("[fetch] 下载 %s ..." % URL, flush=True)
    raw = urllib.request.urlopen(req, timeout=300).read()
    with open(PATH, "wb") as f:
        f.write(raw)
    h = hashlib.sha256(raw).hexdigest()
    if h != SHA256:
        print("[fetch] !! sha256 不符：期望 %s 实得 %s" % (SHA256, h), file=sys.stderr)
        return 1
    print("[fetch] 下载完成，校验通过：%s" % PATH)
    return 0


def load():
    if not os.path.exists(PATH):
        raise RuntimeError("没有数据 %s，先跑 --fetch" % PATH)
    h = hashlib.sha256()
    with open(PATH, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    if h.hexdigest() != SHA256:
        raise RuntimeError("数据校验不符：%s（先跑 --fetch 重下）" % PATH)
    with gzip.open(PATH, "rb") as f:
        doc = json.load(f)
    return doc


def build_bars(prices):
    """原始价格 → 复权 OHLC 序列。复权因子只用当日 adj_close/close。"""
    bars = []
    for p in prices:
        c, a = p.get("close"), p.get("adj_close")
        o, hi, lo = p.get("open"), p.get("high"), p.get("low")
        if None in (c, a, o, hi, lo) or c <= 0 or hi <= lo:
            continue
        f = a / c
        bars.append({"date": p["date"], "o": o * f, "h": hi * f,
                     "l": lo * f, "c": a, "vol": p.get("volume") or 0})
    return bars


def signals(doc):
    """返回 [(symbol, bars, i)]：全市场高开低走信号。"""
    out = []
    for r in doc["rows"]:
        bars = build_bars(r["prices"])
        for i in range(1, len(bars) - 21):
            b = bars[i]
            if b["o"] < MIN_PRICE or b["h"] <= b["l"]:
                continue
            if (b["h"] - b["l"]) / b["l"] > MAX_AMP:
                continue
            prev = bars[i - 1]
            if prev["c"] <= 0:
                continue
            cr = (b["c"] / prev["c"] - 1) * 100
            pos = (b["c"] - b["l"]) / (b["h"] - b["l"])
            if cr >= SIGNAL_PCT and pos < CLOSE_POS:
                out.append((r["symbol"], bars, i))
    return out


def next_day_pct(bars, i):
    return (bars[i + 1]["c"] / bars[i]["c"] - 1) * 100


# --- ladder-cross：黄蓝梯子重合(收缩)后的蓝上穿黄（--ladder-cross） ---
# 用户假设：波动收缩 → 要么上要么下 → 下一根 blueMid 上穿 yellowMid → 买。
# 拆成两个事件：① 收缩(gap/band 小) ② 上穿(blueMid 从<=yellowMid 变 >yellowMid)。
# 口径全部复用 L2：梯子=indicators.ladder，gap 定义=PLAN-29 §3.3
# (gap/band，band=max(蓝带宽,黄带宽))，成交=hold()(次日开盘+滑点)，统计=metrics()。
LADDER_WARM = 90                  # EMA(89/90) 预热：前 90 根不算信号
SQUEEZE_RATIO = 0.5               # 收缩阈值：gap/band < 0.5（PLAN-29 参考值）
LOOKBACK = 3                      # 上穿日前 N 根内出现过收缩即算"收缩后上穿"


def ladder_series(bars):
    """复权 bars → 每根梯子值（dict of list）。公式只调 L2，不在本脚本重写。"""
    return indicators.ladder([b["h"] for b in bars], [b["l"] for b in bars])


def ladder_cross_signals(doc, squeeze_only=True):
    """返回 [(symbol, bars, i)]：i=上穿日。

    squeeze_only=True：上穿日前 LOOKBACK 根内出现过收缩（gap/band<SQUEEZE_RATIO）。
    squeeze_only=False：对照组——所有上穿，不要求收缩。
    上穿定义：blueMid[i-1] <= yellowMid[i-1] 且 blueMid[i] > yellowMid[i]。
    """
    out = []
    for r in doc["rows"]:
        bars = build_bars(r["prices"])
        if len(bars) < LADDER_WARM + 25:
            continue
        ld = ladder_series(bars)
        bu, bl = ld["blue_upper"], ld["blue_lower"]
        yu, yl = ld["yellow_upper"], ld["yellow_lower"]
        bm, ym = ld["blue_mid"], ld["yellow_mid"]
        for i in range(LADDER_WARM, len(bars) - 21):
            b = bars[i]
            if b["o"] < MIN_PRICE or b["h"] <= b["l"]:
                continue
            if (b["h"] - b["l"]) / b["l"] > MAX_AMP:
                continue
            if bm[i - 1] > ym[i - 1] or bm[i] <= ym[i]:
                continue                      # 不是上穿
            if not squeeze_only:
                out.append((r["symbol"], bars, i))
                continue
            band = max(bu[i] - bl[i], yu[i] - yl[i])
            if band <= 0:
                continue
            # 上穿日前 LOOKBACK 根（含上穿前一根）内出现过收缩
            squeezed = any(
                (lambda bd: bd > 0 and abs(bm[j] - ym[j]) / bd < SQUEEZE_RATIO)(
                    max(bu[j] - bl[j], yu[j] - yl[j]))
                for j in range(max(LADDER_WARM, i - LOOKBACK), i)
            )
            if squeezed:
                out.append((r["symbol"], bars, i))
    return out


def cmd_ladder_cross():
    doc = load()
    sq = ladder_cross_signals(doc, squeeze_only=True)
    allc = ladder_cross_signals(doc, squeeze_only=False)
    print("数据 %s | as_of %s | 全市场 %d 只" % (NAME, doc["as_of_date"], len(doc["rows"])))
    print("梯子预热 %d 根；收缩阈值 gap/band<%.2f；上穿前 %d 根内有收缩"
          % (LADDER_WARM, SQUEEZE_RATIO, LOOKBACK))
    print("上穿信号：收缩后 %d 个 | 全部上穿 %d 个（对照组）\n" % (len(sq), len(allc)))
    print("=== 蓝上穿黄后买入（次日开盘+滑点0.1%/边，持有到第N日收盘）===")
    for N in (5, 10, 20):
        show("第%d日 收缩后上穿" % N, metrics(hold(sq, 1, N)))
        show("第%d日 全部上穿(对照)" % N, metrics(hold(allc, 1, N)))
    # 非重叠：同一标的两次信号间隔 >= 20 根，避免同一段行情重复计数
    def nonoverlap(sigs, gap=20):
        seen = {}
        out = []
        for sym, bars, i in sigs:
            if i - seen.get(sym, -10 ** 9) < gap:
                continue
            seen[sym] = i
            out.append((sym, bars, i))
        return out
    print("\n=== 非重叠（同一标的间隔>=20根）===")
    for N in (5, 10, 20):
        show("第%d日 收缩后上穿" % N, metrics(hold(nonoverlap(sq), 1, N)))
        show("第%d日 全部上穿(对照)" % N, metrics(hold(nonoverlap(allc), 1, N)))
    return 0


def hold(sigs, buy_off, N):
    """买入→持有到第 N 日收盘的收益列表。"""
    xs = []
    for _sym, bars, i in sigs:
        ib = i + buy_off
        if i + N >= len(bars) or ib >= len(bars):
            continue
        entry = bars[ib]["o"] * (1 + SLIP)
        ex = bars[i + N]["c"] * (1 - SLIP)
        xs.append((ex / entry - 1) * 100)
    return xs


def stop_take(sigs, buy_off, N, s, t):
    """止损止盈：日内双触保守算止损；跳空按开盘价成交。"""
    xs, why = [], Counter()
    for _sym, bars, i in sigs:
        ib = i + buy_off
        if i + N >= len(bars):
            continue
        entry = bars[ib]["o"] * (1 + SLIP)
        stop, target = entry * (1 - s / 100), entry * (1 + t / 100)
        ex, reason = None, "time"
        for j in range(ib, i + N + 1):
            o, hi, lo = bars[j]["o"], bars[j]["h"], bars[j]["l"]
            if lo <= stop:
                ex = min(stop, o)
                reason = "stop"
                break
            if hi >= target:
                ex = max(target, o)
                reason = "target"
                break
        if ex is None:
            ex = bars[i + N]["c"]
        why[reason] += 1
        xs.append((ex * (1 - SLIP) / entry - 1) * 100)
    return xs, why


def metrics(xs):
    if not xs:
        return None
    n = len(xs)
    up = sum(1 for x in xs if x > 0)
    win = [x for x in xs if x > 0]
    loss = [x for x in xs if x <= 0]
    aw = statistics.mean(win) if win else 0
    al = abs(statistics.mean(loss)) if loss else 0
    return {"n": n, "wr": 100 * up / n, "mean": statistics.mean(xs),
            "med": statistics.median(xs), "aw": aw, "al": al,
            "payoff": aw / al if al else 9.99,
            "exp": (100 * up / n) * aw - (1 - 100 * up / n / 100) * al}


def show(label, m):
    if not m:
        print("  %-26s 无样本" % label)
        return
    print("  %-26s n=%5d 均值%+7.2f%% 中位%+7.2f%% 胜率%3.0f%%"
          % (label, m["n"], m["mean"], m["med"], m["wr"]))


# --------------------------------------------------------------------------- plan-base：本地清单 kline 的交易计划基准
def plan_base(symbol, stop_pct, target_pct, horizon=None):
    """某个交易计划(entry/stop/target)的同条件历史基准胜率/期望R。

    数据源是本地清单 kline（不是全市场固定快照）——服务实盘清单票的当下计划判断。
    复用 price_action 的公共口径：high_bucket 分档、_is_confirm_bar 确认过滤、
    PLAN_SLIP_PCT 滑点、load_bars 取数；复用 sector_action 的 exposure 分档。
    这些都只引用不重写，避免同一概念两处实现。
    真实成交口径 + 非重叠（同一标的入场间隔 >= horizon）+ 收盘触发次日开盘卖。
    """
    import price_action as pa
    horizon = horizon or pa.PLAN_HORIZON
    from sector_action import _exp_bucket, load_market_health

    bars, gap = pa.load_bars(symbol, "daily")
    if gap:
        return None
    closes = [b["close"] for b in bars]
    cur_dh = pa.indicators.distance_from_high(closes, 250)
    if cur_dh is None:
        return None
    bucket = pa.high_bucket(cur_dh)

    mh = load_market_health()
    cur_date = max(mh) if mh else None
    cur_e = mh.get(cur_date) if cur_date else None
    cur_bkt = _exp_bucket(cur_e)

    def norm_date(d):
        s = str(d)
        return "%s-%s-%s" % (s[:4], s[4:6], s[6:]) if len(s) == 8 else s

    cfg = pa.watchlist()
    all_bars = []
    for s in pa._watchlist_symbols(cfg):
        b, g = pa.load_bars(s, "daily")
        if not g and b:
            all_bars.append(b)

    groups = {}           # bkt -> {"base":[...], "confirm":[...]}
    day_sets = {}         # bkt -> 有 exposure 的交易日集合
    slip = pa.PLAN_SLIP_PCT
    for b_list in all_bars:
        cl = [x["close"] for x in b_list]
        op = [x["open"] for x in b_list]
        dates = [norm_date(x["date"]) for x in b_list]
        last_i = -10 ** 9
        for i in range(250, len(cl) - horizon - 2):
            if i - last_i < horizon:      # 非重叠
                continue
            dh = pa.indicators.distance_from_high(cl[:i + 1], 250)
            if dh is None or pa.high_bucket(dh) != bucket:
                continue
            e = mh.get(dates[i])
            if e is None:
                continue
            bkt = _exp_bucket(e)
            day_sets.setdefault(bkt, set()).add(dates[i])
            entry = op[i + 1] * (1 + slip / 100)
            sp = entry * (1 + stop_pct / 100)
            tp = entry * (1 + target_pct / 100)
            risk = entry - sp
            if risk <= 0:
                continue
            res = None
            for j in range(i + 1, i + horizon + 1):
                c = cl[j]
                if c <= sp:
                    ex = op[j + 1] * (1 - slip / 100)
                    res = ("stop", (ex - entry) / risk)
                    break
                if c >= tp:
                    ex = op[j + 1] * (1 - slip / 100)
                    res = ("win", (ex - entry) / risk)
                    break
            if res is None:
                j = i + horizon
                ex = op[j + 1] * (1 - slip / 100)
                res = ("timeout", (ex - entry) / risk)
            last_i = i
            for key in ("base", "confirm"):
                if key == "confirm" and not pa._is_confirm_bar(b_list, i):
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
            "days": days, "summary": summary, "horizon": horizon, "slip": slip}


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


def cmd_plan_base(symbol, entry, stop, target, horizon):
    if entry <= stop or target <= entry:
        print("[ERROR] 要求 entry > stop 且 target > entry")
        return
    import price_action as pa
    m1 = pa.plan_rr(entry, stop, target)
    rates = plan_base(symbol, (stop / entry - 1) * 100,
                      (target / entry - 1) * 100, horizon)
    if rates is None:
        print("  基准胜率: 无数据（缺该标的日线或距250日高算不出）")
        return
    print("  plan-base（真实成交口径；同距250日高分档 %s；本地清单kline；%d个交易日；T1；非预测）:"
          % (rates["bucket"], rates["horizon"]))
    print("  当前 exposure=%s (%s) -> 档位 %s" % (
        rates["cur_exposure"], rates["cur_date"], rates["cur_exp_bucket"]))
    print("  %-7s %4s | %-27s | %s" % (
        "档位", "天数", "无确认: N/T1先到/止损先到/平均R", "确认: N/T1先到/止损先到/平均R"))
    for bkt in ("<20", "20-40", "40-60", "60-80", ">=80", "ALL"):
        st = rates["summary"].get(bkt)
        if not st:
            continue
        b, c = st["base"], st["confirm"]
        b_txt = ("%d / %.1f%% / %.1f%% / %+.2f" % (
            b["n"], b["win"], b["stop"], b["avg_r"])) if b else "样本 0"
        c_txt = ("%d / %.1f%% / %.1f%% / %+.2f" % (
            c["n"], c["win"], c["stop"], c["avg_r"])) if c else "样本 0"
        print("  %-7s %4d | %-27s | %s" % (
            bkt, rates["days"].get(bkt, 0), b_txt, c_txt))
    print("  口径: 信号收盘确认→次日开盘成交(单边滑点%.1f%%)；收盘触发→次日开盘成交；"
          "同一标的入场间隔>=%d日；成本已计入R；非个股预测、样本含噪声。"
          % (rates["slip"], rates["horizon"]))
    print("  局限: 本地清单kline、两年级历史、大概率参考非判决；R/R=%.2f。" % m1["rr"])


def main(argv=None):
    ap = argparse.ArgumentParser(description="回测：默认全市场形态，plan-base 交易计划基准")
    ap.add_argument("--fetch", action="store_true", help="下载并校验固定数据")
    ap.add_argument("--confirm", nargs=2, type=float, metavar=("LO", "HI"),
                    help="次日确认涨幅区间，默认 0 2（微涨确认）")
    ap.add_argument("--stops", action="store_true", help="跑止损止盈网格")
    ap.add_argument("--plan-base", action="store_true", help="切到交易计划基准模式")
    ap.add_argument("--ladder-cross", action="store_true",
                    help="黄蓝梯子收缩后上穿回测（全市场冻结快照）")
    ap.add_argument("--symbol", help="plan-base 模式：统一代码 US.X")
    ap.add_argument("--entry", type=float, help="plan-base 模式：入场价")
    ap.add_argument("--stop", type=float, help="plan-base 模式：收盘失效价")
    ap.add_argument("--target", type=float, help="plan-base 模式：T1 目标价")
    ap.add_argument("--horizon", type=int, default=None, help="plan-base 模式：持有窗口，默认跟随 price_action")
    args = ap.parse_args(argv)

    if args.fetch:
        return fetch()

    if args.ladder_cross:
        return cmd_ladder_cross()

    if args.plan_base:
        if not all((args.symbol, args.entry is not None,
                    args.stop is not None, args.target is not None)):
            print("[ERROR] --plan-base 需要 --symbol --entry --stop --target", file=sys.stderr)
            return 1
        cmd_plan_base(args.symbol, args.entry, args.stop, args.target, args.horizon)
        return 0

    doc = load()
    sigs = signals(doc)
    print("数据 %s | as_of %s | 全市场 %d 只 | 高开低走信号 %d 个"
          % (NAME, doc["as_of_date"], len(doc["rows"]), len(sigs)))

    lo, hi = args.confirm if args.confirm else (0, 2)
    conf = [s for s in sigs if lo < next_day_pct(s[1], s[2]) <= hi]
    print("次日确认 (%.0f%%, %.0f%%]：%d 个\n" % (lo, hi, len(conf)))

    print("=== 买点对比（持有到信号日第 N 日收盘，滑点 0.1%/边）===")
    for N in (5, 10, 20):
        show("第%d日 次日开盘买(全部)" % N, metrics(hold(sigs, 1, N)))
        show("第%d日 第三天买(确认)" % N, metrics(hold(conf, 2, N)))

    if args.stops:
        print("\n=== 止损止盈网格（第三天买，确认档，持有到第20日）===")
        print("  止损  止盈 |  胜率  均盈   均亏  盈亏比   均值    中位 | 止/盈/期")
        for s in (3, 5, 7, 10):
            for t in (5, 10, 15, 20):
                xs, why = stop_take(conf, 2, 20, s, t)
                m = metrics(xs)
                if not m:
                    continue
                print("  %3d%%  %3d%% | %4.0f%% %+5.2f %6.2f %6.2f %+7.2f %+7.2f | %3d/%3d/%3d"
                      % (s, t, m["wr"], m["aw"], m["al"], m["payoff"],
                         m["mean"], m["med"], why["stop"], why["target"], why["time"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
