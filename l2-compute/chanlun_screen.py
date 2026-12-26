"""缠论多周期选股摘要与判据（PLAN-32，L2 纯计算）。

来源（逐条照抄参考仓库 `src/chanlun/xuangu/xuangu.py`，不自己发明阈值）：
- 双周期任务：`xg_multiple_xd_bi_mmd`（xuangu.py:61-96）
- 三周期任务：`xg_multiple_low_level_12mmd`（xuangu.py:222-272）
- 方向/买卖点集合：`direction_types` / `mmd_types` / `get_opt_types`（xuangu.py:21-35）

本模块做四件事：
1. `level_state(bars, config)`：把某票某周期的事实 bars 喂 `chanlun_core.CL`，提取
   选股要用的最新线段/最新笔 + 全部笔摘要（时间统一换算成 epoch 秒，跨周期可比）。
2. `pair_hits(high, low)` / `triple_hits(high, low1, low2)` / `single_hit(state, side)`：
   纯函数按上面两个任务判据返回 `{"buy": bool, "sell": bool}`；单周期复用 pair_hits 低档口径。
3. `pair_signals` / `triple_signals`：扫全部高→低周期对/三元组，供置顶区常驻展示。
4. `build_level(level, symbols, config)`：写快照 `output/chanlun-screen/{level}.json`
   （供 L3 scanner 读；不写 facts/账本，可删可重建）。

不做什么：不重写缠论引擎/公式、不读 L3、不缓存引擎对象、不强制 done。
"""
import datetime
import json
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
import _boot_l2  # noqa: E402,F401  sys.path 只在这里设一次

import chanlun          # noqa: E402  输入桥梁（图上 bars → 引擎行）
import chanlun_core     # noqa: E402
import l2_out           # noqa: E402  事实表所在层（只取该周期已有行）
import periods          # noqa: E402  周期顺序（高→低）；纯语法，不读盘

# 与 xuangu.py:21-25 字面量一致（测试锁死）
BUY_DIRECTION = "down"
SELL_DIRECTION = "up"
BUY_MMDS = ("1buy", "2buy", "3buy", "l2buy", "l3buy")
SELL_MMDS = ("1sell", "2sell", "3sell", "l2sell", "l3sell")
BC_TYPES = ("pz", "qs")
# 三周期低级别只认一二类买卖点（xuangu.py:261）
TRIPLE_BUY_MMDS = ("1buy", "2buy")
TRIPLE_SELL_MMDS = ("1sell", "2sell")

_EMPTY_LINE = None


def chanlun_screen_path(level):
    """某周期快照文件路径（L2 产物，L3 只读这个路径）。"""
    return os.path.join(_HERE, "output", "chanlun-screen", level + ".json")


def _epoch(ts):
    """ISO8601（带时区）→ epoch 秒（int）。跨周期比较只能用真实时间，不能用 bar 下标。"""
    if not isinstance(ts, str) or not ts:
        raise ValueError("bar 缺合法 ts：%r" % (ts,))
    dt = datetime.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return int(dt.timestamp())


def _line_summary(line):
    """LINE（BI/XD）→ 选股摘要（mmds/bcs 用 "|" 合集，照 xuangu.py）。"""
    return {
        "type": line.type,
        "mmds": sorted(line.line_mmds("|")),
        "bcs": sorted(line.line_bcs("|")),
    }


def _empty_state():
    return {
        "asOf": None,
        "bars": 0,
        "has_xd": False,
        "has_bi": False,
        "xd": _EMPTY_LINE,
        "bi": _EMPTY_LINE,
        "bis": [],
    }


def level_state(bars, config):
    """单周期缠论选股摘要（同一份图上 facts bars + config；末根实时价叠加之前）。

    bars 元素：{ts, o, h, l, c}（与 chanlun.compute 输入同形）。
    """
    if not bars:
        return _empty_state()
    epochs = [_epoch(b.get("ts")) for b in bars]

    cd = chanlun_core.CL(config=dict(config))
    cd.process_klines(chanlun.inputs(bars))

    xds = cd.get_xds()
    bis = cd.get_bis()
    last_xd = xds[-1] if xds else None
    last_bi = bis[-1] if bis else None

    def _end_ts(line):
        idx = line.end.k.date                    # 引擎里 date = 原始 bar 下标
        if not isinstance(idx, int) or not (0 <= idx < len(bars)):
            raise ValueError("笔/段端点下标越界：%r" % (idx,))
        return epochs[idx]

    def _fx_start_ts(line):
        # high_bi.end.klines[0].date（xuangu.py:248）：终点分型三根合并K的第一根
        ck = line.end.klines[0]
        idx = ck.date
        if not isinstance(idx, int) or not (0 <= idx < len(bars)):
            raise ValueError("分型首 K 下标越界：%r" % (idx,))
        return epochs[idx]

    bi_summary = None
    if last_bi is not None:
        bi_summary = _line_summary(last_bi)
        bi_summary["end_fx_start_ts"] = _fx_start_ts(last_bi)

    bis_summary = [
        {"end_ts": _end_ts(bi), "mmds": sorted(bi.line_mmds("|"))}
        for bi in bis
    ]

    return {
        "asOf": bars[-1]["ts"],
        "bars": len(bars),
        "has_xd": bool(xds),
        "has_bi": bool(bis),
        "xd": _line_summary(last_xd) if last_xd is not None else _EMPTY_LINE,
        "bi": bi_summary,
        "bis": bis_summary,
    }


