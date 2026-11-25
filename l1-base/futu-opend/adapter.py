"""OpenD 实时快照 → L1 统一 8 字段 JSON Lines。只抓数转换，不判断。

职责：OpenD 抓实时（快照/盘口/逐笔）；REST 只抓 K线。
用法：
  python adapter.py              # 输出统一快照到 stdout
  python snapshot.py             # 保留原表格输出（人看用）

字段名映射：富途 last_price/prev_close_price/... → 统一 field。
标准字段集里富途快照不提供的（open/high/low/change/change_pct）写 null 缺口。
"""
import json
import sys
from futu_common import connect, check_login, load_symbols
from futu import RET_OK

FIELDS = ["symbol", "name", "value", "unit", "ts", "source", "field", "raw"]
# 富途列 → (统一field, unit)；快照实际提供的
FIELD_MAP = {
    "last_price": ("last_price", "USD"),
    "prev_close_price": ("prev_close", "USD"),
    "volume": ("volume", "股"),
    "turnover": ("turnover", "USD"),
}
# 标准字段集里快照不提供的，补 null 缺口
MISSING_FIELDS = ["open", "high", "low", "change", "change_pct"]


def _num(v):
    try:
        f = float(v)
        return int(f) if f.is_integer() else round(f, 2)
    except (ValueError, TypeError):
        return None


def emit(symbol, name, value, unit, ts, field, raw):
    rec = {"symbol": symbol, "name": name, "value": value, "unit": unit,
           "ts": ts, "source": "futu_opend", "field": field, "raw": raw}
    print(json.dumps({k: rec.get(k) for k in FIELDS}, ensure_ascii=False))


def gap(symbol, name, field, reason):
    emit(symbol, name, None, "", "", field, "ERROR: " + str(reason))


def snapshot():
    symbols = load_symbols("实时快照标的")
    ctx = connect()
    try:
        qot, _, _ = check_login(ctx)
        if not qot:
            for s in symbols:
                gap(s, s, "last_price", "行情未登录")
            print("[OpenD适配] 行情未登录", file=sys.stderr)
            return
        ret, data = ctx.get_market_snapshot(symbols)
        if ret != RET_OK:
            for s in symbols:
                gap(s, s, "last_price", data)
            print("[OpenD适配] 快照失败:", data, file=sys.stderr)
            return
        for _, row in data.iterrows():
            code = row.get("code", "")
            name = row.get("name", "")
            ut = str(row.get("update_time", ""))
            ts = ut[:10] if len(ut) >= 10 else ""
            for col, (field, unit) in FIELD_MAP.items():
                if col in data.columns:
                    raw = row.get(col)
                    emit(code, name, _num(raw), unit, ts, field, raw)
            for field in MISSING_FIELDS:
                gap(code, name, field, "该源快照不提供")
    finally:
        ctx.close()


if __name__ == "__main__":
    snapshot()
