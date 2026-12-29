"""Yahoo 数据源适配器：抓 chart API → 转成统一 8 字段 JSON Lines。只抓数不判断。

用法：
  python yahoo.py quote     # 最新收盘（默认）
  python yahoo.py kline     # 历史日K线收盘序列
"""
import sys
import json
import urllib.request
from source_records import load_mapping, record, gap, emit, load_required_fields

CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{sym}?interval=1d&range={rng}"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"}
import datetime


def fetch_chart(sym, rng="1y"):
    req = urllib.request.Request(CHART_URL.format(sym=sym, rng=rng), headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        js = json.loads(r.read().decode("utf-8"))
    res = js["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    closes = q["close"]
    timestamps = res["timestamp"]
    rows = []
    for ts, c in zip(timestamps, closes):
        if c is None:
            continue
        date = datetime.datetime.utcfromtimestamp(ts).strftime("%Y-%m-%d")
        rows.append((date, c))
    return rows


def quote():
    required = load_required_fields("quote")  # 标准字段集，从配置读
    for uni, meta in load_mapping().items():
        try:
            rows = fetch_chart(meta["yahoo"], rng="5d")
            if not rows:
                for f in required:
                    emit(gap(uni, meta["name"], "yahoo_chart", f, "无数据"))
                continue
            ts, close = rows[-1]
            for f in required:
                if f == "last_price":
                    emit(record(uni, meta["name"], round(close, 2), "USD", ts, "yahoo_chart", "last_price", close))
                else:
                    emit(gap(uni, meta["name"], "yahoo_chart", f, "该源不提供"))
        except Exception as e:
            for f in required:
                emit(gap(uni, meta["name"], "yahoo_chart", f, e))

def kline():
    for uni, meta in load_mapping().items():
        try:
            rows = fetch_chart(meta["yahoo"], rng="1y")
            for ts, close in rows:
                emit(record(uni, meta["name"], round(close, 2), "USD", ts, "yahoo_chart", "close", close))
        except Exception as e:
            emit(gap(uni, meta["name"], "yahoo_chart", "last_price", e))


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "quote"
    if mode == "quote":
        quote()
    elif mode == "kline":
        kline()
    else:
        print("用法: python yahoo.py quote|kline")
