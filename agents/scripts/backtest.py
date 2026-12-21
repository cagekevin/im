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
    python3 agents/scripts/backtest.py --ladder-cross  # 梯子收缩后上穿回测
    python3 agents/scripts/backtest.py --ema50-retest  # EMA50突破→回踩→再突破买入
    python3 agents/scripts/backtest.py --cd-triple     # 连续三次CD buy(100根内)未站上EMA50,第三次买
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
               # 改那边必须同步这里（技术分析师.md §5 写明口径）。
MIN_PRICE = 1.0
MAX_AMP = 1.0          # 当日振幅 >100% 排除
SIGNAL_PCT = 5.0       # 信号日涨幅下限
CLOSE_POS = 0.6        # 收盘位置上限

# --- cd-triple：连续三次 CD buy 落在 100 根内 + 其间从未站上 EMA50，第三次次日买 ---
CD_TRIPLE_WINDOW = 100  # 三次 CD buy 第一次→第三次跨度上限（用户："连续在100内k线内出现"）
CD_WARM = 150           # CD 预热（PLAN-01：CD 需 150 根预热；EMA50 需 50 根）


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


# --- ema50-retest：突破 EMA50 → 回踩 → 突破回踩日高点买入 ---
# 用户形态（2026-12-20 确认）：D1 收盘上穿 EMA50；D1~D2 之间从 EMA50 起涨够 X 个 ATR
# （滤掉横盘）；D2 包住 D1（high>D1.high 且 low<D1.low），low 回踩到 EMA50 附近；
# D3 最高价 > D2 最高价，盘中突破 D2.high 买入；全程 20 根内。
# ATR 用 Wilder 口径，本脚本内实现（L2 indicators 无 ATR，回测独立口径不写回 L2）。
EMA_N = 50
ATR_N = 14
RET_TOL = 0.02          # 回踩"EMA50 附近"：|D2.low-EMA50|/EMA50 <= 2%
PATTERN_WINDOW = 20     # D1→D2→D3 全程 20 根内
ATR_LEVELS = (1.0, 1.5, 2.0)


def atr_wilder(bars, n=ATR_N):
    """Wilder ATR：首值用前 n 根 TR 均值，之后递推。"""
    if len(bars) < n + 1:
        return []
    trs = []
    for i in range(1, len(bars)):
        tr = max(bars[i]["h"] - bars[i]["l"],
                 abs(bars[i]["h"] - bars[i - 1]["c"]),
                 abs(bars[i]["l"] - bars[i - 1]["c"]))
        trs.append(tr)
    out = [None] * len(bars)
    out[n] = sum(trs[:n]) / n
    for i in range(n + 1, len(bars)):
        out[i] = (out[i - 1] * (n - 1) + trs[i - 1]) / n
    return out


def ema50_retest_signals(doc, x_atr):
    """返回 [(symbol, bars, d2)]：d2=回踩日；买点在 d2+1 突破 d2.high。"""
    out = []
    for r in doc["rows"]:
        bars = build_bars(r["prices"])
        if len(bars) < EMA_N + ATR_N + PATTERN_WINDOW + 5:
            continue
        closes = [b["c"] for b in bars]
        ema = indicators.ema(closes, EMA_N)
        atr = atr_wilder(bars)
        for d1 in range(EMA_N, len(bars) - 3):
            b1 = bars[d1]
            if b1["o"] < MIN_PRICE or b1["h"] <= b1["l"]:
                continue
            if (b1["h"] - b1["l"]) / b1["l"] > MAX_AMP:
                continue
            if atr[d1] is None or atr[d1] <= 0:
                continue
            # D1：收盘上穿 EMA50（前一根在下方，当根在上方）
            if d1 == 0 or ema[d1 - 1] is None or closes[d1 - 1] > ema[d1 - 1]:
                continue
            if closes[d1] <= ema[d1]:
                continue
            # D2：D1 之后 1~PATTERN_WINDOW 根内，包住 D1 且 low 在 EMA50 附近
            d2_hit = None
            for d2 in range(d1 + 1, min(d1 + PATTERN_WINDOW, len(bars) - 2)):
                b2 = bars[d2]
                if b2["h"] <= b1["h"] or b2["l"] >= b1["l"]:
                    continue                       # 必须包住 D1
                if ema[d2] is None or ema[d2] <= 0:
                    continue
                if abs(b2["l"] - ema[d2]) / ema[d2] > RET_TOL:
                    continue                       # low 没回踩到 EMA50 附近
                # 高度过滤：D1 到 D2 之间最高价距 EMA50(D1) 涨够 X 个 ATR
                peak = max(bars[j]["h"] for j in range(d1, d2 + 1))
                if peak - ema[d1] < x_atr * atr[d1]:
                    continue
                d2_hit = d2
                break
            if d2_hit is None:
                continue
            # D3：最高价必须超过 D2 最高价（否则不触发买入）
            d3 = d2_hit + 1
            if bars[d3]["h"] <= bars[d2_hit]["h"]:
                continue
            out.append((r["symbol"], bars, d2_hit))
    return out


def hold_breakout(sigs, buy_off, N):
    """突破买：entry=max(D2.high, D3.open)×(1+滑点)，持有到第 N 日收盘。"""
    xs = []
    for _sym, bars, i in sigs:
        ib = i + buy_off
        if i + N >= len(bars) or ib >= len(bars):
            continue
        entry = max(bars[i]["h"], bars[ib]["o"]) * (1 + SLIP)
        ex = bars[i + N]["c"] * (1 - SLIP)
        xs.append((ex / entry - 1) * 100)
    return xs


