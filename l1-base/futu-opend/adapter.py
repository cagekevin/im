"""OpenD K 线 → stdout 每行一个富 JSON。只抓数转换，不判断、不落盘。

用法（一轮一个进程、一次连接抓完所有周期）：
  python adapter.py --list <file> --periods 30m,60m

list 文件格式（跟 REST kline.mjs 的 --list 同形）：
  {"symbols": [{"code": "US.AAPL"}, ...]}

统一走历史 K 线：每轮 max_count=370。历史额度是"30 天内同票不重复扣、
同票不同周期只占 1 个"的一次性成本，全量不额外花钱，且彻底消除中断丢 bar。
不用订阅（订阅额度每票每周期占 1 个、不足 1 分钟关连接不释放，持续占用）。

周期名 → KLType/SubType 由名字推导，不手写第二张名单：
  30m→K_30M、2h→K_120M、4h→K_240M、daily→K_DAY ...

输出：stdout 每行一个 JSON（跟 kline 富 JSON 同构，无 count、无状态标记）：
  {"symbol":"...","period":"...","fetched_at":"...","source":"futu_opend","bars":[...]}

不写任何文件；路径由调用方决定。日志走 stderr，不污染 stdout。
"""
import argparse
import datetime
import json
import sys
from zoneinfo import ZoneInfo

ET_TZ = ZoneInfo("America/New_York")

from futu_common import connect, check_login
from futu import RET_OK, KLType, AuType, Session

BARS_MAX = 370
TRADING_MINUTES_PER_DAY = 390
START_DAYS_FACTOR = 1.8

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


def _start_date(name):
    """首次抓 370 根要覆盖的起始日。按周期分钟数推，够用即可，不精确对齐交易日。"""
    minutes = _MINUTES[name]
    days = max(3, int(minutes * BARS_MAX / TRADING_MINUTES_PER_DAY * START_DAYS_FACTOR) + 3)
    return (datetime.date.today() - datetime.timedelta(days=days)).isoformat()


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


def _emit(symbol, period, bars):
    rec = {
        "symbol": symbol,
        "period": period,
        "fetched_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "source": "futu_opend",
        "bars": bars,
    }
    print(json.dumps(rec, ensure_ascii=False, default=str))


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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", required=True, help="标的清单 JSON 文件")
    ap.add_argument("--periods", required=True, help="逗号分隔的周期名")
    args = ap.parse_args()

    symbols = _load_list(args.list)
    periods = [p.strip() for p in args.periods.split(",") if p.strip()]
    if not symbols or not periods:
        _log("清单或周期为空，跳过")
        return

    resolved = {}
    for p in periods:
        try:
            resolved[p] = _resolve(p)
        except ValueError as e:
            _log(e)
            sys.exit(2)

    ctx = connect()
    try:
        qot, _, _ = check_login(ctx)
        if not qot:
            _log("行情未登录，跳过")
            return

        # 调用前查历史额度（skill 官方要求）。额度以股票为单位，够不够直接决定要不要抓。
        qr, quota = ctx.get_history_kl_quota(get_detail=False)
        if qr == RET_OK and isinstance(quota, (int, float)) and quota < len(symbols):
            _log("历史 K 线额度不足：剩余 %s，需要 %s" % (quota, len(symbols)))
            return

        today = datetime.date.today().isoformat()
        for code in symbols:
            for p in periods:
                kl_type = resolved[p]
                start = _start_date(p)
                ret, data, _page = ctx.request_history_kline(
                    code, start=start, end=today, ktype=kl_type,
                    autype=AuType.QFQ, max_count=BARS_MAX, session=Session.NONE)
                if ret != RET_OK:
                    _log("%s %s 抓取失败: %s" % (code, p, data))
                    continue
                bars = _bars(data)
                if bars:
                    _emit(code, p, bars)
    finally:
        ctx.close()


if __name__ == "__main__":
    main()
