"""OpenD 行情适配器：quote 批量快照，kline 常驻订阅（stdin/stdout JSON Lines）。

L3 发送 {"pairs": [[symbol, period], ...]}；period=quote 表示 QUOTE。
仅负责连接、订阅、近期 seed、推送和字段转换，不读业务配置、不落盘。
"""
import argparse
import datetime
import json
import queue
import threading
import time
import sys
from zoneinfo import ZoneInfo

ET_TZ = ZoneInfo("America/New_York")

from futu_common import connect, check_login
from futu import RET_OK, KLType, SubType, AuType, Session, CurKlineHandlerBase, StockQuoteHandlerBase

BARS_MAX = 370        # 最终保留多少根（跟 REST 同口径，给 EMA(89) 预热）
SEED_BARS = 60  # 2027-01-02 实机：请求 370 仅返回最近 60 根；正式历史在 L2 预热

# 周期名 → 富途分钟数。由名字推导，不手写名单（跟 futu-rest/lib/periods.mjs 同一口径）。
_MINUTES = {
    "1m": 1, "3m": 3, "5m": 5, "10m": 10, "15m": 15,
    "30m": 30, "60m": 60, "120m": 120, "180m": 180, "240m": 240,
    "2h": 120, "3h": 180, "4h": 240,
    "daily": 24 * 60, "weekly": 7 * 24 * 60, "monthly": 30 * 24 * 60,
}

# 分钟数 → SDK 的 KLType/SubType 常量名。由分钟数推导，不手写每个周期一行。
_KL_BY_MINUTES = {
    1: "K_1M", 3: "K_3M", 5: "K_5M", 10: "K_10M", 15: "K_15M",
    30: "K_30M", 60: "K_60M", 120: "K_120M", 180: "K_180M", 240: "K_240M",
}
_KL_BY_PERIOD = {
    "daily": "K_DAY", "weekly": "K_WEEK", "monthly": "K_MON",
}


def _log(msg):
    print("[OpenD适配] " + str(msg), file=sys.stderr)


def _resolve(name):
    """周期名 → KLType；不认识就报错，不静默。"""
    minutes = _MINUTES.get(name)
    if minutes is None:
        raise ValueError("未知周期 %r" % (name,))
    const = _KL_BY_PERIOD.get(name) or _KL_BY_MINUTES.get(minutes)
    if const is None:
        raise ValueError("SDK 不支持周期 %r" % (name,))
    return getattr(KLType, const)


def _to_utc_ms(value):
    """OpenD 的 time_key（美东本地时间字符串）→ UTC 毫秒整数，跟 REST 富 JSON 同形。"""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return int(value)
    text = str(value).strip()
    if not text:
        return None
    if text.endswith("Z") or "+" in text[10:] or "-" in text[10:]:
        dt = datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))
    else:
        dt = datetime.datetime.fromisoformat(text).replace(tzinfo=ET_TZ)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ET_TZ)
    return int(dt.timestamp() * 1000)


def _bars(data):
    """SDK DataFrame → bars list（字段名/形状跟 kline 富 JSON 一致）。缺的字段不写。"""
    out = []
    if data is None or len(data) == 0:
        return out
    cols = set(data.columns)
    for i in range(len(data)):
        row = data.iloc[i]
        bar = {}
        for src, dst in (("time_key", "time_key"), ("date", "date"),
                         ("open", "open"), ("high", "high"), ("low", "low"),
                         ("close", "close"), ("volume", "volume"), ("turnover", "turnover")):
            if src not in cols:
                continue
            v = row.get(src)
            # pandas NaN 不能 json.dumps，按缺口处理（不写该字段）
            if v is None or (isinstance(v, float) and v != v):
                continue
            v = v.item() if hasattr(v, "item") else v
            if src == "time_key":
                v = _to_utc_ms(v)
            if v is not None:
                bar[dst] = v
        if bar.get("time_key") is not None:
            out.append(bar)
    return out


def _emit(symbol, period, bars, kind):
    rec = {
        "type": kind,
        "symbol": symbol,
        "period": period,
        "fetched_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "source": "futu_opend",
        "bars": bars,
    }
    print(json.dumps(rec, ensure_ascii=False, default=str), flush=True)


