#!/usr/bin/env python3
"""第二层（持续跟踪增量）+ 第三层（好位置当天触发提醒）简报，人工触发。

只读 output/context/winner_pool.json（background.py 的结构化候选池 list）与已落盘 K 线，
不解析 TXT、不落跨日状态文件、不联网、不自动跑、不下买卖结论。昨日状态由本地 K 线重放得到，
每天幂等自洽。触发时机由人决定（盘后手动跑一次）。

用法：
  python3 agents/scripts/daily_watch.py
  python3 agents/scripts/daily_watch.py --switch 主副全开    # 覆盖大盘开关档位
  python3 agents/scripts/daily_watch.py --pool <json> --out <路径>

开关档位：休眠档 / 仅开主门 / 主副全开。不带 --switch 时按 winner_pool.json 的 market 客观数字
推导并写明依据；档位只控制提醒展示，不替人做买卖判断。
"""
import argparse
import datetime
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_POOL = os.path.join(ROOT, "output", "context", "winner_pool.json")
DEFAULT_OUT = os.path.join(ROOT, "output", "context", "daily_watch.txt")


def _full_sym(sym):
    s = str(sym or "").strip()
    return s if "." in s else "US." + s


def _l2_imports():
    """返回 (l2_in, chanlun, chanlun_screen, cfg)，失败返回 None；先加载标准库 calendar 防遮蔽。"""
    here = os.path.dirname(os.path.abspath(__file__))
    saved = sys.path[:]
    sys.path[:] = [p for p in saved if os.path.abspath(p or ".") != here]
    try:
        cal = sys.modules.get("calendar")
        if cal is not None and not hasattr(cal, "day_abbr"):
            del sys.modules["calendar"]
        import calendar  # noqa: F401
        l2 = os.path.join(ROOT, "l2-compute")
        if l2 not in sys.path:
            sys.path.insert(0, l2)
        import l2_in, chanlun, chanlun_screen
        cfg_path = os.path.join(ROOT, "l3-analysis", "trading_system", "config", "chanlun.json")
        cfg = json.load(open(cfg_path, encoding="utf-8")) if os.path.exists(cfg_path) else {}
        return l2_in, chanlun, chanlun_screen, cfg
    except Exception:
        return None
    finally:
        sys.path[:] = saved


def _switch(market, override):
    """按客观数字推大盘开关档位，返回 (档位, 依据串)。判断权仍在人，可 --switch 覆盖。"""
    if override:
        return override, "人工指定"
    above = market.get("above_ma200_pct")
    dist = market.get("distribution_days")
    vix = market.get("vix")
    basis = ">MA200%% %s | 派发日 %s | VIX %s" % (
        "—" if above is None else "%.1f%%" % above,
        "—" if dist is None else dist, "—" if vix is None else "%.1f" % vix)
    if (above is not None and above < 30) or (dist is not None and dist >= 8) or (vix is not None and vix > 30):
        return "休眠档", basis
    if (above is not None and above >= 55) and (dist is not None and dist <= 3) and (vix is not None and vix < 20):
        return "主副全开", basis
    return "仅开主门", basis


def _classify(enum, dist_zg, atr14):
    """与 _chanlun_probe 同一套四分类口径，保证今/昨状态可直接比较。"""
    if enum == "above_zg" and dist_zg is not None and atr14 and dist_zg / atr14 > 2.0:
        return "延伸(远离ZG)"
    if enum == "above_zg":
        return "刚脱离ZG"
    if enum == "inside":
        return "首次横盘/回踩中枢"
    if enum == "below_zd":
        return "跌破中枢转弱"
    return enum or "—"


def _prev_state(l2_in, chanlun, chanlun_screen, cfg, sym, lv, atr14):
    """用本地 K 线去掉最后一根重放「昨日」四分类 state 与 enum；无数据返回 (None, None)。"""
    doc = l2_in.kline_doc(_full_sym(sym), lv)
    bars = (doc or {}).get("bars") or []
    if len(bars) < 2:
        return None, None
    norm = [{"ts": b.get("date"), "o": b.get("open"), "h": b.get("high"),
             "l": b.get("low"), "c": b.get("close")} for b in bars[:-1]]
    cl = chanlun.compute(norm, cfg)
    card = chanlun_screen.facts_card(
        {lv: {"bars": norm, "asOf": doc.get("last_time"), "indicators": {"chanlun": cl}}},
        _full_sym(sym), config=cfg
    )
    cz = ((card.get("timeframe_state") or {}).get(lv, {}).get("close_zone") or {})
    enum = cz.get("enum")
    return _classify(enum, cz.get("dist_to_zg_pct"), atr14), enum


