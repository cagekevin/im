"""缠论多周期选股摘要与判据（PLAN-32，L2 纯计算）。

来源（逐条照抄参考仓库 `src/chanlun/xuangu/xuangu.py`，不自己发明阈值）：
- 双周期任务：`xg_multiple_xd_bi_mmd`（xuangu.py:61-96）
- 三周期任务：`xg_multiple_low_level_12mmd`（xuangu.py:222-272）
- 方向/买卖点集合：`direction_types` / `mmd_types` / `get_opt_types`（xuangu.py:21-35）

本模块做四件事：
1. `level_state(bars, config, close_ref=None, atr_pct=None)`：把某票某周期的事实 bars 喂
   `chanlun_core.CL`，提取选股要用的最新线段/最新笔 + 全部笔摘要（时间统一换算成 epoch 秒，
   跨周期可比）；同一次引擎运行顺带出活跃中枢、close_zone（`close_zone_of`，与 facts_card 共用）、
   距 ZG 的日线 ATR 倍数、`zs_qualified` 与近端买卖点标记（PLAN-43，供筛选器派生字段）。
2. `pair_hits(high, low)` / `triple_hits(high, low1, low2)` / `single_hit(state, side)`：
   纯函数按上面两个任务判据返回 `{"buy": bool, "sell": bool}`；单周期复用 pair_hits 低档口径。
3. `pair_signals` / `triple_signals`：扫全部高→低周期对/三元组，供置顶区常驻展示。
4. `build_level(level, symbols, config)`：写快照 `output/chanlun-screen/{level}.json`
   （供 L3 scanner 读；不写 facts/账本，可删可重建）。日线锚点（参考收盘 / ATR14%）从日线事实
   末行取；`level=="daily"` 直接复用本周期事实行。

不做什么：不重写缠论引擎/公式、不读 L3、不缓存引擎对象、不强制 done。
"""
import datetime
import json
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
import _boot_l2  # noqa: E402,F401  sys.path 只在这里设一次

from chanlun import _r2
import bars as bar_io
import chanlun          # noqa: E402  输入桥梁（图上 bars → 引擎行）

import l2_out           # noqa: E402  事实表所在层（只取该周期已有行）
import periods          # noqa: E402  周期顺序（高→低）；纯语法，不读盘

# 与 xuangu.py:21-25 字面量一致（测试锁死）
BUY_DIRECTION = "down"
SELL_DIRECTION = "up"
BUY_MMDS = ("1buy", "2buy", "3buy", "l2buy", "l3buy")
SELL_MMDS = ("1sell", "2sell", "3sell", "l2sell", "l3sell")
# 二买（2B / 类二买 L2B）、三买（3B / 类三买 L3B）：页面胶囊专用，不含其它类买卖点与背驰
SECOND_BUY_MMDS = ("2buy", "l2buy")
THREE_BUY_MMDS = ("3buy", "l3buy")
BC_TYPES = ("pz", "qs")
# 三周期低级别只认一二类买卖点（xuangu.py:261）
TRIPLE_BUY_MMDS = ("1buy", "2buy")
TRIPLE_SELL_MMDS = ("1sell", "2sell")

_EMPTY_LINE = None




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
        "active_zs": None,
        "close_zone": None,
        "dist_zg_atr": None,
        "zs_qualified": None,
        "sell_recent5": None,
        "buy_recent3": None,
    }


def close_zone_of(close_ref, zs):
    """收盘相对活跃中枢的位置（close_zone 唯一实现，facts_card 与选股快照共用）。

    返回 {"enum": above_zg|below_zd|inside, "pos_in_zs_pct": 中枢内分位,
    "dist_to_zg_pct": 距 ZG 的 %}；没有中枢、缺 zd/zg 或没有参考收盘返回 None（不猜）。
    """
    if not zs or close_ref is None:
        return None
    zd, zg = zs.get("zd"), zs.get("zg")
    if zd is None or zg is None:
        return None
    enum = "above_zg" if close_ref > zg else ("below_zd" if close_ref < zd else "inside")
    pos = _r2((close_ref - zd) / (zg - zd) * 100) if zg > zd else None
    dist_zg = _r2((close_ref - zg) / zg * 100) if zg else None
    return {"enum": enum, "pos_in_zs_pct": pos, "dist_to_zg_pct": dist_zg}