def hold_breakout_exit(sigs, buy_off, N, mode):
    """突破买 + 退出条件。mode: hold / stop / ema20 / both。

    - stop：止损 = D2.low（回踩根低点），盘中跌破按 min(stop, open) 成交（跳空保守）。
    - ema20：收盘跌破 EMA20 → 次日开盘卖（收盘触发次日成交，符合项目纪律）。
    - both：先判止损（同日双触保守算止损），再判 EMA20。
    - 都没触发：持有到第 N 日收盘卖。
    """
    xs, why = [], Counter()
    ema_cache = {}
    for _sym, bars, i in sigs:
        ib = i + buy_off
        if i + N >= len(bars) or ib >= len(bars):
            continue
        entry = max(bars[i]["h"], bars[ib]["o"]) * (1 + SLIP)
        stop = bars[i]["l"]                      # D2.low = 回踩根低点
        key = id(bars)
        if key not in ema_cache:
            ema_cache[key] = indicators.ema([b["c"] for b in bars], 20)
        ema20 = ema_cache[key]
        ex, reason = None, "time"
        for j in range(ib, i + N + 1):
            if mode in ("stop", "both") and bars[j]["l"] <= stop:
                ex = min(stop, bars[j]["o"])     # 跳空低开按开盘价，不美化
                reason = "stop"
                break
            if (mode in ("ema20", "both") and j > ib and ema20[j] is not None
                    and bars[j]["c"] < ema20[j]):
                ex = bars[j + 1]["o"] if j + 1 < len(bars) else bars[j]["c"]
                reason = "ema20"
                break
        if ex is None:
            ex = bars[i + N]["c"]
        xs.append((ex * (1 - SLIP) / entry - 1) * 100)
        why[reason] += 1
    return xs, why


def hold_design(sigs, buy_off, N, stop_mode, confirm=False):
    """退出设计对比。stop_mode: hold / ema50 / atr15 / atr20。

    confirm=False：盘中破 D2.high 买，entry=max(D2.high, D3.open)。
    confirm=True ：要求 D3 收盘站上 D2.high（过滤假突破），D4 开盘买。
    ema50：收盘跌破 EMA50 → 次日开盘卖（形态失效位，收盘触发次日成交）。
    atr15/atr20：entry - k×ATR(14) 止损，盘中触及按 stop 成交、跳空按开盘。
    """
    xs, why = [], Counter()
    cache = {}
    for _sym, bars, i in sigs:
        if confirm and (i + 2 >= len(bars) or bars[i + 1]["c"] <= bars[i]["h"]):
            continue                                  # D3 收盘没站上 D2.high
        ib = i + buy_off
        if i + N >= len(bars) or ib >= len(bars):
            continue
        if confirm:
            entry = bars[ib]["o"] * (1 + SLIP)        # D4 开盘买
        else:
            entry = max(bars[i]["h"], bars[ib]["o"]) * (1 + SLIP)
        key = id(bars)
        if key not in cache:
            cache[key] = (indicators.ema([b["c"] for b in bars], 50), atr_wilder(bars))
        e50, atr = cache[key]
        stop = None
        if stop_mode == "atr15" and atr[i]:
            stop = entry - 1.5 * atr[i]
        elif stop_mode == "atr20" and atr[i]:
            stop = entry - 2.0 * atr[i]
        ex, reason = None, "time"
        for j in range(ib, i + N + 1):
            if stop and bars[j]["l"] <= stop:
                ex = min(stop, bars[j]["o"])
                reason = "stop"
                break
            if (stop_mode == "ema50" and j > ib and e50[j] is not None
                    and bars[j]["c"] < e50[j]):
                ex = bars[j + 1]["o"] if j + 1 < len(bars) else bars[j]["c"]
                reason = "ema50"
                break
        if ex is None:
            ex = bars[i + N]["c"]
        xs.append((ex * (1 - SLIP) / entry - 1) * 100)
        why[reason] += 1
    return xs, why


def cmd_exit_design():
    doc = load()
    print("数据 %s | as_of %s | 全市场 %d 只 | 非重叠样本" % (
        NAME, doc["as_of_date"], len(doc["rows"])))
    print("买点：盘中破D2.high / 确认=D3收盘站上D2.high后D4开盘买")
    print("止损：ema50=收盘破EMA50次日卖 | atr15/20=entry-k×ATR(14) | 持有到N日收盘\n")
    for x in ATR_LEVELS:
        sigs = nonoverlap(ema50_retest_signals(doc, x), PATTERN_WINDOW)
        print("=== X=%.1f×ATR：非重叠信号 %d 个 ===" % (x, len(sigs)))
        for confirm, buy_off, tag in ((False, 1, "盘中突破"), (True, 2, "收盘确认")):
            for N in (10, 20):
                print("  --- %s | 持有 %d 日 ---" % (tag, N))
                for mode, label in (("hold", "基准"), ("ema50", "破EMA50"),
                                    ("atr15", "1.5ATR"), ("atr20", "2.0ATR")):
                    xs, why = hold_design(sigs, buy_off, N, mode, confirm)
                    m = metrics(xs)
                    if not m:
                        print("    %-10s 无样本" % label)
                        continue
                    p = m["wr"] / 100.0
                    exp = p * m["aw"] - (1 - p) * m["al"]
                    print("    %-10s n=%5d 胜率%3.0f%% 均盈%+6.2f%% 均亏%6.2f%% 赔率%5.2f "
                          "期望%+6.2f%% 中位%+6.2f%% 截尾%+6.2f%% [止%d/EMA%d/期%d]"
                          % (label, m["n"], m["wr"], m["aw"], m["al"], m["payoff"],
                             exp, m["med"], trimmed_mean(xs),
                             why["stop"], why["ema50"], why["time"]))
                print()
    return 0


def cmd_exit_test():
    doc = load()
    print("数据 %s | as_of %s | 全市场 %d 只" % (NAME, doc["as_of_date"], len(doc["rows"])))
    print("退出对比：买点不变(D3突破D2.high) | stop=D2.low | EMA20收盘破→次日开盘卖 | 非重叠样本")
    print("基准=持有N日；stop=破D2低点止损；ema20=破EMA20卖；both=两者取先到(同日双触算止损)\n")
    for x in ATR_LEVELS:
        sigs = nonoverlap(ema50_retest_signals(doc, x), PATTERN_WINDOW)
        print("=== X=%.1f×ATR：非重叠信号 %d 个 ===" % (x, len(sigs)))
        for N in (5, 10, 20):
            print("  --- 持有窗口 %d 日 ---" % N)
            for mode, label in (("hold", "基准"), ("stop", "止损D2低"),
                                ("ema20", "破EMA20"), ("both", "两者结合")):
                xs, why = hold_breakout_exit(sigs, 1, N, mode)
                m = metrics(xs)
                if not m:
                    print("    %-10s 无样本" % label)
                    continue
                p = m["wr"] / 100.0
                exp = p * m["aw"] - (1 - p) * m["al"]
                print("    %-10s n=%5d 胜率%3.0f%% 均盈%+6.2f%% 均亏%6.2f%% 赔率%5.2f "
                      "期望%+6.2f%% 中位%+6.2f%% 截尾%+6.2f%% [止%d/EMA%d/期%d]"
                      % (label, m["n"], m["wr"], m["aw"], m["al"], m["payoff"],
                         exp, m["med"], trimmed_mean(xs),
                         why["stop"], why["ema20"], why["time"]))
            print()
    return 0