def _bar_sign(l2_in, sym):
    """读日线最后两根：当日是否收阳、是否收跌、是否创 20 日新高、是否放量(量>前5日均量)。"""
    doc = l2_in.kline_doc(_full_sym(sym), "daily")
    bars = (doc or {}).get("bars") or []
    if len(bars) < 2:
        return {"up": False, "down": False, "new_high": False, "vol": False}
    cur = bars[-1]
    o, c = cur.get("open"), cur.get("close")
    hi20 = max((b.get("high") for b in bars[-21:-1] if b.get("high") is not None), default=None)
    v5 = [b.get("volume") for b in bars[-6:-1] if b.get("volume") is not None]
    vol = cur.get("volume")
    return {
        "up": bool(o is not None and c is not None and c > o),
        "down": bool(o is not None and c is not None and c < o),
        "new_high": bool(cur.get("high") is not None and hi20 is not None and cur["high"] > hi20),
        "vol": bool(vol and v5 and vol > sum(v5) / len(v5)),
    }


def _mmd_tags(s, lv, keys):
    tf_lv = ((s.get("chanlun") or {}).get("tf") or {}).get(lv) or {}
    return [m for m in (tf_lv.get("mmd0") or []) if any(k in str(m.get("tag") or "") for k in keys)]


def _fmt_num(v, suf="", d=2):
    return "—" if v is None else (("%." + str(d) + "f") % v) + suf