def level_state(bars, config, close_ref=None, atr_pct=None):
    """单周期缠论选股摘要（同一份图上 facts bars + config；末根实时价叠加之前）。

    bars 元素：{ts, o, h, l, c}（与 chanlun.compute 输入同形）。
    close_ref / atr_pct：日线参考收盘与日线 ATR14%（build_level 从日线事实取）。
    给了才出 close_zone / dist_zg_atr / zs_qualified（口径与 facts_card、recommend_level
    一致）；不给就为 None（不猜）。
    """
    if not bars:
        return _empty_state()
    epochs = [_epoch(b.get("ts")) for b in bars]

    cd = chanlun.new_engine(config)
    cd.process_klines(chanlun.inputs(bars))

    xds = cd.get_xds()
    bis = cd.get_bis()
    last_xd = xds[-1] if xds else None
    last_bi = bis[-1] if bis else None

    def _end_idx(line):
        idx = line.end.k.date                    # 引擎里 date = 原始 bar 下标
        if not isinstance(idx, int) or not (0 <= idx < len(bars)):
            raise ValueError("笔/段端点下标越界：%r" % (idx,))
        return idx

    def _end_ts(line):
        return epochs[_end_idx(line)]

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

    last_idx = len(bars) - 1
    bis_summary = []
    sell_recent5 = False
    buy_recent3 = False
    for bi in bis:
        idx = _end_idx(bi)
        mmds = sorted(bi.line_mmds("|"))
        bis_summary.append({"end_ts": epochs[idx], "mmds": mmds})
        ago = last_idx - idx
        if ago <= 5 and set(mmds) & set(SELL_MMDS):
            sell_recent5 = True
        if ago <= 3 and set(mmds) & (set(SECOND_BUY_MMDS) | set(THREE_BUY_MMDS)):
            buy_recent3 = True

    zs = chanlun.zs_detail_from_cl(cd)
    close_zone = close_zone_of(close_ref, zs)
    dist_zg_atr = None
    if close_zone and close_zone.get("dist_to_zg_pct") is not None and atr_pct:
        dist_zg_atr = _r2(close_zone["dist_to_zg_pct"] / atr_pct)
    zs_qual = None
    if close_ref is not None and atr_pct:
        zs_qual = zs_qualified(zs, atr14_abs(close_ref, atr_pct))

    return {
        "asOf": bars[-1]["ts"],
        "bars": len(bars),
        "has_xd": bool(xds),
        "has_bi": bool(bis),
        "xd": _line_summary(last_xd) if last_xd is not None else _EMPTY_LINE,
        "bi": bi_summary,
        "bis": bis_summary,
        "active_zs": zs,
        "close_zone": close_zone,
        "dist_zg_atr": dist_zg_atr,
        "zs_qualified": zs_qual,
        "sell_recent5": sell_recent5,
        "buy_recent3": buy_recent3,
    }


def _state_ok(state):
    return isinstance(state, dict) and bool(state.get("has_bi"))


def _line_ok(state, key, direction, mmds, allow_bc=True):
    """双周期单边判据（xuangu.py:73-90）：
    该周期 xd 与 bi 都要非空；看 key 线（高看 xd、低看 bi）的方向 + 买卖点/背驰。
    allow_bc=False 时只认买卖点、排除背驰（三买胶囊用）。"""
    if not isinstance(state, dict):
        return False
    if not (state.get("has_xd") and state.get("has_bi")):
        return False
    line = state.get(key)
    if not isinstance(line, dict) or line.get("type") != direction:
        return False
    got_mmds = set(line.get("mmds") or ())
    got_bcs = set(line.get("bcs") or ())
    hit_mmd = bool(got_mmds & set(mmds))
    hit_bc = bool(got_bcs & set(BC_TYPES)) if allow_bc else False
    return hit_mmd or hit_bc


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


def single_hit(state, side, mmds=None, allow_bc=True):
    """单周期买/卖点：最后笔方向 + 买卖点或 pz/qs 背驰（复用 pair_hits 低档口径）。

    side="buy" 看向下笔 + 买点集合；side="sell" 看向上笔 + 卖点集合。
    mmds 可收窄买卖点集合（如 THREE_BUY_MMDS 只认三买）；allow_bc=False 排除背驰。
    """
    if not isinstance(state, dict):
        return False
    if side == "buy":
        return _line_ok(state, "bi", BUY_DIRECTION, mmds if mmds is not None else BUY_MMDS,
                        allow_bc=allow_bc)
    if side == "sell":
        return _line_ok(state, "bi", SELL_DIRECTION, mmds if mmds is not None else SELL_MMDS,
                        allow_bc=allow_bc)
    return False