def _state_ok(state):
    return isinstance(state, dict) and bool(state.get("has_bi"))


def _line_ok(state, key, direction, mmds):
    """双周期单边判据（xuangu.py:73-90）：
    该周期 xd 与 bi 都要非空；看 key 线（高看 xd、低看 bi）的方向 + 买卖点/背驰。"""
    if not isinstance(state, dict):
        return False
    if not (state.get("has_xd") and state.get("has_bi")):
        return False
    line = state.get(key)
    if not isinstance(line, dict) or line.get("type") != direction:
        return False
    got_mmds = set(line.get("mmds") or ())
    got_bcs = set(line.get("bcs") or ())
    return bool(got_mmds & set(mmds)) or bool(got_bcs & set(BC_TYPES))


def pair_hits(high, low):
    """双周期任务 xg_multiple_xd_bi_mmd：高档看最后线段、低档看最后笔。"""
    return {
        "buy": _line_ok(high, "xd", BUY_DIRECTION, BUY_MMDS)
               and _line_ok(low, "bi", BUY_DIRECTION, BUY_MMDS),
        "sell": _line_ok(high, "xd", SELL_DIRECTION, SELL_MMDS)
                and _line_ok(low, "bi", SELL_DIRECTION, SELL_MMDS),
    }


def _triple_side(high, lows, direction, mmds):
    # 高级别只要求 get_bis 非空；看最后笔方向 + 任意背驰/买卖点（xuangu.py:231-245）
    if not _state_ok(high):
        return False
    high_bi = high.get("bi")
    if not isinstance(high_bi, dict) or high_bi.get("type") != direction:
        return False
    if not (high_bi.get("mmds") or high_bi.get("bcs")):
        return False
    start = high_bi.get("end_fx_start_ts")
    if not isinstance(start, int):
        return False
    for low in lows:
        if not _state_ok(low):
            continue
        for bi in (low.get("bis") or ()):
            if not isinstance(bi, dict):
                continue
            end_ts = bi.get("end_ts")
            if not isinstance(end_ts, int) or end_ts <= start:
                continue
            if set(bi.get("mmds") or ()) & set(mmds):
                return True
    return False


def triple_hits(high, low1, low2):
    """三周期任务 xg_multiple_low_level_12mmd：
    高级别最后笔有任意背驰/买卖点；两个低级别在高级别笔终点分型首 K 之后
    任意一笔有一/二类买卖点（高笔向下找 buy，向上找 sell）。"""
    return {
        "buy": _triple_side(high, (low1, low2), BUY_DIRECTION, TRIPLE_BUY_MMDS),
        "sell": _triple_side(high, (low1, low2), SELL_DIRECTION, TRIPLE_SELL_MMDS),
    }


def all_pair_levels(levels=None):
    """全部「高→低」周期对（高在前）。levels 默认取本仓 6 个周期按长度降序。"""
    order = periods.order(levels if levels is not None else periods.KNOWN)
    return [(order[i], order[j]) for i in range(len(order)) for j in range(i + 1, len(order))]


def all_triple_levels(levels=None):
    """全部「高→低」周期三元组（高在前）。"""
    order = periods.order(levels if levels is not None else periods.KNOWN)
    return [(order[i], order[j], order[k])
            for i in range(len(order)) for j in range(i + 1, len(order))
            for k in range(j + 1, len(order))]


def single_hit(state, side):
    """单周期买/卖点：最后笔方向 + 买卖点或 pz/qs 背驰（复用 pair_hits 低档口径）。

    side="buy" 看向下笔 + 买点集合；side="sell" 看向上笔 + 卖点集合。
    """
    if not isinstance(state, dict):
        return False
    if side == "buy":
        return _line_ok(state, "bi", BUY_DIRECTION, BUY_MMDS)
    if side == "sell":
        return _line_ok(state, "bi", SELL_DIRECTION, SELL_MMDS)
    return False