def nonoverlap(sigs, gap):
    """同一标的两次信号间隔 >= gap 根才留，避免同一段行情重复计数。"""
    seen, out = {}, []
    for sym, bars, i in sigs:
        if i - seen.get(sym, -10 ** 9) < gap:
            continue
        seen[sym] = i
        out.append((sym, bars, i))
    return out


def trimmed_mean(xs, frac=0.05):
    """去掉两端各 frac 后的均值；分布尾部厚，均值不可单独信。"""
    if not xs:
        return None
    s = sorted(xs)
    k = int(len(s) * frac)
    core = s[k:len(s) - k] if len(s) - 2 * k > 0 else s
    return statistics.mean(core)


def cmd_ema50_retest():
    doc = load()
    print("数据 %s | as_of %s | 全市场 %d 只" % (NAME, doc["as_of_date"], len(doc["rows"])))
    print("形态：D1 收盘上穿EMA50 → D1~D2 从EMA50起涨够X×ATR(14) → D2 包住D1且low距EMA50<=%.0f%%"
          % (RET_TOL * 100))
    print("      → D3 最高价>D2 最高价，盘中破 D2.high 买入（滑点%.1f%%/边）→ 持有N日收盘" % (SLIP * 100))
    print("      全程 D1→D3 在 %d 根内；排除收盘<%.0f美元、振幅>%.0f%%\n"
          % (PATTERN_WINDOW, MIN_PRICE, MAX_AMP * 100))
    for x in ATR_LEVELS:
        sigs = ema50_retest_signals(doc, x)
        nonov = nonoverlap(sigs, PATTERN_WINDOW)
        print("=== X=%.1f×ATR：信号 %d 个（非重叠间隔>=%d根后 %d 个）==="
              % (x, len(sigs), PATTERN_WINDOW, len(nonov)))
        for label, ss in (("全部", sigs), ("非重叠", nonov)):
            for N in (5, 10, 20):
                xs = hold_breakout(ss, 1, N)
                m = metrics(xs)
                if not m:
                    print("  %-8s %-4s 无样本" % ("第%d日" % N, label))
                    continue
                # 赔率口径：均盈/均亏、盈亏比(payoff)、期望=p*均盈-(1-p)*均亏。
                # 不用 metrics() 的 exp（那处胜率百分数与小数混算，单位不一致）。
                p = m["wr"] / 100.0
                exp = p * m["aw"] - (1 - p) * m["al"]
                print("  %-8s %-4s n=%5d 胜率%3.0f%% 均盈%+6.2f%% 均亏%6.2f%% "
                      "赔率%5.2f 期望%+6.2f%% 中位%+6.2f%% 截尾%+6.2f%%"
                      % ("第%d日" % N, label, m["n"], m["wr"], m["aw"], m["al"],
                         m["payoff"], exp, m["med"], trimmed_mean(xs)))
            print()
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


# --- cd-triple：连续三次 CD buy 落在 100 根内 + 其间从未站上 EMA50，第三次 signal 次日买 ---
# 用户形态（2026-12-21 确认）：连续三次 CD buy（相邻三次，无第四次插入）第一次到第三次
# 跨度 <=100 根；从第一次 signal 到第三次 signal 之间（含）收盘价从未站上 EMA50；
# 第三次 CD buy 次日开盘买，持有 N 日收盘卖。CD/EMA 公式复用 L2 indicators，不重写。
# "站上 EMA50" = 收盘价 > EMA50（盘中不算，项目纪律）。

def cd_triple_detail(doc):
    """返回 [(symbol, bars, b1, b2, b3, e50)]：全部三连信号（识别逻辑唯一入口）。

    条件：
      - 连续三次 CD buy：buys[k], buys[k+1], buys[k+2]（相邻三次，无第四次插入）
      - 跨度：b3 - b1 <= CD_TRIPLE_WINDOW
      - 未站上 EMA50：b1..b3 区间内每根 close <= ema50[idx]（收盘口径）
    基准/A/B/C 各组都从这份派生，只改过滤/买点/退出，不重写识别。
    """
    out = []
    for r in doc["rows"]:
        bars = build_bars(r["prices"])
        if len(bars) < CD_WARM + 25:
            continue
        closes = [b["c"] for b in bars]
        cd = indicators.cd_signals(closes, [b["h"] for b in bars], [b["l"] for b in bars])
        buys = [i for i, f in enumerate(cd["buy"]) if f]
        if len(buys) < 3:
            continue
        e50 = indicators.ema(closes, 50)
        for k in range(len(buys) - 2):
            b1, b2, b3 = buys[k], buys[k + 1], buys[k + 2]
            if b1 < CD_WARM:
                continue
            if b3 - b1 > CD_TRIPLE_WINDOW:
                continue
            # 其间从未站上 EMA50：区间 b1..b3 每根收盘 <= EMA50
            if any(closes[j] > e50[j] for j in range(b1, b3 + 1)):
                continue
            b = bars[b3]
            if b["o"] < MIN_PRICE or b["h"] <= b["l"]:
                continue
            if (b["h"] - b["l"]) / b["l"] > MAX_AMP:
                continue
            out.append((r["symbol"], bars, b1, b2, b3, e50))
    return out


def cd_triple_signals(doc):
    """基准：返回 [(symbol, bars, b3)]：b3=第三次 CD buy 日，买点在 b3+1 开盘。"""
    return [(sym, bars, b3) for sym, bars, b1, b2, b3, _e50 in cd_triple_detail(doc)]