def buy_points_by_level(snaps, symbols):
    """各周期末笔的具体买点。缺快照或结构不足用 None，无买点用空列表。"""
    result = {sym: [] for sym in symbols}
    for level in periods.order(snaps):
        doc = snaps[level] or {}
        states = doc.get("symbols") or {}
        for sym in result:
            state = states.get(sym)
            types = None
            if isinstance(state, dict) and state.get("bars"):
                types = []
                if (state.get("has_xd") and state.get("has_bi")
                        and isinstance(state.get("bi"), dict)
                        and single_hit(state, "buy", allow_bc=False)):
                    marks = (state.get("bi") or {}).get("mmds") or []
                    types = [m for m in BUY_MMDS if m in marks]
            result[sym].append({"level": level, "types": types,
                                "asOf": state.get("asOf") if isinstance(state, dict) else None})
    return result


def hit_levels(snaps, side, mmds=None, allow_bc=True):
    """跨周期命中：返回 {sym: [命中的周期列表]}，供「任一周期入列 + 分清哪个周期」用。

    snaps: {level: {"symbols": {sym: state}, ...}}；判据复用 single_hit，不另写。
    周期按 periods.order（高→低）；只收有 symbols 的周期。
    """
    out = {}
    for lv in periods.order([lv for lv in snaps if (snaps.get(lv) or {}).get("symbols")]):
        syms = (snaps[lv] or {}).get("symbols") or {}
        for sym, st in syms.items():
            if single_hit(st, side, mmds=mmds, allow_bc=allow_bc):
                out.setdefault(sym, []).append(lv)
    return out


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


# ---------------------------------------------------------------------------
# facts_card：从个股页已算好的 9 类结构投影出「纯事实卡片」（L2 纯函数，不读盘）
# ---------------------------------------------------------------------------
# 只输出确定性事实：bool / float / ISO8601 / 有限枚举 / 来源标签；
# 不写任何形容词、倾向或建议；判定交给消费方（AI / 人）自己做。
# 换人换机器、同一份 series + rs，结果逐字段一致。

_TAGS_SHOW = {"bis": 8, "xds": 8, "bi_zss": 3, "xd_zss": 3, "mmds": 14, "bcs": 14}
_LADDER_WINDOW_PCT = 15
_PRICE_TOL = 0.01   # 分币级浮点/复权噪声对齐；不代表 ±1% 模糊聚类
# 中文含义唯一一份，key = chart 缩写（9 类结构文本域）。引擎 name 先经 _norm_tag 归一到该域。
_TAG_CN = {
    "1B": "一买", "2B": "二买", "3B": "三买", "L2B": "类二买", "L3B": "类三买",
    "1S": "一卖", "2S": "二卖", "3S": "三卖", "L2S": "类二卖", "L3S": "类三卖",
    "BI": "笔背驰", "XD": "段背驰", "ZSD": "走势段背驰", "QSD": "趋势段背驰",
    "PZ": "盘整背驰", "QS": "趋势背驰",
}


def _norm_tag(name):
    """引擎 name/type → chart 缩写，从名字推导，与 chanlun_chart 的 mmd/bc_type_map 同规则。"""
    if name.endswith("buy"):
        return name[:-3].upper() + "B"
    if name.endswith("sell"):
        return name[:-4].upper() + "S"
    return name.upper()


def mmd_cn(name):
    """买卖点代码 → 中文名：中文表唯一 owner 是 _TAG_CN（经 _norm_tag 归一）。"""
    return _TAG_CN.get(_norm_tag(name), name)


def _translate_tag(text):
    """等价映射：保留原缩写并列中文；纯查表，不改口径。"""
    if not text:
        return text
    out = []
    for part in text.split("/"):
        colon = part.find(":")
        if colon < 0:
            out.append(part + "（" + _TAG_CN[part] + "）" if part in _TAG_CN else part)
            continue
        prefix, body = part[:colon + 1], part[colon + 1:]
        toks = []
        for t in body.split(","):
            toks.append(t + "（" + _TAG_CN[t] + "）" if t in _TAG_CN else t)
        out.append(prefix + "、".join(toks))
    return " / ".join(out)


def _date_of(bars, idx):
    if 0 <= idx < len(bars):
        ts = bars[idx].get("ts")
        if ts:
            return str(ts)[:10]
    return None


def _config_hash(config):
    """算法配置的确定性指纹（sha256 前 12 位），用于溯源防口径串线。"""
    import hashlib
    raw = json.dumps(config, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]


def _sig_of(all_lines, bis):
    """当前信号签名：{类型: [(bar下标, 名称)]}，用于 first_seen 与增量 diff。

    mmd/bc 覆盖 bi+xd+zsd（与 chanlun_chart 的 lines 同源），bis 只取笔端点。
    """
    return {
        "mmd": [(l.end.k.date, _norm_tag(m)) for l in all_lines for m in l.line_mmds("|")],
        "bc": [(l.end.k.date, _norm_tag(b)) for l in all_lines for b in l.line_bcs("|")],
        "bis": [(bi.start.k.date, bi.end.k.date) for bi in bis],
    }