def pair_signals(snaps, symbols=None):
    """扫全部高→低周期对的双周期买/卖命中（置顶区用，PLAN-32 §9）。

    snaps: {level: {"symbols": {sym: state}, "asOf": ...}}；缺某周期/某票即跳过该对。
    symbols: 限定标的集合；None = 用快照里所有交集票。
    返回 {"buy": [{"symbol","high","low"}], "sell": [...], "pairs": [[hi,lo],...], "asOf": ...}。
    """
    pairs = all_pair_levels(list(snaps.keys()))
    buy, sell = [], []
    as_ofs = []
    for hi, lo in pairs:
        sh = (snaps.get(hi) or {}).get("symbols") or {}
        sl = (snaps.get(lo) or {}).get("symbols") or {}
        for sym in sh:
            if sym not in sl:
                continue
            if symbols is not None and sym not in symbols:
                continue
            hits = pair_hits(sh[sym], sl[sym])
            for side, bucket in (("buy", buy), ("sell", sell)):
                if hits[side]:
                    bucket.append({"symbol": sym, "high": hi, "low": lo})
    for lv in snaps:
        a = (snaps.get(lv) or {}).get("asOf")
        if a:
            as_ofs.append(a)
    buy.sort(key=lambda x: (x["high"], x["low"], x["symbol"]))
    sell.sort(key=lambda x: (x["high"], x["low"], x["symbol"]))
    return {
        "buy": buy,
        "sell": sell,
        "pairs": [[hi, lo] for hi, lo in pairs],
        "asOf": min(as_ofs) if as_ofs else None,
    }


def triple_signals(snaps, symbols=None):
    """扫全部高→低周期三元组的三周期买/卖命中（置顶区用）。

    snaps / symbols 同 pair_signals。
    返回 {"buy": [{"symbol","high","low1","low2"}], "sell": [...],
          "triples": [[hi,l1,l2],...], "asOf": ...}。
    """
    triples = all_triple_levels(list(snaps.keys()))
    buy, sell = [], []
    as_ofs = []
    for hi, l1, l2 in triples:
        sh = (snaps.get(hi) or {}).get("symbols") or {}
        s1 = (snaps.get(l1) or {}).get("symbols") or {}
        s2 = (snaps.get(l2) or {}).get("symbols") or {}
        for sym in sh:
            if sym not in s1 or sym not in s2:
                continue
            if symbols is not None and sym not in symbols:
                continue
            hits = triple_hits(sh[sym], s1[sym], s2[sym])
            for side, bucket in (("buy", buy), ("sell", sell)):
                if hits[side]:
                    bucket.append({"symbol": sym, "high": hi, "low1": l1, "low2": l2})
    for lv in snaps:
        a = (snaps.get(lv) or {}).get("asOf")
        if a:
            as_ofs.append(a)
    buy.sort(key=lambda x: (x["high"], x["low1"], x["low2"], x["symbol"]))
    sell.sort(key=lambda x: (x["high"], x["low1"], x["low2"], x["symbol"]))
    return {
        "buy": buy,
        "sell": sell,
        "triples": [[hi, l1, l2] for hi, l1, l2 in triples],
        "asOf": min(as_ofs) if as_ofs else None,
    }


def _atomic_write_json(path, doc):
    d = os.path.dirname(path)
    if d and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        json.dump(doc, f, ensure_ascii=False, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def build_level(level, symbols, config):
    """重建某周期缠论筛选用快照文件（原子写）。

    数据来源：L2 事实表（l2_out._rows_of；与图上 bars 同一份 facts）。
    返回 {"level","symbols","asOf","path"}（asOf 取本周期快照里最新的 asOf，仅元信息）。
    """
    symbols_doc = {}
    latest = None
    for sym in symbols:
        rows = l2_out._rows_of(level, sym)
        bars = [{"ts": r["asOf"], "o": r["open"], "h": r["high"],
                 "l": r["low"], "c": r["close"]} for r in rows]
        st = level_state(bars, config)
        symbols_doc[sym] = st
        if st.get("asOf") and (latest is None or st["asOf"] > latest):
            latest = st["asOf"]
    doc = {
        "level": level,
        "generatedAt": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "asOf": latest,
        "symbols": symbols_doc,
    }
    path = chanlun_screen_path(level)
    _atomic_write_json(path, doc)
    return {"level": level, "symbols": len(symbols_doc),
            "asOf": latest, "path": path}