def cmd_cd_triple():
    doc = load()
    sigs = cd_triple_signals(doc)
    nonov = nonoverlap(sigs, CD_TRIPLE_WINDOW)
    print("数据 %s | as_of %s | 全市场 %d 只" % (NAME, doc["as_of_date"], len(doc["rows"])))
    print("形态：连续三次 CD buy 落在 %d 根内 + b1..b3 收盘从未站上 EMA50 → 第三次次日开盘买"
          % CD_TRIPLE_WINDOW)
    print("      CD/EMA 复用 L2 indicators；预热 %d 根；滑点 %.1f%%/边；排除收盘<%.0f美元、振幅>%.0f%%"
          % (CD_WARM, SLIP * 100, MIN_PRICE, MAX_AMP * 100))
    print("三连信号 %d 个（非重叠间隔>=%d根后 %d 个）\n" % (len(sigs), CD_TRIPLE_WINDOW, len(nonov)))
    for label, ss in (("全部", sigs), ("非重叠", nonov)):
        for N in (5, 10, 20):
            xs = hold(ss, 1, N)
            m = metrics(xs)
            if not m:
                print("  %-8s %-4s 无样本" % ("第%d日" % N, label))
                continue
            p = m["wr"] / 100.0
            exp = p * m["aw"] - (1 - p) * m["al"]
            print("  %-8s %-4s n=%5d 胜率%3.0f%% 均盈%+6.2f%% 均亏%6.2f%% "
                  "赔率%5.2f 期望%+6.2f%% 中位%+6.2f%% 截尾%+6.2f%%"
                  % ("第%d日" % N, label, m["n"], m["wr"], m["aw"], m["al"],
                     m["payoff"], exp, m["med"], trimmed_mean(xs)))
        print()
    return 0


# --- cd-triple 优化对照：同一批三连信号，只改过滤/买点/退出，看能否把期望翻正 ---
def nonoverlap_detail(detail, gap):
    """同一标的两次三连信号 b3 间隔 >= gap 根才留。detail 元素 b3 在索引 4。"""
    seen, out = {}, []
    for d in detail:
        sym, b3 = d[0], d[4]
        if b3 - seen.get(sym, -10 ** 9) < gap:
            continue
        seen[sym] = b3
        out.append(d)
    return out


def cd_drop_signals(detail, min_drop):
    """A 组：第三次收盘距 250 日高点跌幅 >= |min_drop|（min_drop 为负百分比）。买点/退出同基准。"""
    out = []
    for sym, bars, b1, b2, b3, _e50 in detail:
        if b3 < 250:                      # 250 日高需要预热
            continue
        closes = [b["c"] for b in bars]
        dh = indicators.distance_from_high(closes[:b3 + 1], 250)
        if dh is None or dh > min_drop:   # dh 负数：跌幅不够深（更接近 0）则跳过
            continue
        out.append((sym, bars, b3))
    return out


def cd_above_e50_signals(detail, wait):
    """B 组：第三次后 wait 根内首次收盘站上 EMA50→返回 (sym,bars,j)，买点 j+1 开盘。"""
    out = []
    for sym, bars, b1, b2, b3, e50 in detail:
        closes = [b["c"] for b in bars]
        for j in range(b3 + 1, min(b3 + 1 + wait, len(bars))):
            if closes[j] > e50[j]:
                out.append((sym, bars, j))
                break
    return out


def cd_confirm_signals(detail):
    """C 组：第三次后次日确认（复用 price_action._is_confirm_bar）→ (sym,bars,b3)，买点 b3+2 开盘。"""
    import price_action as pa
    out, view_cache = [], {}
    for sym, bars, b1, b2, b3, _e50 in detail:
        key = id(bars)
        if key not in view_cache:
            # 回测 bars(o/h/l/c/vol) 适配成 owner 的字段形状；判定逻辑不重写
            view_cache[key] = [{"high": b["h"], "low": b["l"], "close": b["c"],
                                "open": b["o"], "volume": b["vol"]} for b in bars]
        if b3 + 1 < len(bars) and pa._is_confirm_bar(view_cache[key], b3 + 1):
            out.append((sym, bars, b3))
    return out


def hold_ema20_exit(sigs, buy_off, N):
    """买入→持有N日收盘卖；收盘破EMA20→次日开盘卖（收盘触发、次日成交，项目纪律）。"""
    xs, cache = [], {}
    for _sym, bars, i in sigs:
        ib = i + buy_off
        if i + N >= len(bars) or ib >= len(bars):
            continue
        entry = bars[ib]["o"] * (1 + SLIP)
        key = id(bars)
        if key not in cache:
            cache[key] = indicators.ema([b["c"] for b in bars], 20)
        e20 = cache[key]
        ex = None
        for j in range(ib, i + N + 1):
            if j > ib and e20[j] is not None and bars[j]["c"] < e20[j]:
                ex = bars[j + 1]["o"] if j + 1 < len(bars) else bars[j]["c"]
                break
        if ex is None:
            ex = bars[i + N]["c"]
        xs.append((ex * (1 - SLIP) / entry - 1) * 100)
    return xs


def _show_payoff(label, xs):
    m = metrics(xs)
    if not m:
        print("  %-26s 无样本" % label)
        return
    p = m["wr"] / 100.0
    exp = p * m["aw"] - (1 - p) * m["al"]
    print("  %-26s n=%5d 胜率%3.0f%% 均盈%+6.2f%% 均亏%6.2f%% 赔率%5.2f "
          "期望%+6.2f%% 中位%+6.2f%% 截尾%+6.2f%%"
          % (label, m["n"], m["wr"], m["aw"], m["al"], m["payoff"],
             exp, m["med"], trimmed_mean(xs)))