def _replay_level(bars, config):
    """单 CL 对象逐根增量回放，提取所有「事后才可见」的事实。

    first_seen 按 (anchor_int, kind) 记「该 bar 上首次出现买卖点/背驰的最早前缀」，
    不按单个 text 拆——避免在 L2 复制 chanlun_chart 的映射表造成分叉。
    返回：
      first_seen: {(anchor_int, "mmd"|"bc"): first_seen_idx}
      bc_evidence: {(anchor_int, bc_type): {"bc":bool,"compare_high":..,"compare_low":..,"macd_hist_sum":..}}
      zs_detail: [{"zd","zg","dd","gg","done","lines"}]（与 get_bi_zss 同序）
      last_diff: {"added","mutated","removed"}（最后一根相对前一根的信号状态变更）
    """
    df = chanlun.inputs(bars, replay=True)
    cd = chanlun.new_engine(config)
    first_seen = {}
    bc_evidence = {}
    mmd_ref = {}
    line_done = {}
    prev_sig = None
    last_diff = {"added": [], "mutated": [], "removed": []}

    def _seg_ld(line):
        """一条线自身（当前段）的力度：bars / 高低 / 振幅 / MACD 面积。"""
        ld = line.get_ld(cd) if hasattr(line, "get_ld") else None
        macd = ld.get("macd") if isinstance(ld, dict) else None
        hist = macd.get("hist") if isinstance(macd, dict) else None
        hist = hist if isinstance(hist, dict) else {}
        hi, lo = getattr(line, "high", None), getattr(line, "low", None)
        bars = (int(line.end.k_index) - int(line.start.k_index)
                if hasattr(line, "start") and hasattr(line, "end") and
                hasattr(line.start, "k_index") and hasattr(line.end, "k_index")
                else None)
        def _macd_lines(key):
            v = macd.get(key) if isinstance(macd, dict) else None
            return ({k: _r2(v[k]) for k in ("end", "max", "min") if k in v}
                    if isinstance(v, dict) else None)

        return {
            "high": _r2(hi) if hi is not None else None,
            "low": _r2(lo) if lo is not None else None,
            "bars": bars,
            "range_pct": (_r2((hi - lo) / lo * 100) if hi is not None and lo else None),
            "macd_hist_sum": _r2(hist["sum"]) if hist.get("sum") is not None else None,
            "macd_hist_up_sum": _r2(hist["up_sum"]) if hist.get("up_sum") is not None else None,
            "macd_hist_down_sum": _r2(hist["down_sum"]) if hist.get("down_sum") is not None else None,
            "dif": _macd_lines("dif"),
            "dea": _macd_lines("dea"),
        }

    for i in range(len(bars)):
        cd.process_klines(df.iloc[:i + 1])
        bis = cd.get_bis()
        lines_by_kind = (("bi", bis), ("xd", cd.get_xds()), ("zsd", cd.get_zsds()))
        all_lines = [l for _k, ls in lines_by_kind for l in ls]
        sig = _sig_of(all_lines, bis)
        for kind in ("mmd", "bc"):
            for anchor, _text in sig[kind]:
                key = (int(anchor), kind)
                if key not in first_seen:
                    first_seen[key] = i
        # 背驰力度证据 + 买卖点关联中枢边界（全是引擎真实数值，零判断）
        for kind, lines in lines_by_kind:
            for bi in lines:
                anchor = int(bi.end.k.date)
                line_done[(anchor, kind)] = bool(bi.is_done())
                for m in getattr(bi, "mmds", []):
                    zs = getattr(m, "zs", None)
                    if zs is not None and getattr(zs, "real", False):
                        mmd_ref[(anchor, m.name)] = {"zd": _r2(zs.zd), "zg": _r2(zs.zg)}
                for bc in bi.bcs:
                    ekey = (anchor, bc.type)
                    cl = getattr(bc, "compare_line", None)
                    if cl is None:
                        continue
                    cur = _seg_ld(bi)
                    cmp = _seg_ld(cl)
                    bc_evidence[ekey] = {
                        "bc": bool(getattr(bc, "bc", False)),
                        "curr_high": cur["high"], "curr_low": cur["low"],
                        "curr_bars": cur["bars"], "curr_range_pct": cur["range_pct"],
                        "curr_macd_hist_sum": cur["macd_hist_sum"],
                        "curr_macd_hist_up_sum": cur["macd_hist_up_sum"],
                        "curr_macd_hist_down_sum": cur["macd_hist_down_sum"],
                        "curr_dif": cur["dif"], "curr_dea": cur["dea"],
                        "compare_high": cmp["high"], "compare_low": cmp["low"],
                        "compare_bars": cmp["bars"], "compare_range_pct": cmp["range_pct"],
                        "macd_hist_sum": cmp["macd_hist_sum"],
                        "macd_hist_up_sum": cmp["macd_hist_up_sum"],
                        "macd_hist_down_sum": cmp["macd_hist_down_sum"],
                        "dif": cmp["dif"], "dea": cmp["dea"],
                    }
        # 最后一根相对前一根的状态变更（纯集合差）
        if i == len(bars) - 1 and prev_sig is not None:
            cur = set(sig["mmd"]) | set(sig["bc"])
            old = set(prev_sig["mmd"]) | set(prev_sig["bc"])
            last_diff["added"] = [{"anchor": int(a), "text": t} for a, t in sorted(cur - old)]
            last_diff["removed"] = [{"anchor": int(a), "text": t} for a, t in sorted(old - cur)]
            last_diff["mutated"] = [{"from": int(s[0]), "to": int(s[1])}
                                    for s in sorted(set(sig["bis"]) - set(prev_sig["bis"]))]
        prev_sig = sig

    zs_detail = []
    for z in cd.get_bi_zss("zs_type_bz"):
        zg_locked, zg_cap = chanlun._zg_lock(z)
        zd_locked, zd_cap = chanlun._zd_lock(z)
        zs_detail.append(
            {"zd": _r2(z.zd), "zg": _r2(z.zg), "dd": _r2(z.dd), "gg": _r2(z.gg),
             "done": bool(z.done), "lines": len(z.lines),
             "zg_locked": zg_locked, "zg_cap": zg_cap,
             "zd_locked": zd_locked, "zd_cap": zd_cap})

    return {"first_seen": first_seen, "bc_evidence": bc_evidence,
            "mmd_ref": mmd_ref, "line_done": line_done,
            "zs_detail": zs_detail, "last_diff": last_diff}


