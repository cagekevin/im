"""腾讯数据源适配器：抓数据 → 转成统一 8 字段 JSON Lines。只抓数不判断。

用法：
  python tencent.py realtime     # 实时行情
  python tencent.py kline        # 历史日K线
"""
import sys
import urllib.request
from source_records import load_mapping, load_tencent_fields, record, gap, emit, load_required_fields

REALTIME_URL = "https://qt.gtimg.cn/q={sym}"
KLINE_URL = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param={sym},day,,,60,qfq"


def fetch_text(url, encoding="utf-8"):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode(encoding, "ignore")


def realtime():
    mapping = load_mapping()
    fields = load_tencent_fields()
    syms = [(u, v) for u, v in mapping.items()]
    query = ",".join(v["tencent"] for _, v in syms)
    try:
        text = fetch_text(REALTIME_URL.format(sym=query), encoding="gbk")
    except Exception as e:
        for u, v in syms:
            emit(gap(u, v["name"], "tencent_realtime", "last_price", e))
        return

    lines = [x for x in text.split(";") if '="' in x]
    for (uni, meta), line in zip(syms, lines):
        parts = line.split('="')[-1].split('"')[0].split("~")
        ts_raw = parts[fields["ts"][0]] if len(parts) > fields["ts"][0] else ""
        ts = ts_raw.split(" ")[0] if ts_raw else ""
        for field in load_required_fields("quote"):  # 标准字段集，从配置读
            if field not in fields:
                emit(gap(uni, meta["name"], "tencent_realtime", field, "该源不提供"))
                continue
            idx, unit = fields[field]
            if len(parts) > idx and parts[idx] != "":
                emit(record(uni, meta["name"], round(float(parts[idx]), 2) if field not in ("volume",) else parts[idx], unit, ts, "tencent_realtime", field, parts[idx]))
            else:
                emit(gap(uni, meta["name"], "tencent_realtime", field, "字段缺失"))


def kline():
    mapping = load_mapping()
    for uni, meta in mapping.items():
        try:
            import json
            text = fetch_text(KLINE_URL.format(sym=meta["tencent"]))
            js = json.loads(text)
            days = js["data"][meta["tencent"]]["day"]
            for row in days:
                ts, op, close, high, low, vol = row[0], row[1], row[2], row[3], row[4], row[5]
                emit(record(uni, meta["name"], close, "USD", ts, "tencent_kline", "close", close))
        except Exception as e:
            emit(gap(uni, meta["name"], "tencent_kline", "close", e))


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "realtime"
    if mode == "realtime":
        realtime()
    elif mode == "kline":
        kline()
    else:
        print("用法: python tencent.py realtime|kline")