def cmd_cd_triple_opt():
    doc = load()
    detail = cd_triple_detail(doc)
    nonov = nonoverlap_detail(detail, CD_TRIPLE_WINDOW)
    print("数据 %s | as_of %s | 全市场 %d 只" % (NAME, doc["as_of_date"], len(doc["rows"])))
    print("三连信号 %d 个（非重叠间隔>=%d根后 %d 个）；下列各组均用非重叠样本，"
          "口径与基准一致（滑点%.1f%%/边）\n" % (len(detail), CD_TRIPLE_WINDOW, len(nonov), SLIP * 100))

    print("=== 基准：第三次次日开盘买，持有N日收盘卖 ===")
    base = [(s, b, b3) for s, b, b1, b2, b3, e in nonov]
    for N in (5, 10, 20):
        _show_payoff("基准 第%d日" % N, hold(base, 1, N))
    print()

    print("=== A 组：加深跌过滤（第三次收盘距250日高点跌幅>=X%），买点/退出同基准 ===")
    for drop in (-25, -50):
        aa = cd_drop_signals(nonov, drop)
        print("  -- 跌幅>=%d%%：%d 个 --" % (-drop, len(aa)))
        for N in (5, 10, 20):
            _show_payoff("A%d%% 第%d日" % (-drop, N), hold(aa, 1, N))
        print()

    print("=== B 组：第三次后 wait 根内首次收盘站上 EMA50 → 次日开盘买（等右侧确认）===")
    for wait in (10, 20):
        bb = cd_above_e50_signals(nonov, wait)
        print("  -- wait=%d 根：%d 个 --" % (wait, len(bb)))
        for N in (5, 10, 20):
            _show_payoff("B%d 第%d日" % (wait, N), hold(bb, 1, N))
        print()

    print("=== C 组：第三次后次日确认→第三日开盘买 + 退出对比 ===")
    cc = cd_confirm_signals(nonov)
    print("  -- 确认通过 %d 个 --" % len(cc))
    for N in (5, 10, 20):
        _show_payoff("C确认 持有%d日" % N, hold(cc, 2, N))
    for N in (5, 10, 20):
        _show_payoff("C确认+破EMA20 第%d日" % N, hold_ema20_exit(cc, 2, N))
    print()
    return 0


# --- cd-touch：CD1(EMA50下) → CD2 → 触碰EMA50 → CD3 → 次日买 ---
# 用户形态（2026-12-21 确认，精确时序）：三次连续 CD buy 落在 100 根内。
#   CD1：收盘在 EMA50 下方
#   CD2→CD3 之间：曾有一根 high > EMA50（盘中触碰即算"还有救"，不看收盘）
#   CD3：次日开盘买
# 触碰位置必须在 CD2 之后、CD3 之前，不是过去 100 根任意触碰。
def cd_touch_signals(doc, mode="high"):
    """返回 [(symbol, bars, b3)]：CD1(EMA50下)→CD2→穿越EMA50→CD3，买点在 b3+1 开盘。

    mode="high"：CD2 后 CD3 前曾盘中触碰 EMA50（high > EMA50，不看收盘）
    mode="close"：CD2 后 CD3 前曾收盘站上 EMA50（close > EMA50，即"突破"）
    """
    out = []
    for r in doc["rows"]:
        bars = build_bars(r["prices"])
        if len(bars) < CD_WARM + 25:
            continue
        closes = [b["c"] for b in bars]
        cd = indicators.cd_signals(closes, [b["h"] for b in bars], [b["l"] for b in bars])
        buys = [i for i, f in enumerate(cd["buy"]) if f]
        if len(buys) < 3:
            continue
        e50 = indicators.ema(closes, 50)
        for k in range(len(buys) - 2):
            b1, b2, b3 = buys[k], buys[k + 1], buys[k + 2]
            if b1 < CD_WARM:
                continue
            if b3 - b1 > CD_TRIPLE_WINDOW:
                continue
            # CD1 收盘在 EMA50 下方
            if closes[b1] >= e50[b1]:
                continue
            # CD2 之后、CD3 之前曾穿越 EMA50
            key = "h" if mode == "high" else "c"
            if not any(bars[j][key] > e50[j] for j in range(b2 + 1, b3)):
                continue
            b = bars[b3]
            if b["o"] < MIN_PRICE or b["h"] <= b["l"]:
                continue
            if (b["h"] - b["l"]) / b["l"] > MAX_AMP:
                continue
            out.append((r["symbol"], bars, b3))
    return out


def cmd_cd_touch():
    doc = load()
    print("数据 %s | as_of %s | 全市场 %d 只" % (NAME, doc["as_of_date"], len(doc["rows"])))
    print("形态：CD1 收盘在EMA50下 → CD2 → CD2后CD3前穿越EMA50 → CD3 次日开盘买")
    print("      三次 CD buy 落在 %d 根内；滑点 %.1f%%/边\n" % (CD_TRIPLE_WINDOW, SLIP * 100))
    for mode, label in (("high", "触碰 high>EMA50"), ("close", "突破 close>EMA50")):
        sigs = cd_touch_signals(doc, mode)
        nonov = nonoverlap(sigs, CD_TRIPLE_WINDOW)
        print("=== %s：信号 %d 个（非重叠间隔>=%d根后 %d 个）==="
              % (label, len(sigs), CD_TRIPLE_WINDOW, len(nonov)))
        for N in (5, 10, 20):
            _show_payoff("%s 非重叠 第%d日" % (label, N), hold(nonov, 1, N))
        print()
    return 0


