"""富途 REST 产物 → L1 统一 8 字段 JSON Lines 适配层。只转换，不判断。

REST 脚本(kline.mjs/fundamentals.mjs)先把富途数据落盘成富 JSON，
本适配器读那些 JSON，转成我们的统一记录格式，供 L1 统一入口输出。

用法：
  python adapter.py kline   # 读 l1-base/data/kline/<period>/*.json → OHLC 记录

职责：REST 通道只抓 K线；其他（实时/基本面/板块/自选股）归 OpenD 通道。

产物不存在（凭据没配/没跑过 REST 脚本）→ 输出缺口说明，不造假。
"""
import sys
import os
import json

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")  # futu-rest/.. = l1-base/；K线归位到 l1-base/data/（2026-12-05）
FIELDS = ["symbol", "name", "value", "unit", "ts", "source", "field", "raw"]


def _number(v):
    """字符串转数值，失败原样返回。朴素转换，不用正则。"""
    if v is None:
        return None
    try:
        f = float(v)
        return int(f) if f.is_integer() else round(f, 2)
    except (ValueError, TypeError):
        return v


def _norm_ts(ts):
    """REST 的 date 是 YYYYMMDD 整数，转成 YYYY-MM-DD 字符串。朴素处理不用正则。"""
    if ts is None:
        return ""
    s = str(ts).strip()
    if len(s) == 8 and s.isdigit():
        return s[:4] + "-" + s[4:6] + "-" + s[6:8]
    return s


def emit(symbol, name, value, unit, ts, source, field, raw):
    rec = {"symbol": symbol, "name": name, "value": _number(value), "unit": unit,
           "ts": _norm_ts(ts), "source": source, "field": field, "raw": raw}
    print(json.dumps({k: rec.get(k) for k in FIELDS}, ensure_ascii=False))


def gap(symbol, name, source, field, reason):
    emit(symbol, name, None, "", "", source, field, "ERROR: " + str(reason))


def find_json_files(subdir):
    """找产物 json。kline 在 l1-base/data/kline/<period>/ 子目录下，fundamentals 直接在 data/fundamentals/。"""
    base = os.path.join(DATA, subdir)
    if not os.path.isdir(base):
        return []
    found = []
    for entry in os.listdir(base):
        full = os.path.join(base, entry)
        if os.path.isdir(full):  # kline 的 period 子目录
            for f in os.listdir(full):
                if f.endswith(".json") and not f.startswith("_"):
                    found.append(os.path.join(entry, f))
        elif entry.endswith(".json") and not entry.startswith("_"):
            found.append(entry)
    return found


def kline():
    files = find_json_files("kline")
    if not files:
        print("[REST适配] 无 K线产物（凭据未配或脚本未跑）", file=sys.stderr)
        return
    for fn in sorted(files):
        obj = json.load(open(os.path.join(DATA, "kline", fn), encoding="utf-8"))
        sym, name = obj.get("symbol", ""), obj.get("name", "")
        for bar in obj.get("bars", []):
            ts = bar.get("date") or bar.get("time_key") or ""
            # OHLC 各一条记录：梯子要用 high/low（EMA(High,24) / EMA(Low,23)），
            # 只存 close 会让上下沿重合，算出来的梯子带宽为零。
            for field in ("open", "high", "low", "close"):
                v = bar.get(field)
                if v is not None:
                    emit(sym, name, v, "USD", ts, "futu_rest", field, v)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "kline"
    if mode == "kline":
        kline()
    else:
        print("用法: python adapter.py kline（REST 只抓 K线，其他归 OpenD）")