def main(argv=None):
    ap = argparse.ArgumentParser(description="第二层增量 + 第三层当天触发提醒（人工触发，读结构化 list）")
    ap.add_argument("--pool", default=DEFAULT_POOL, help="候选池结构化 list（默认 output/context/winner_pool.json）")
    ap.add_argument("--out", default=DEFAULT_OUT, help="简报输出路径（默认 output/context/daily_watch.txt）")
    ap.add_argument("--switch", choices=("休眠档", "仅开主门", "主副全开"), help="覆盖大盘开关档位")
    args = ap.parse_args(argv)

    if not os.path.exists(args.pool):
        raise SystemExit("找不到候选池 list %s，请先跑 background.py" % args.pool)
    with open(args.pool, encoding="utf-8") as fh:
        pool = json.load(fh)
    imp = _l2_imports()
    if imp is None:
        raise SystemExit("L2 入口不可用")
    l2_in, chanlun, chanlun_screen, cfg = imp

    sw, sw_basis = _switch(pool.get("market") or {}, args.switch)
    stocks = pool.get("stocks") or []

    # 缓存昨日状态与日线量价信号，避免第二/三层重复读盘与重算
    prev_cache = {}
    sign_cache = {}
    accel, rest, broken, risk = [], [], [], []

    for s in stocks:
        sym = s["symbol"]
        ch = s.get("chanlun") or {}
        if not (ch.get("has_k") or {}).get("daily"):
            continue
        today = ch.get("state")
        yd, yd_enum = _prev_state(l2_in, chanlun, chanlun_screen, cfg, sym, "daily", s.get("atr14"))
        sign = _bar_sign(l2_in, sym)
        prev_cache[sym] = (yd, yd_enum)
        sign_cache[sym] = sign
        near = ch.get("near_atr")

        # 结构走坏：只有当日新 3S/L3S（daily/4h）或 4h 跌破中枢 below_zd 才算真走坏；
        # 1S/2S/L2S 只是风险提示（背驰/反弹不过前高，未确认破位），单列、不与走坏混计
        sell3 = _mmd_tags(s, "daily", ("3S",)) + _mmd_tags(s, "4h", ("3S",))
        h4 = (ch.get("tf") or {}).get("4h") or {}
        h4_below = (h4.get("cz") or {}).get("enum") == "below_zd"
        if sell3 or h4_below:
            tag = sell3[0]["tag"].split(":")[-1] + " 0根前" if sell3 else "4h跌破ZD"
            broken.append((sym, tag))
        else:
            sell12 = _mmd_tags(s, "daily", ("1S", "2S")) + _mmd_tags(s, "4h", ("1S", "2S"))
            if sell12:
                risk.append((sym, sell12[0]["tag"].split(":")[-1]))

        # 开始加速：昨日横盘/刚脱离 → 今日刚脱离/延伸，且当日收阳或创新高；或今日首次上破锁死 ZG
        dcz = ((ch.get("tf") or {}).get("daily") or {}).get("cz") or {}
        dzs = ((ch.get("tf") or {}).get("daily") or {}).get("zs") or {}
        if yd in ("首次横盘/回踩中枢", "刚脱离ZG") and today in ("刚脱离ZG", "延伸(远离ZG)") \
                and yd != today and (sign["up"] or sign["new_high"]):
            accel.append((sym, "%s→%s" % (yd, today)))
        elif yd_enum is not None and yd_enum != "above_zg" \
                and dcz.get("enum") == "above_zg" \
                and dzs.get("zg_locked") and (sign["up"] or sign["new_high"]):
            accel.append((sym, "上破锁死ZG"))

        # 首次歇脚：昨日延伸 → 今日首次横盘/回踩 或 回到 ≤1.5×ATR 可盯区
        if yd == "延伸(远离ZG)" and (today == "首次横盘/回踩中枢" or (near is not None and 0 <= near <= 1.5)):
            rest.append((sym, _fmt_num(near, "×") if near is not None else today))

    # ---- 第三层：当天触发的 4 类提醒（强制 5 字段 + 失效线）----
    alerts = []

    def _add(sym, track, kind, gate, trigger, stop, note=""):
        alerts.append({"sym": sym, "track": "+".join(track), "kind": kind, "gate": gate,
                       "trigger": trigger, "stop": stop, "note": note})

    for s in stocks:
        sym = s["symbol"]
        ch = s.get("chanlun") or {}
        if not (ch.get("has_k") or {}).get("daily"):
            continue
        track = s.get("track") or []
        dtf = (ch.get("tf") or {}).get("daily") or {}
        h4tf = (ch.get("tf") or {}).get("4h") or {}
        dzs = dtf.get("zs") or {}
        h4zs = h4tf.get("zs") or {}
        dcz = dtf.get("cz") or {}
        near = ch.get("near_atr")
        yd, yd_enum = prev_cache.get(sym, (None, None))
        sign = sign_cache.get(sym) or {"up": False, "down": False, "new_high": False, "vol": False}

        # ① 2B / L2B 确认（主门）：daily/4h 当日新 2B/L2B；休眠档下只保留 daily 2B
        b2d = [(lv, m) for lv, m in (("daily", x) for x in _mmd_tags(s, "daily", ("2B", "L2B")))]
        b2h = [(lv, m) for lv, m in (("4h", x) for x in _mmd_tags(s, "4h", ("2B", "L2B")))]
        b2 = b2d if sw == "休眠档" else (b2d + b2h)
        if b2:
            lv, m = b2[0]
            zs_ref = dzs if lv == "daily" else h4zs
            stop = _fmt_num(zs_ref.get("dd") or zs_ref.get("zd"), "", 2)
            _add(sym, track, "2B/L2B确认", "主门",
                 "%s %s@%s" % (lv, m["tag"].split(":")[-1], _fmt_num(m.get("price"))),
                 "%s中枢DD/ZD %s" % (lv, stop))

        # ② 3B 确认（主门）：daily/4h 当日新 3B，同级别关联中枢 ZG 已锁死，收盘在 ZG 上方
        b3 = [("daily", x) for x in _mmd_tags(s, "daily", ("3B", "L3B"))] + \
             [("4h", x) for x in _mmd_tags(s, "4h", ("3B", "L3B"))]
        if b3 and sw != "休眠档":
            for lv, m in b3:
                zs_ref = dzs if lv == "daily" else h4zs
                cz_ref = dcz if lv == "daily" else (h4tf.get("cz") or {})
                if zs_ref.get("zg_locked") and cz_ref.get("enum") == "above_zg" and zs_ref.get("zg") is not None:
                    zg = zs_ref["zg"]
                    _add(sym, track, "3B确认", "主门",
                         "%s %s@%s · 中枢ZG %s" % (lv, m["tag"].split(":")[-1], _fmt_num(m.get("price")), _fmt_num(zg)),
                         "%s ZG %s" % (lv, _fmt_num(zg)))
                    break

        # ③ 回调到位（主门）：A/B/C 轨 + daily above_zg + 0<=near<=0.8 + 60m 未破位（非刚突破首日）
        if sw != "休眠档" and (set(track) & set("ABC")) and dcz.get("enum") == "above_zg" \
                and near is not None and 0 <= near <= 0.8 and yd_enum == "above_zg":
            m60 = (ch.get("tf") or {}).get("60m") or {}
            bc60 = [m["tag"].split(":")[-1] for m in (m60.get("bc0") or []) if any(k in m["tag"] for k in ("BI", "PZ"))]
            if (m60.get("cz") or {}).get("enum") != "below_zd":
                zg = dzs.get("zg")
                _add(sym, track, "回调到位", "主门",
                     "距ZG %s×ATR%s" % (_fmt_num(near, "", 1), " · 60m背驰(待核顶底)" + "/".join(bc60) if bc60 else ""),
                     "ZG %s" % _fmt_num(zg), "区间套预备")

        # ④ 紧缩中枢/旗形突破（副门）：昨日未在 ZG 上方 → 今日放量收阳突破锁死 ZG（0<=near<=1.5）
        if sw != "休眠档" and yd_enum is not None and yd_enum != "above_zg" \
                and dcz.get("enum") == "above_zg" and dzs.get("zg_locked") \
                and near is not None and 0 <= near <= 1.5 and sign["up"] and sign["vol"]:
            zg = dzs.get("zg")
            gate = "副门" if sw == "仅开主门" else "副门(全开)"
            note = "弱广度环境，谨慎/轻仓" if sw == "仅开主门" else ""
            _add(sym, track, "紧缩中枢/旗形突破", gate,
                 "放量收阳破ZG %s · %s×ATR" % (_fmt_num(zg), _fmt_num(near, "", 1)),
                 "突破框ZG %s" % _fmt_num(zg), note)

    # ---- 组简报 ----
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    L = ["# 每日增量与好位置提醒 · %s（数据日 %s）" % (now[:10], pool.get("as_of", "—")),
         "大盘开关：【%s】(%s) · 人工触发" % (sw, sw_basis), ""]
    L.append("## 一、第三层：今日触发提醒（%d 条）" % len(alerts))
    if not alerts:
        L.append("- 无（今日无新确认的买点/到位/突破）")
    else:
        order = {"主门": 0, "副门(全开)": 1, "副门": 2}
        for a in sorted(alerts, key=lambda x: (order.get(x["gate"], 9), x["kind"], x["sym"])):
            line = "- [%s · %s] %s (轨道%s) | %s | 失效线 %s" % (
                a["gate"], a["kind"], a["sym"], a["track"], a["trigger"], a["stop"])
            if a["note"]:
                line += " [%s]" % a["note"]
            L.append(line)
    L.append("")
    L.append("## 二、第二层：池内状态增量（仅列变化，静音未变）")
    L.append("- 🚀 开始加速 (%d): %s" % (len(accel), ", ".join("%s(%s)" % (a, b) for a, b in accel) or "无"))
    L.append("- 🧘 首次歇脚≤1.5×ATR (%d): %s" % (len(rest), ", ".join("%s(%s)" % (a, b) for a, b in rest) or "无"))
    L.append("- ⚠️ 结构走坏（3S/4h破ZD）(%d): %s%s" % (
        len(broken), ", ".join("%s(%s)" % (a, b) for a, b in broken[:12]) or "无",
        " …另%d只" % (len(broken) - 12) if len(broken) > 12 else ""))
    L.append("- △ 风险提示（1S/2S，未确认走坏）(%d): %s%s" % (
        len(risk), ", ".join("%s(%s)" % (a, b) for a, b in risk[:12]) or "无",
        " …另%d只" % (len(risk) - 12) if len(risk) > 12 else ""))
    L.append("- 🔄 池子进出: 新进 %s / 退出 %s" % (
        ", ".join(pool.get("new_in") or []) or "无", ", ".join(pool.get("dropped") or []) or "无"))
    L.append("")
    miss = [s["symbol"] for s in stocks if not ((s.get("chanlun") or {}).get("has_k") or {}).get("daily")]
    L.append("## 三、数据盲区")
    L.append("- 本地缺日线（未参与第二/三层判定）: %d/%d%s" % (
        len(miss), len(stocks), "（" + ", ".join(miss[:8]) + "…）" if miss else ""))
    L.append("- 买点/状态来自 chanlun_screen.facts_card 当日 bars_ago==0 与本地 K 线重放昨日；纯客观事实，非买卖结论。")

    text = "\n".join(L) + "\n"
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    print("写入 %s（%d 行）" % (args.out, len(L)))
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())