# --- cd-fib-retrace：CD1(EMA50下)→CD2后突破EMA50→CD3回踩不破5ATR前低，CD3次日买 ---
# 用户形态（2026-12-21 确认）：三次连续 CD buy 落在 100 根内。
#   CD1：收盘在 EMA50 下
#   CD2 之后、CD3 之前：曾收盘站上 EMA50（突破 close > EMA50）
#   CD3：回踩低点不破最近一个已确认的 5ATR 低点 pivot（前低有客观来源，非拍脑袋）
#   买点：CD3 次日开盘
# 前低 = swing_pivots 里 direction=-1 且 confirm_i < b3 的最后一个 pivot 价位。
def cd_fib_retrace_signals(doc, support="hold", require_breakout=True):
    """返回 [(symbol, bars, b3)]。support: hold=不破前低 / break=跌破前低 / any=不看前低。
    require_breakout=False：去掉 CD1在EMA50下 + CD2后突破EMA50 两个条件，
    只留"三连 CD + 第三次不破5ATR前低"。
    """
    out = []
    for r in doc["rows"]:
        bars = build_bars(r["prices"])
        if len(bars) < CD_WARM + 25:
            continue
        closes = [b["c"] for b in bars]
        cd = indicators.cd_signals(closes, [b["h"] for b in bars], [b["l"] for b in bars])
        buys = [i for i, f in enumerate(cd["buy"]) if f]
        if len(buys) < 3:
            continue
        e50 = indicators.ema(closes, 50) if require_breakout else None
        pivots = indicators.swing_pivots([b["h"] for b in bars], [b["l"] for b in bars], closes)
        for k in range(len(buys) - 2):
            b1, b2, b3 = buys[k], buys[k + 1], buys[k + 2]
            if b1 < CD_WARM or b3 - b1 > CD_TRIPLE_WINDOW:
                continue
            if require_breakout:
                # CD1 收盘在 EMA50 下
                if closes[b1] >= e50[b1]:
                    continue
                # CD2 之后、CD3 之前曾收盘站上 EMA50（突破）
                if not any(closes[j] > e50[j] for j in range(b2 + 1, b3)):
                    continue
            # 最近一个已确认的 5ATR 低点 pivot（confirm_i < b3，无未来函数）
            prior = [(idx, price) for d, idx, price, ci in pivots
                     if d == -1 and ci < b3]
            if not prior:
                continue
            _idx, sup = prior[-1]
            low3 = bars[b3]["l"]
            if support == "hold" and low3 < sup:
                continue
            if support == "break" and low3 >= sup:
                continue
            b = bars[b3]
            if b["o"] < MIN_PRICE or b["h"] <= b["l"]:
                continue
            if (b["h"] - b["l"]) / b["l"] > MAX_AMP:
                continue
            out.append((r["symbol"], bars, b3))
    return out


def cmd_cd_fib_retrace():
    doc = load()
    print("数据 %s | as_of %s | 全市场 %d 只" % (NAME, doc["as_of_date"], len(doc["rows"])))
    print("形态：CD1 收盘在EMA50下 → CD2后CD3前收盘突破EMA50 → CD3回踩；买点 CD3 次日开盘")
    print("      前低 = 最近已确认的 5ATR 低点 pivot（swing_pivots，confirm_i<CD3）；滑点 %.1f%%/边\n"
          % (SLIP * 100))
    for support, label in (("hold", "不破5ATR前低"), ("break", "跌破5ATR前低"),
                           ("any", "不看前低(对照)")):
        sigs = cd_fib_retrace_signals(doc, support)
        nonov = nonoverlap(sigs, CD_TRIPLE_WINDOW)
        print("=== %s：信号 %d 个（非重叠 %d 个）===" % (label, len(sigs), len(nonov)))
        for N in (5, 10, 20):
            _show_payoff("%s 非重叠 第%d日" % (label, N), hold(nonov, 1, N))
        print()
    return 0


def cmd_cd3_support():
    doc = load()
    print("数据 %s | as_of %s | 全市场 %d 只" % (NAME, doc["as_of_date"], len(doc["rows"])))
    print("形态：三次连续 CD buy 落在 %d 根内，第三次 CD 低点 vs 5ATR 前低；次日开盘买" % CD_TRIPLE_WINDOW)
    print("      无 EMA50 突破条件；前低 = 最近已确认 5ATR 低点 pivot（confirm_i<CD3）；滑点 %.1f%%/边\n"
          % (SLIP * 100))
    for support, label in (("hold", "第三次不破前低"), ("break", "第三次跌破前低"),
                           ("any", "不看前低(对照)")):
        sigs = cd_fib_retrace_signals(doc, support, require_breakout=False)
        nonov = nonoverlap(sigs, CD_TRIPLE_WINDOW)
        print("=== %s：信号 %d 个（非重叠 %d 个）===" % (label, len(sigs), len(nonov)))
        for N in (5, 10, 20):
            _show_payoff("%s 非重叠 第%d日" % (label, N), hold(nonov, 1, N))
        print()
    return 0


# --- trend-pullback：日线上升趋势 + 小级别(30m/60m) CD buy 回调入场 ---
# 用户形态（2026-12-21）：日线低点抬高+高点抬高=上升趋势（大方向做多），
# 小级别回调出 CD buy = 跌势衰竭第一根，做小级别回调入场。顺大势逆小势。
# 数据：本地清单 kline（180 只，有幸存者偏差，非全市场冻结快照）。
# 日线趋势状态按 date 对齐到小级别每根 bar，用截至该日的数据算 pivot，无未来函数。
def trend_pullback_signals(level):
    """返回 [(symbol, bars, i)]：小级别 i 是 CD buy，且当日日线处上升趋势。

    level: "30m" / "60m"。日线趋势=最近两个已确认 5ATR 低点抬高。
    """
    import l2_in
    out = []
    symbols = l2_in.kline_symbols(level)
    for sym in symbols:
        ddoc = l2_in.kline_doc(sym, "daily")
        sdoc = l2_in.kline_doc(sym, level)
        if not ddoc or not sdoc:
            continue
        dbars, sbar = ddoc["bars"], sdoc["bars"]
        if len(dbars) < 60 or len(sbar) < CD_WARM + 5:
            continue
        # 日线：低点 pivot 序列，记录每个日线位置 "上一个已确认低点" 与 "上上个"
        dcloses = [b["close"] for b in dbars]
        piv = indicators.swing_pivots([b["high"] for b in dbars],
                                      [b["low"] for b in dbars], dcloses)
        low_piv = [(idx, price, ci) for d, idx, price, ci in piv if d == -1]
        # 日线 date -> index
        date2di = {b["date"]: j for j, b in enumerate(dbars)}
        # 每个日线位置：最近两个已确认低点是否抬高
        trend_at = {}
        for j in range(len(dbars)):
            conf = [(idx, price) for idx, price, ci in low_piv if ci <= j]
            if len(conf) < 2:
                trend_at[j] = False
                continue
            prev_low, cur_low = conf[-2][1], conf[-1][1]
            trend_at[j] = cur_low > prev_low
        # 小级别 CD buy
        sb = [b["close"] for b in sbar]
        cd = indicators.cd_signals(sb, [b["high"] for b in sbar], [b["low"] for b in sbar])
        for i in range(CD_WARM, len(sbar) - 1):
            if not cd["buy"][i]:
                continue
            di = date2di.get(sbar[i]["date"])
            if di is None or not trend_at.get(di, False):
                continue
            b = sbar[i]
            if b["close"] < MIN_PRICE or b["high"] <= b["low"]:
                continue
            out.append((sym, sbar, i))
    return out