def facts_card(series, symbol, rs=None, config=None, *, source="facts"):
    """个股页 series → 纯事实卡片。

    series: {level: {"bars":[{ts,o,h,l,c}], "asOf":..., "indicators":{"chanlun":{9类}}}}
    rs: 可选的 {"rs":int,"rs1m":..,"rs3m":..,"rs12m":..}（全市场百分位，外部事实）
    config: 可选的 chanlun.json；给了才做逐根回放补 first_seen/evidence/zs_detail/diff
    返回固定 6 块：meta / anchor_price_map / cross_tf_equalities / timeframe_state / recent_events_diff / rs。
    不做模糊聚类（只按精确相等合并同价位），不造"共振"结论，不写形容词。
    """
    levels = [lv for lv in periods.order(list(series.keys())) if lv in series]
    meta = {"symbol": symbol, "levels": {}, "source": source,
            "configHash": _config_hash(config) if config else None,
            "engineVersion": "chanlun-pro-replica@a0f49c0"}
    anchors = {}          # price -> [source 标签]
    tf_state = {}
    zs_by_level = {}      # level -> (zd, zg) 活跃中枢，用于同构识别
    recent_diff = {}
    # 参考收盘取日线最新 close（每日收盘是卡片基准）；没有日线时退到最短可用周期。
    # 不能取周期排序的第一个（周线可能是上周已收盘旧值），否则全卡 close_zone 和阶梯距离都会套旧价。
    ref_lv = ("daily" if "daily" in levels and (series.get("daily") or {}).get("bars")
              else next((lv for lv in reversed(levels) if (series.get(lv) or {}).get("bars")), None))
    if ref_lv is None and levels:
        ref_lv = levels[-1]
    ref_bars = ((series.get(ref_lv) or {}).get("bars") or []) if ref_lv else []
    close_ref = _r2(ref_bars[-1]["c"]) if ref_bars else None

    def _ts_of(idx, bars):
        if 0 <= idx < len(bars) and bars[idx].get("ts"):
            return bars[idx]["ts"]
        return None

    for lv in levels:
        sd = series.get(lv) or {}
        bars = sd.get("bars") or []
        cl = (sd.get("indicators") or {}).get("chanlun") or {}
        n = len(bars)
        as_of_ts = sd.get("asOf")
        tz = as_of_ts[-6:] if isinstance(as_of_ts, str) and len(as_of_ts) >= 6 else None
        meta["levels"][lv] = {
            "asOfTs": as_of_ts, "tz": tz,
            "bars": n, "windowStart": _date_of(bars, 0),
            "close": _r2(bars[-1]["c"]) if n else None,
            "latestBar": ({k: _r2(bars[-1][k]) for k in ("o", "h", "l", "c")
                           if bars[-1].get(k) is not None} if n else None),
            "error": cl.get("error"),
        }
        if cl.get("error") or not n:
            tf_state[lv] = {"status": "no_data" if not n else "error"}
            continue
        # 逐根回放补事后可见事实（config 给了才算，否则标 mode=batch）
        rep = _replay_level(bars, config) if config else None
        first_seen = rep["first_seen"] if rep else {}
        bc_ev_map = rep["bc_evidence"] if rep else {}
        mmd_ref_map = rep["mmd_ref"] if rep else {}
        line_done = rep["line_done"] if rep else {}
        zs_detail = rep["zs_detail"] if rep else []
        diff = rep["last_diff"] if rep else {"added": [], "mutated": [], "removed": []}
        # 增量变更也原地翻译 + ISO 日期，不露裸 bar 下标/缩写
        recent_diff[lv] = {
            "mode": "replay" if rep else "batch",
            "added": [{"anchor_ts": _ts_of(x["anchor"], bars), "rule_tag": _translate_tag(x["text"])}
                      for x in diff["added"]],
            "removed": [{"anchor_ts": _ts_of(x["anchor"], bars), "rule_tag": _translate_tag(x["text"])}
                        for x in diff["removed"]],
            "mutated": [{"from_ts": _ts_of(x["from"], bars), "to_ts": _ts_of(x["to"], bars)}
                        for x in diff["mutated"]],
        }

        bis = cl.get("bis") or []
        xds = cl.get("xds") or []
        zss = cl.get("bi_zss") or []
        xd_zss = cl.get("xd_zss") or []
        mmds = cl.get("mmds") or []
        bcs = cl.get("bcs") or []

        # 活跃笔中枢（最后一个）：ZD/ZG 两角点，done 由 linestyle；回放补 DD/GG/笔数
        active_zs = None
        if zss:
            z = zss[-1]
            p0, p1 = z["points"]
            zd, zg = _r2(min(p0["price"], p1["price"])), _r2(max(p0["price"], p1["price"]))
            done = z.get("linestyle") == "0"
            detail = zs_detail[-1] if zs_detail else {}
            active_zs = {"zd": zd, "zg": zg, "done": done,
                         "dd": detail.get("dd"), "gg": detail.get("gg"),
                         "lines": detail.get("lines"),
                         "zg_locked": detail.get("zg_locked"),
                         "zg_cap": detail.get("zg_cap"),
                         "zd_locked": detail.get("zd_locked"),
                         "zd_cap": detail.get("zd_cap")}
            zs_by_level[lv] = (zd, zg)
            anchors.setdefault(zd, []).append(lv + ".active_zs.zd")
            anchors.setdefault(zg, []).append(lv + ".active_zs.zg")
            if detail.get("dd") is not None:
                anchors.setdefault(detail["dd"], []).append(lv + ".active_zs.dd")
            if detail.get("gg") is not None:
                anchors.setdefault(detail["gg"], []).append(lv + ".active_zs.gg")
        # 最近 1 个完成中枢（linestyle=="0"）的 ZD/ZG 边界，纳入价位阶梯
        for z in reversed(zss):
            if z.get("linestyle") == "0":
                p0, p1 = z["points"]
                anchors.setdefault(_r2(min(p0["price"], p1["price"])), []).append(
                    lv + ".last_done_zs.zd")
                anchors.setdefault(_r2(max(p0["price"], p1["price"])), []).append(
                    lv + ".last_done_zs.zg")
                break

        # 最后笔
        last_bi = None
        if bis:
            b = bis[-1]
            p0, p1 = b["points"]
            last_bi = {
                "dir": "up" if p1["price"] > p0["price"] else "down",
                "from": _r2(p0["price"]), "to": _r2(p1["price"]),
                "fromDate": _date_of(bars, p0["time"]),
                "toDate": _date_of(bars, p1["time"]),
                "done": b.get("linestyle") == "0",
            }
            anchors.setdefault(_r2(p1["price"]), []).append(lv + ".last_bi.end")

        # 活跃段中枢（xd_zss 最后一个）：ZD/ZG 边界
        active_xd_zs = None
        if xd_zss:
            z = xd_zss[-1]
            p0, p1 = z["points"]
            xd_zd, xd_zg = _r2(min(p0["price"], p1["price"])), _r2(max(p0["price"], p1["price"]))
            active_xd_zs = {"zd": xd_zd, "zg": xd_zg, "done": z.get("linestyle") == "0"}
            anchors.setdefault(xd_zd, []).append(lv + ".active_xd_zs.zd")
            anchors.setdefault(xd_zg, []).append(lv + ".active_xd_zs.zg")

        # close_zone：有限枚举 + 中枢内分位 + 距 ZG 百分比（纯算术，窄中枢高分位不视觉放大）
        close_zone = close_zone_of(close_ref, active_zs)

        # 规则文本前缀 → 回放线的 kind（与 chanlun_chart 的 line_type_map 反查）
        _PT_KIND = {"笔": "bi", "段": "xd", "走": "zsd", "趋": "zsd"}

        # 最近事件：带日期、翻译后的规则标签、价格、双时间戳、力度证据、显式截断
        def _events(items, kind):
            take = _TAGS_SHOW["mmds"] if kind == "mmd" else _TAGS_SHOW["bcs"]
            shown = items[-take:]
            out = []
            for x in shown:
                anchor = int(x["points"]["time"])
                fs = first_seen.get((anchor, kind))
                # 事件文本可能含多个线级别（如 笔:QS / 段:XD），任一未完成则 is_done=False
                kinds = [_PT_KIND[p] for p in _PT_KIND if p + ":" in (x["text"] or "")]
                dones = [line_done[(anchor, lk)] for lk in kinds
                         if (anchor, lk) in line_done]
                item = {
                    "anchor_ts": _ts_of(anchor, bars),
                    "date": _date_of(bars, anchor),
                    "rule_tag": _translate_tag(x["text"]),
                    "price": _r2(x["points"]["price"]),
                    "first_seen_ts": _ts_of(fs, bars) if fs is not None else None,
                    "lag_bars": (fs - anchor) if fs is not None else None,
                    "bars_ago": (n - 1 - anchor),
                    "is_done": (all(dones) if dones else None),
                }
                if kind == "mmd":
                    refs = [v for (a, _t), v in mmd_ref_map.items() if a == anchor]
                    item["ref_anchor"] = refs if refs else None
                if kind == "bc":
                    ev = [v for (a, _t), v in bc_ev_map.items() if a == anchor]
                    item["evidence"] = ev if ev else None
                out.append(item)
            return {
                "shown": len(shown), "total": len(items),
                "truncated": len(items) > take,
                "mode": "replay" if rep else "batch",
                "items": out,
            }

        mmd_ev, bc_ev = _events(mmds, "mmd"), _events(bcs, "bc")
        for x in mmds[-_TAGS_SHOW["mmds"]:]:
            anchors.setdefault(_r2(x["points"]["price"]), []).append(
                lv + ".mmd[" + _translate_tag(x["text"]) + "]")
        for x in bcs[-_TAGS_SHOW["bcs"]:]:
            anchors.setdefault(_r2(x["points"]["price"]), []).append(
                lv + ".bc[" + _translate_tag(x["text"]) + "]")

        def _paths(items, take):
            shown = items[-take:]
            return {
                "shown": len(shown), "total": len(items),
                "truncated": len(items) > take,
                "items": [
                    {"dir": "up" if b["points"][1]["price"] > b["points"][0]["price"] else "down",
                     "from": _r2(b["points"][0]["price"]), "to": _r2(b["points"][1]["price"]),
                     "fromDate": _date_of(bars, b["points"][0]["time"]),
                     "toDate": _date_of(bars, b["points"][1]["time"]),
                     "done": b.get("linestyle") == "0"}
                    for b in shown
                ],
            }

        strokes = _paths(bis, _TAGS_SHOW["bis"])
        xd_paths = _paths(xds, _TAGS_SHOW["xds"])

        tf_state[lv] = {
            "status": "ok", "active_zs": active_zs, "active_xd_zs": active_xd_zs,
            "last_bi": last_bi, "close_zone": close_zone,
            "strokes": strokes, "xd_strokes": xd_paths,
            "mmds": mmd_ev, "bcs": bc_ev,
            "counts": {"bis": len(bis), "xds": len(xds), "bi_zss": len(zss),
                       "xd_zss": len(xd_zss), "mmds": len(mmds), "bcs": len(bcs)},
        }

    # 分币级对齐：降序相邻价差 <= 0.01 归为一簇（如 11.13/11.12/11.11 全并到 11.13），
    # 代表价取簇内最高（降序首值），不是 ±1% 模糊聚类、不造"共振"结论。
    # 用「相邻差」而非「簇首差」，避免贪心吸收把中间价吃掉后漏掉后续 1 分钱价。
    merged = {}
    rep = None
    prev = None
    for price in sorted(anchors.keys(), reverse=True):
        if rep is not None and (prev - price) <= _PRICE_TOL + 1e-9:
            merged[rep].extend(anchors[price])
        else:
            rep = price
            merged[rep] = list(anchors[price])
        prev = price
    anchors = {p: sorted(set(s)) for p, s in merged.items()}

    # 价位阶梯：按价格降序，距 close 的绝对差和百分比（纯算术）
    # in_window = |dist_pct| <= 15%，前端默认只展开窗口内、远端折叠（数据不丢）
    ladder = []
    for price in sorted(anchors.keys(), reverse=True):
        srcs = sorted(set(anchors[price]))
        row = {"price": price, "sources": srcs}
        if close_ref is not None:
            row["dist_abs"] = _r2(price - close_ref)
            row["dist_pct"] = _r2((price - close_ref) / close_ref * 100) if close_ref else None
            row["in_window"] = (row["dist_pct"] is not None
                                and abs(row["dist_pct"]) <= _LADDER_WINDOW_PCT)
        else:
            row["in_window"] = True
        ladder.append(row)

    # 跨周期同构事实：只按精确相等合并，不造"共振"结论
    same_zs = {}
    for lv, pair in zs_by_level.items():
        same_zs.setdefault(pair, []).append(lv)
    identical_zs = [{"zd": k[0], "zg": k[1], "levels": sorted(v)}
                    for k, v in same_zs.items() if len(v) > 1]
    shared_prices = [{"price": p, "sources": sorted(set(s))}
                     for p, s in sorted(anchors.items(), reverse=True)
                     if len({x.split(".")[0] for x in s}) > 1]

    meta["closeRef"] = close_ref
    ref_meta = (meta["levels"].get(ref_lv) or {}) if ref_lv else {}
    meta["asOfTs"] = ref_meta.get("asOfTs")
    meta["tz"] = ref_meta.get("tz")
    meta["ladderWindowPct"] = _LADDER_WINDOW_PCT
    card = {
        "meta": meta,
        "anchor_price_map": ladder,
        "cross_tf_equalities": {"identical_active_zs": identical_zs,
                                "shared_price_anchors": shared_prices},
        "timeframe_state": tf_state,
        "recent_events_diff": recent_diff,
        "rs": rs,
    }
    return card


