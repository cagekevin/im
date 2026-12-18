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


def main(argv=None):
    ap = argparse.ArgumentParser(description="全市场日线回测（固定数据固定口径）")
    ap.add_argument("--fetch", action="store_true", help="下载并校验固定数据")
    ap.add_argument("--confirm", nargs=2, type=float, metavar=("LO", "HI"),
                    help="次日确认涨幅区间，默认 0 2（微涨确认）")
    ap.add_argument("--stops", action="store_true", help="跑止损止盈网格")
    args = ap.parse_args(argv)

    if args.fetch:
        return fetch()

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