def _num(v):
    """pandas/numpy 数值 → float；None / NaN → None。"""
    if v is None:
        return None
    if isinstance(v, float) and v != v:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _et_iso(value):
    """快照 update_time（美东 'YYYY-MM-DD HH:MM:SS'）→ 带偏移 ISO8601。"""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        dt = datetime.datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ET_TZ)
    return dt.isoformat()


def _emit_quote(symbol, price, prev_close, update_time, source="futu_snapshot"):
    """快照一行。prev_close 只在这里算 chgPct，不输出（谁都不用昨收）。"""
    if price is None or prev_close is None or prev_close <= 0:
        return
    as_of = _et_iso(update_time)
    if as_of is None:
        return
    print(json.dumps({
        "symbol": symbol,
        "price": round(price, 4),
        "chgPct": round((price - prev_close) / prev_close * 100, 4),
        "asOf": as_of,
        "source": source,
    }, ensure_ascii=False), flush=True)


def _run_quote(symbols):
    """quote 模式：批量拉实时快照。无需订阅、不占历史 K 线额度。
    单次最多 400 个代码；当前清单 ~172，一批拉完，不分批。"""
    ctx = connect()
    try:
        qot, _, _ = check_login(ctx)
        if not qot:
            _log("行情未登录，跳过")
            return
        ret, data = ctx.get_market_snapshot(symbols)
        if ret != RET_OK:
            _log("快照失败: %s" % data)
            return
        cols = set(getattr(data, "columns", []))
        need = {"code", "last_price", "prev_close_price", "update_time"}
        if not need.issubset(cols):
            _log("快照缺字段: %s" % sorted(need - cols))
            return
        for i in range(len(data)):
            row = data.iloc[i]
            _emit_quote(str(row.get("code")), _num(row.get("last_price")),
                        _num(row.get("prev_close_price")), row.get("update_time"))
    finally:
        ctx.close()


def _load_list(path):
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    out = []
    for item in doc.get("symbols") or []:
        if isinstance(item, str):
            out.append(item)
        elif isinstance(item, dict) and item.get("code"):
            out.append(item["code"])
    return out


def _event(kind, **fields):
    print(json.dumps({"type": kind, **fields}, ensure_ascii=False, default=str), flush=True)


def _subscription_type(period):
    return SubType.QUOTE if period == "quote" else _resolve(period)