# --- trend-pullback-weekly：周线上升趋势 + 日线 CD buy 回调入场 ---
# 用户形态（2026-12-21）：前面 trend-pullback 的映射里没测的一档——信号在日线、
# 过滤在周线（高一级）。周线低点抬高+高点抬高=上升趋势，日线回调出 CD buy=入场。
# 数据：本地清单 kline（179 只，幸存者偏差）。周线 date 是周一，日线对齐用
# "上一根已收盘周线"（date < 该日所在周周一）的趋势，无未来函数。
def weekly_trend_by_date(wbars):
    """返回 (week_start_date -> trend_up)：每根周线截至它是否已收盘，用最近两个已确认低点抬高。

    周线 bar date 是周一（weekday=0）。trend_at[date] = 该周线收盘后的趋势状态。
    日线对齐时取 date < 该日所在周周一的最后一根，即上一根已收盘周线。
    """
    wcloses = [b["close"] for b in wbars]
    piv = indicators.swing_pivots([b["high"] for b in wbars],
                                  [b["low"] for b in wbars], wcloses)
    low_piv = [(idx, price, ci) for d, idx, price, ci in piv if d == -1]
    trend_at = {}
    for j in range(len(wbars)):
        conf = [(idx, price) for idx, price, ci in low_piv if ci <= j]
        trend_at[wbars[j]["date"]] = (len(conf) >= 2 and conf[-1][1] > conf[-2][1])
    return trend_at


def trend_pullback_weekly_signals():
    """返回 [(symbol, bars, i)]：日线 i 是 CD buy，且上一根已收盘周线处上升趋势。"""
    import l2_in
    import datetime
    out = []
    for sym in l2_in.kline_symbols("daily"):
        ddoc = l2_in.kline_doc(sym, "daily")
        wdoc = l2_in.kline_doc(sym, "weekly")
        if not ddoc or not wdoc:
            continue
        dbars, wbars = ddoc["bars"], wdoc["bars"]
        if len(dbars) < CD_WARM + 5 or len(wbars) < 60:
            continue
        trend_at = weekly_trend_by_date(wbars)
        wdates = sorted(trend_at.keys())
        cl = [b["c" if "c" in b else "close"] for b in dbars]
        hi = [b["h" if "h" in b else "high"] for b in dbars]
        lo = [b["l" if "l" in b else "low"] for b in dbars]
        cd = indicators.cd_signals(cl, hi, lo)
        for i in range(CD_WARM, len(dbars) - 1):
            if not cd["buy"][i]:
                continue
            d = dbars[i]["date"]
            y, m, dd = int(str(d)[:4]), int(str(d)[4:6]), int(str(d)[6:8])
            mon = datetime.date(y, m, dd).weekday()
            this_mon = int((datetime.date(y, m, dd) - datetime.timedelta(days=mon)).strftime("%Y%m%d"))
            prior = [w for w in wdates if w < this_mon]
            if not prior or not trend_at.get(prior[-1], False):
                continue
            b = dbars[i]
            c = b["c" if "c" in b else "close"]
            if c < MIN_PRICE or b["h" if "h" in b else "high"] <= b["l" if "l" in b else "low"]:
                continue
            out.append((sym, dbars, i))
    return out


def _trend_pullback_check(level, N, sigs, label):
    """趋势回调的 alpha/beta 对照：策略 vs 当日市场基准 + 收益集中度。
    level: 信号周期("30m"/"daily")；N: 持有根数；sigs: 信号列表；label: 打印标签。"""
    import l2_in
    from collections import defaultdict

    strat = []  # (buy_date, ret)
    for _sym, bars, i in sigs:
        ib = i + 1
        if i + N >= len(bars) or ib >= len(bars):
            continue
        entry = bars[ib]["open"] * (1 + SLIP)
        ex = bars[i + N]["close"] * (1 - SLIP)
        ret = (ex / entry - 1) * 100
        strat.append((bars[ib]["date"], ret))

    # 当日市场基准：每个交易日，清单所有票所有该周期 bar 的"次日开盘买持有N根"平均
    bench = defaultdict(list)
    for sym in l2_in.kline_symbols(level):
        doc = l2_in.kline_doc(sym, level)
        if not doc:
            continue
        bars = doc["bars"]
        for j in range(1, len(bars) - N):
            ib = j + 1
            if ib >= len(bars) or j + N >= len(bars):
                continue
            entry = bars[ib]["open"] * (1 + SLIP)
            ex = bars[j + N]["close"] * (1 - SLIP)
            bench[bars[j]["date"]].append((ex / entry - 1) * 100)
    bench_mean = {d: statistics.mean(v) for d, v in bench.items() if v}

    print("数据：本地清单 kline（有幸存者偏差）；%s 信号 %d 个" % (label, len(sigs)))
    print("策略：次日开盘买，持有 %d 根；基准：同日全清单所有%s bar同口径平均（当日市场beta）\n" % (N, level))

    # 1) 策略 vs 基准
    paired = [(d, r, bench_mean.get(d)) for d, r in strat if bench_mean.get(d) is not None]
    sr = [r for _d, r, _b in paired]
    br = [b for _d, _r, b in paired]
    alpha = [r - b for _d, r, b in paired]
    def line(label, xs):
        if not xs:
            print("  %-18s 无样本" % label)
            return
        print("  %-18s n=%4d 均值%+7.2f%% 中位%+7.2f%% 胜率%3.0f%%"
              % (label, len(xs), statistics.mean(xs), statistics.median(xs),
                 100.0 * sum(1 for x in xs if x > 0) / len(xs)))
    line("策略", sr)
    line("当日市场基准", br)
    line("超额(策略-基准)", alpha)
    print()

    # 2) 收益集中度：按日期分组，看多少天的贡献占了大头
    by_date = defaultdict(list)
    for d, r in strat:
        by_date[d].append(r)
    day_sum = sorted(((d, statistics.mean(rs), len(rs)) for d, rs in by_date.items()),
                     key=lambda x: x[1], reverse=True)
    total = sum(r for _d, r in strat)
    n_days = len(day_sum)
    top3 = sum(r * n for _d, r, n in day_sum[:3])
    top20pct = max(1, int(n_days * 0.2))
    top20 = sum(r * n for _d, r, n in day_sum[:top20pct])
    print("收益集中度：%d 个信号分布在 %d 个交易日" % (len(strat), n_days))
    print("  总收益(简单加总) %+.1f%%；贡献最高的3天占 %.0f%%；最高的20%%天占 %.0f%%"
          % (total, 100.0 * top3 / total if total else 0,
             100.0 * top20 / total if total else 0))
    print("\n  全部交易日（日期 / 当日平均收益 / 信号数）：")
    for d, r, n in day_sum:
        print("    %s  %+6.2f%%  %3d个" % (d, r, n))
    return 0