def build_level(level, symbols, config):
    """重建某周期缠论筛选用快照文件（原子写）。

    数据来源：L2 事实表（l2_out.read_fact_rows；与图上 bars 同一份 facts）。
    返回 {"level","symbols","asOf","path"}（asOf 取本周期快照里最新的 asOf，仅元信息）。
    """
    symbols_doc = {}
    latest = None
    for sym in symbols:
        rows = l2_out.read_fact_rows(level, sym)
        bars = bar_io.chart_bars(rows, time_key="asOf")
        daily_rows = rows if level == "daily" else l2_out.read_fact_rows("daily", sym)
        daily_last = daily_rows[-1] if daily_rows else {}
        st = level_state(bars, config,
                         close_ref=daily_last.get("close"),
                         atr_pct=daily_last.get("se_atr14_pct"))
        symbols_doc[sym] = st
        if st.get("asOf") and (latest is None or st["asOf"] > latest):
            latest = st["asOf"]
    doc = {
        "level": level,
        "generatedAt": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "asOf": latest,
        "symbols": symbols_doc,
    }
    path = l2_out.write_chanlun_screen(level, doc)
    return {"level": level, "symbols": len(symbols_doc),
            "asOf": latest, "path": path}


# 主波段周期推荐：默认锚点 daily/4h，2h 是允许下沉的底线；
# 60m/30m 只做区间套找扳机，绝不作为主波段周期。
BOX_ATR_MIN = 1.5
BOX_ATR_MAX = 4.0
LINES_MIN = 4
LINES_MAX = 8


def atr14_abs(close, atr_pct):
    """日线 close × ATR14% → ATR14 绝对值（价）。缺值返回 None。"""
    if close is None or atr_pct is None:
        return None
    return close * atr_pct / 100


def zs_qualified(d, atr14):
    """单周期活跃中枢是否「干净且宽度匹配日常波动」（3 条硬标准）。"""
    if not d or not atr14 or atr14 <= 0:
        return False
    lines = d.get("lines")
    if lines is None or lines < LINES_MIN or lines > LINES_MAX:
        return False
    if d.get("zg_locked") is not True or d.get("zd_locked") is not True:
        return False
    zg, zd = d.get("zg"), d.get("zd")
    if zg is None or zd is None:
        return False
    box_atr = (zg - zd) / atr14
    return BOX_ATR_MIN <= box_atr <= BOX_ATR_MAX