def _run_subscriptions():
    """Single SDK owner. Callbacks only enqueue; application supplies the desired pairs."""
    commands = queue.Queue()
    pushes = queue.Queue()

    def read_commands():
        for line in sys.stdin:
            try:
                commands.put(json.loads(line))
            except ValueError as exc:
                _log(exc)
        commands.put({"stop": True})

    class KHandler(CurKlineHandlerBase):
        def on_recv_rsp(self, rsp_pb):
            ret, data = super().on_recv_rsp(rsp_pb)
            if ret == RET_OK:
                pushes.put(("bars", data))
            return ret, data

    class QHandler(StockQuoteHandlerBase):
        def on_recv_rsp(self, rsp_pb):
            ret, data = super().on_recv_rsp(rsp_pb)
            if ret == RET_OK:
                pushes.put(("quote", data))
            return ret, data

    ctx = connect()
    # One SDK subscription for a code/type even where two internal period names alias.
    desired = set()
    held = {}  # (code, subtype) -> monotonic time
    seeded = set()  # (code, period)
    retry_at = {}
    try:
        qot, _, _ = check_login(ctx)
        if not qot:
            raise RuntimeError("行情未登录")
        ctx.set_handler(KHandler())
        ctx.set_handler(QHandler())
        conn_id = ctx.get_sync_conn_id()
        threading.Thread(target=read_commands, daemon=True).start()
        _event("ready")
        last_health = 0
        while True:
            try:
                command = commands.get(timeout=0.1)
            except queue.Empty:
                command = None
            if command is not None:
                if command.get("stop"):
                    break
                next_pairs = set()
                for code, period in command.get("pairs", []):
                    try:
                        _subscription_type(period)
                        next_pairs.add((code, period))
                    except (ValueError, AttributeError) as exc:
                        _event("status", symbol=code, period=period, state="error", reason=str(exc))
                seeded.intersection_update(next_pairs)
                desired = next_pairs
            now = time.monotonic()
            if now - last_health >= 10:
                qot, _, _ = check_login(ctx)
                if not qot or ctx.get_sync_conn_id() != conn_id:
                    raise RuntimeError("OpenD 连接变化，需要重新订阅")
                last_health = now
            by_type = {}
            for code, period in sorted(desired):
                by_type.setdefault((code, _subscription_type(period)), []).append(period)
            # Release only our no-longer-needed subscriptions after minimum holding time.
            for pair in list(held):
                if pair not in by_type and now - held[pair] >= 61:
                    code, subtype = pair
                    ret, data = ctx.unsubscribe([code], [subtype])
                    if ret == RET_OK:
                        held.pop(pair)
                    else:
                        _log("unsubscribe %s: %s" % (pair, data))
                        held[pair] = now - 51  # retry after 10s
            new = [pair for pair in by_type if pair not in held and now >= retry_at.get(pair, 0)]
            if new:
                ret, quota = ctx.query_subscription(is_all_conn=True)
                _event("capacity", used=quota.get("total_used"), remain=quota.get("remain")) if ret == RET_OK else _log(quota)
                # Batch by type. If a group fails, try individual pairs so healthy ones survive.
                groups = {}
                for code, subtype in new:
                    groups.setdefault(subtype, []).append(code)
                for subtype, codes in groups.items():
                    ret, data = ctx.subscribe(codes, [subtype], is_first_push=False,
                                              subscribe_push=True, session=Session.RTH)
                    for code in codes:
                        status, reason = (ret, data) if ret == RET_OK or len(codes) == 1 else ctx.subscribe(
                            [code], [subtype], is_first_push=False, subscribe_push=True, session=Session.RTH)
                        pair = (code, subtype)
                        if status == RET_OK:
                            held[pair] = time.monotonic()
                        else:
                            retry_at[pair] = time.monotonic() + 30
                            for period in by_type[pair]:
                                _event("status", symbol=code, period=period, state="error", reason=str(reason))
            # One initial read per new K pair; drain queued pushes between seed calls.
            for code, period in sorted(desired - seeded):
                subtype = _subscription_type(period)
                if (code, subtype) not in held or now < retry_at.get((code, period), 0):
                    continue
                if period == "quote":
                    ret, data = ctx.get_stock_quote([code])
                    if ret == RET_OK:
                        pushes.put(("quote", data))
                else:
                    ret, data = ctx.get_cur_kline(code, SEED_BARS, ktype=subtype, autype=AuType.QFQ)
                    if ret == RET_OK and len(data):
                        _emit(code, period, _bars(data)[-BARS_MAX:], "seed")
                    elif ret == RET_OK:
                        ret, data = -1, "empty seed"
                if ret == RET_OK:
                    seeded.add((code, period))
                    _event("status", symbol=code, period=period, state="active")
                else:
                    retry_at[(code, period)] = time.monotonic() + 30
                    _event("status", symbol=code, period=period, state="error", reason=str(data))
                # Yield to the queue before the next seed (do not starve push delivery).
                _drain_pushes(pushes, by_type)
                if not commands.empty():
                    break
            _drain_pushes(pushes, by_type)
    finally:
        for (code, subtype), since in held.items():
            if time.monotonic() - since >= 60:
                ctx.unsubscribe([code], [subtype])
        ctx.close()


def _drain_pushes(pushes, by_type):
    for _ in range(200):
        try:
            kind, data = pushes.get_nowait()
        except queue.Empty:
            break
        if kind == "quote":
            for _, row in data.iterrows():
                code = str(row.get("code"))
                if (code, SubType.QUOTE) in by_type:
                    stamp = "%s %s" % (row.get("data_date"), row.get("data_time"))
                    _emit_quote(code, _num(row.get("last_price")), _num(row.get("prev_close_price")),
                                stamp, source="futu_push")
        else:
            for (code, subtype), group in data.groupby(["code", "k_type"]):
                for period in by_type.get((str(code), subtype), []):
                    _emit(str(code), period, _bars(group), "bars")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=("kline", "quote"), default="kline")
    ap.add_argument("--list", help="quote 模式的标的清单")
    args = ap.parse_args()
    if args.mode == "quote":
        if not args.list:
            ap.error("quote 模式需要 --list")
        symbols = _load_list(args.list)
        if symbols:
            _run_quote(symbols)
    else:
        _run_subscriptions()


if __name__ == "__main__":
    main()