def cmd_trend_pullback_check():
    return _trend_pullback_check("30m", 16, trend_pullback_signals("30m"),
                                 "30m 日线趋势+CD buy")


def cmd_trend_pullback_weekly_check():
    return _trend_pullback_check("daily", 10, trend_pullback_weekly_signals(),
                                 "日线 周线趋势+CD buy")


def cmd_trend_pullback_weekly():
    import l2_in
    print("数据：本地清单 kline（有幸存者偏差，非全市场）；周线上升趋势 + 日线 CD buy 次日开盘买")
    print("      周线趋势=最近两个已确认5ATR低点抬高；周线date是周一，对齐用上一根已收盘周线（无未来函数）")
    sigs = trend_pullback_weekly_signals()
    nonov = nonoverlap(sigs, 20)
    print("\n=== 日线：信号 %d 个（非重叠间隔>=20根后 %d 个）===\n" % (len(sigs), len(nonov)))
    for N in (5, 10, 20):
        _show_payoff("日线 非重叠 持有%d日" % N, hold_small(nonov, 1, N))
    return 0


def hold_small(sigs, buy_off, N):
    """小级别 bars 买入→持有 N 根收盘卖（本地 kline 字段 close/open）。"""
    xs = []
    for _sym, bars, i in sigs:
        ib = i + buy_off
        if i + N >= len(bars) or ib >= len(bars):
            continue
        entry = bars[ib]["open"] * (1 + SLIP)
        ex = bars[i + N]["close"] * (1 - SLIP)
        xs.append((ex / entry - 1) * 100)
    return xs


def cmd_trend_pullback():
    import l2_in
    print("数据：本地清单 kline（有幸存者偏差，非全市场）；日线上升趋势 + 小级别 CD buy 次日开盘买")
    for level, horizons in (("30m", (8, 16, 32)), ("60m", (5, 10, 20))):
        sigs = trend_pullback_signals(level)
        nonov = nonoverlap(sigs, horizons[-1])   # 同标的间隔 >= 最长持有，避免重叠
        print("\n=== %s：信号 %d 个（非重叠 %d 个）===" % (level, len(sigs), len(nonov)))
        for N in horizons:
            _show_payoff("%s 非重叠 持有%d根" % (level, N), hold_small(nonov, 1, N))
    return 0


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
    ap.add_argument("--ema50-retest", action="store_true",
                    help="EMA50突破→回踩→突破回踩日高点买入（全市场冻结快照）")
    ap.add_argument("--cd-triple", action="store_true",
                    help="连续三次CD buy落在100根内且其间未站上EMA50，第三次次日买")
    ap.add_argument("--cd-triple-opt", action="store_true",
                    help="cd-triple 优化对照：跌深过滤/站上EMA50买/确认+退出")
    ap.add_argument("--cd-touch", action="store_true",
                    help="CD1(EMA50下)→CD2→触碰EMA50→CD3 次日买")
    ap.add_argument("--cd-fib-retrace", action="store_true",
                    help="CD1→突破EMA50→CD3回踩不破5ATR前低，次日买（含跌破/不看前低对照）")
    ap.add_argument("--cd3-support", action="store_true",
                    help="三连CD，第三次CD低点 vs 5ATR前低，次日买（无EMA50条件）")
    ap.add_argument("--trend-pullback", action="store_true",
                    help="日线上升趋势(5ATR低点抬高)+小级别30m/60m CD buy回调入场（本地清单，有幸存者偏差）")
    ap.add_argument("--trend-pullback-weekly", action="store_true",
                    help="周线上升趋势(5ATR低点抬高)+日线 CD buy回调入场（本地清单，有幸存者偏差）")
    ap.add_argument("--trend-pullback-check", action="store_true",
                    help="30m趋势回调的alpha/beta对照：vs当日市场基准 + 收益集中度")
    ap.add_argument("--trend-pullback-weekly-check", action="store_true",
                    help="日线趋势回调(周线过滤)的alpha/beta对照 + 收益集中度")
    ap.add_argument("--exit-test", action="store_true",
                    help="同形态下比较退出条件：止损D2低/破EMA20/两者结合")
    ap.add_argument("--exit-design", action="store_true",
                    help="退出设计对比：EMA50止损/ATR倍数止损/收盘确认买点")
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

    if args.ema50_retest:
        return cmd_ema50_retest()

    if args.cd_triple:
        return cmd_cd_triple()

    if args.cd_triple_opt:
        return cmd_cd_triple_opt()

    if args.cd_touch:
        return cmd_cd_touch()

    if args.cd_fib_retrace:
        return cmd_cd_fib_retrace()

    if args.cd3_support:
        return cmd_cd3_support()

    if args.trend_pullback:
        return cmd_trend_pullback()

    if args.trend_pullback_weekly:
        return cmd_trend_pullback_weekly()

    if args.trend_pullback_check:
        return cmd_trend_pullback_check()

    if args.trend_pullback_weekly_check:
        return cmd_trend_pullback_weekly_check()

    if args.exit_test:
        return cmd_exit_test()

    if args.exit_design:
        return cmd_exit_design()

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
