#!/usr/bin/env python3
"""任意股票的完整缠论事实卡导出（离线只读，不联网、不下买卖结论）。

复用 L2 唯一 owner `chanlun_screen.facts_card` 生成 6 块纯事实，固定模板渲染成文本；
股票清单、输出路径、周期均由命令行指定，零硬编码标的。

用法：
  python3 agents/scripts/facts_card.py --symbols MU,MRVL,FSLY,HPE,EXTR
  python3 agents/scripts/facts_card.py --symbols US.MU,US.SPY --out output/context/foo.txt
  python3 agents/scripts/facts_card.py --symbols MU --levels weekly,daily,4h,60m
  python3 agents/scripts/facts_card.py --symbols MU --send     # 落盘并把文档发到 Discord

--send 时凭据读仓库根 .env（DISCORD_TOKEN / DISCORD_CHANNEL_ID），只写不回显。
"""
import argparse
import datetime
import glob
import json
import os
import sys
import urllib.error
import urllib.request
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ALL_LEVELS = ("weekly", "daily", "4h", "2h", "60m", "30m")
LVZH = {"weekly": "周线", "daily": "日线", "4h": "4小时", "2h": "2小时",
        "60m": "60分钟", "30m": "30分钟"}
DEFAULT_OUT = os.path.join(ROOT, "output", "context", "facts_cards.txt")


def _l2_imports():
    """返回 (l2_in, chanlun, chanlun_screen, cfg)，失败返回 None。
    移开 agents/scripts 自身目录以防 calendar.py 遮蔽标准库，再注入 L2 入口。"""
    here = os.path.dirname(os.path.abspath(__file__))
    saved = sys.path[:]
    sys.path[:] = [p for p in saved if os.path.abspath(p or ".") != here]
    try:
        # 顶部 import datetime/argparse 可能已把 agents/scripts/calendar.py 塞进 sys.modules，
        # 若被污染则清掉再加载标准库 calendar，避免 _strptime 读到假 calendar（无 day_abbr）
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


def _rs_map():
    """读最新 rs-history 快照 → {裸代码: 行dict}；无快照返回空 dict。"""
    files = sorted([p for p in glob.glob(os.path.join(ROOT, "l1-base", "data", "rs-history", "*.json"))
                    if not p.endswith(".meta.json")])
    if not files:
        return {}, "—"
    d = json.load(open(files[-1], encoding="utf-8"))
    cols = d.get("columns") or []
    idx = {c: i for i, c in enumerate(cols)}
    si = idx["symbol"]
    return ({r[si].split(".")[-1]: {c: r[i] for c, i in idx.items()}
             for r in (d.get("rows") or []) if r[si]},
            d.get("as_of_date") or "—")


def _p2(v):
    return "—" if v is None else "%.2f" % v


def _fmt(v, suf="", digits=1):
    if v is None:
        return "—"
    return (("%." + str(digits) + "f") % v) + suf if isinstance(v, float) else (str(v) + suf)


def _asof(v):
    try:
        return datetime.datetime.fromtimestamp(int(v) / 1000, datetime.timezone.utc).strftime("%Y-%m-%d")
    except Exception:
        return str(v or "—")


def _trunc(o):
    return "（共 %s 条，列最近 %s 条）" % (o.get("total"), o.get("shown")) if o and o.get("truncated") else ""


def _ev_text(o):
    items = (o or {}).get("items") or []
    if not items:
        return "无"
    out = []
    for x in items:
        s = "%s %s@%s" % (x.get("date") or "—", x.get("rule_tag"), _p2(x.get("price")))
        if x.get("is_done") is False:
            s += " [未完成]"
        if x.get("first_seen_ts"):
            s += " [首现 %s · 滞后 %s根 · 距今 %s根]" % (
                str(x["first_seen_ts"])[:16], x.get("lag_bars", "?"), x.get("bars_ago", "?"))
        ref = x.get("ref_anchor")
        if ref:
            s += " [关联中枢 " + "|".join("[%s,%s]" % (_p2(r.get("zd")), _p2(r.get("zg"))) for r in ref) + "]"
        ev = x.get("evidence")
        if ev:
            def _line(o):
                return "%s[%s,%s]" % (_p2(o.get("end")), _p2(o.get("min")), _p2(o.get("max"))) if o else ""
            def _seg(tag, bars, rng, summ, up, down, dif, dea):
                parts = [tag + "("]
                if bars is not None:
                    parts.append("%s根," % bars)
                if rng is not None:
                    parts.append("振幅%s%%," % _fmt(rng, "", 1))
                if summ is not None:
                    parts.append("MACD面积%s," % _fmt(summ, "", 1))
                if up is not None:
                    parts.append("红柱%s" % _fmt(up, "", 1))
                if down is not None:
                    parts.append(",绿柱%s" % _fmt(down, "", 1))
                if dif:
                    parts.append(",DIF" + _line(dif))
                if dea:
                    parts.append(",DEA" + _line(dea))
                return "".join(parts) + ")"
            s += " [力度 " + "|".join(
                "bc=%s %s vs %s" % (
                    e.get("bc"),
                    _seg("当前段", e.get("curr_bars"), e.get("curr_range_pct"),
                         e.get("curr_macd_hist_sum"), e.get("curr_macd_hist_up_sum"),
                         e.get("curr_macd_hist_down_sum"), e.get("curr_dif"), e.get("curr_dea")),
                    _seg("对比段", e.get("compare_bars"), e.get("compare_range_pct"),
                         e.get("macd_hist_sum"), e.get("macd_hist_up_sum"),
                         e.get("macd_hist_down_sum"), e.get("dif"), e.get("dea")))
                for e in ev) + "]"
        out.append(s)
    return "；".join(out)


def render(card, rs, levels):
    """6 块纯事实的固定模板渲染，零计算。"""
    L = []
    meta = card.get("meta") or {}
    L.append("== %s 缠论事实卡（纯事实，判定请自行给出）==" % meta.get("symbol"))
    if rs:
        L.append("RS 相对强度（全市场百分位）: %s · 1月 %s · 3月 %s · 12月 %s" % (
            _fmt(rs.get("rs_rating"), "", 0), _fmt(rs.get("rs_rating_1m"), "", 0),
            _fmt(rs.get("rs_rating_3m"), "", 0), _fmt(rs.get("rs_rating_12m"), "", 0)))
        L.append("  52周位置: 距52周高 %s%%（0=在最高，越大离高越远）· 高于52周低 %s%%" % (
            _fmt(rs.get("week_52_high_distance")), _fmt(rs.get("week_52_low_distance"))))
        cap = rs.get("market_cap_usd") or 0
        L.append("  市值 %.1f亿$ · ATR14日均波幅 %s%%（供 OCO 远端 Stop 留 1.5–2 倍）" % (
            cap / 1e8, _fmt(rs.get("se_atr14_pct"))))
    else:
        L.append("RS 相对强度: N/A（RS 快照无此票）")
    L.append("参考收盘 %s；asOf %s；来源 facts 表；configHash %s；引擎 %s。" % (
        _p2(meta.get("closeRef")), _asof(meta.get("asOfTs")),
        meta.get("configHash") or "—", meta.get("engineVersion") or "—"))
    L.append("")
    L.append("【价位阶梯】按价格降序，距参考收盘 %s 的绝对差/百分比:" % _p2(meta.get("closeRef")))
    for a in (card.get("anchor_price_map") or []):
        if a.get("in_window") is False:
            continue
        da, dp = a.get("dist_abs"), a.get("dist_pct")
        ds = "" if da is None else ("%+.2f / %+.2f%%" % (da, dp))
        L.append("  %s  %s  [%s]" % (_p2(a.get("price")), ds, "；".join(a.get("sources") or [])))
    L.append("")
    L.append("【跨周期数值相等】")
    eq = card.get("cross_tf_equalities") or {}
    for z in (eq.get("identical_active_zs") or []):
        L.append("  活跃中枢 [%s, %s] 数值相同: %s" % (
            _p2(z.get("zd")), _p2(z.get("zg")), "、".join(z.get("levels") or [])))
    for s in (eq.get("shared_price_anchors") or []):
        L.append("  价位 %s 来源: %s" % (_p2(s.get("price")), "；".join(s.get("sources") or [])))
    if not (eq.get("identical_active_zs") or []) and not (eq.get("shared_price_anchors") or []):
        L.append("  无")
    tf = card.get("timeframe_state") or {}
    mlv = meta.get("levels") or {}
    for lv in levels:
        if lv not in tf:
            continue
        st, m = tf[lv], mlv.get(lv) or {}
        L.append("")
        L.append("[%s] %s根 · asOf %s · 收盘 %s" % (
            LVZH.get(lv, lv), m.get("bars"), _asof(m.get("asOfTs")), _p2(m.get("close"))))
        if m.get("error"):
            L.append("  缠论算不出: " + str(m["error"]))
            continue
        if st.get("status") != "ok":
            L.append("  无K线")
            continue
        c = st.get("counts") or {}
        L.append("  笔%s / 线段%s / 笔中枢%s / 段中枢%s" % (
            c.get("bis"), c.get("xds"), c.get("bi_zss"), c.get("xd_zss")))
        az = st.get("active_zs")
        if az:
            lock = "ZG%s/ZD%s" % ("锁" if az.get("zg_locked") else "未锁",
                                  "锁" if az.get("zd_locked") else "未锁")
            cz = st.get("close_zone") or {}
            L.append("  活跃笔中枢 [%s, %s] %s · DD %s · GG %s · 构成笔数 %s · %s · 收盘位置 %s(%s%%) · 距ZG %s%%" % (
                _p2(az.get("zd")), _p2(az.get("zg")), "完成" if az.get("done") else "未完成",
                _p2(az.get("dd")), _p2(az.get("gg")), az.get("lines"), lock,
                cz.get("enum"), cz.get("pos_in_zs_pct"), _fmt(cz.get("dist_to_zg_pct"), "", 1)))
        axd = st.get("active_xd_zs")
        if axd:
            L.append("  活跃段中枢 [%s, %s] %s" % (
                _p2(axd.get("zd")), _p2(axd.get("zg")), "完成" if axd.get("done") else "未完成"))
        sk = st.get("strokes") or {}
        L.append("  笔路径" + _trunc(sk) + ":")
        for b in (sk.get("items") or []):
            L.append("    %s%s->%s (%s->%s) %s" % (
                "↑" if b.get("dir") == "up" else "↓", _p2(b.get("from")), _p2(b.get("to")),
                b.get("fromDate"), b.get("toDate"), "完成" if b.get("done") else "未完成"))
        xdsk = st.get("xd_strokes") or {}
        if xdsk.get("items"):
            L.append("  段路径" + _trunc(xdsk) + ":")
            for b in xdsk["items"]:
                L.append("    %s%s->%s (%s->%s) %s" % (
                    "↑" if b.get("dir") == "up" else "↓", _p2(b.get("from")), _p2(b.get("to")),
                    b.get("fromDate"), b.get("toDate"), "完成" if b.get("done") else "未完成"))
        L.append("  买卖点" + _trunc(st.get("mmds")) + ": " + _ev_text(st.get("mmds")))
        L.append("  背驰" + _trunc(st.get("bcs")) + ": " + _ev_text(st.get("bcs")))
    rd = card.get("recent_events_diff") or {}
    if rd:
        L.append("")
        L.append("【增量变更·最后一根相对前一根】")
        for lv in levels:
            d = rd.get(lv)
            if not d or d.get("mode") != "replay":
                continue
            a = [(x.get("rule_tag") or "—") + "@" + str(x.get("anchor_ts") or "—")[:16]
                 for x in (d.get("added") or [])]
            r = [(x.get("rule_tag") or "—") + "@" + str(x.get("anchor_ts") or "—")[:16]
                 for x in (d.get("removed") or [])]
            m = [str(x.get("from_ts") or "—")[:16] + "->" + str(x.get("to_ts") or "—")[:16]
                 for x in (d.get("mutated") or [])]
            L.append("  %s: added=%s；removed=%s；笔端点变更=%s" % (
                LVZH.get(lv, lv), ",".join(a) or "无", ",".join(r) or "无", ",".join(m) or "无"))
    return "\n".join(L)


def _send(path, symbols, rs_asof):
    """把文档作为附件发到 Discord，返回 (ok, msg)。凭据读 .env。"""
    sys.path.insert(0, os.path.join(ROOT, "common"))
    try:
        import envfile
        cfg = envfile.read()
    except Exception as e:
        return False, "读 .env 失败: %s" % e
    token, channel = cfg.get("DISCORD_TOKEN"), cfg.get("DISCORD_CHANNEL_ID")
    if not token or not channel:
        return False, ".env 缺 DISCORD_TOKEN / DISCORD_CHANNEL_ID"
    boundary = "----facts" + uuid.uuid4().hex
    content = "📄 缠论事实卡（%s，数据截止 %s）" % (" / ".join(symbols), rs_asof)
    payload = json.dumps({"content": content, "allowed_mentions": {"parse": []}},
                         ensure_ascii=False).encode("utf-8")
    raw = open(path, "rb").read()
    fname = os.path.basename(path)
    body = b"".join([
        ("--%s\r\nContent-Disposition: form-data; name=\"payload_json\"\r\n"
         "Content-Type: application/json\r\n\r\n" % boundary).encode("utf-8") + payload + b"\r\n",
        ("--%s\r\nContent-Disposition: form-data; name=\"files[0]\"; filename=\"%s\"\r\n"
         "Content-Type: text/plain; charset=utf-8\r\n\r\n" % (boundary, fname)).encode("utf-8") + raw + b"\r\n",
        ("--%s--\r\n" % boundary).encode("utf-8"),
    ])
    url = "https://discord.com/api/v10/channels/%s/messages" % channel
    req = urllib.request.Request(url, data=body, headers={
        "Content-Type": "multipart/form-data; boundary=" + boundary,
        "User-Agent": "DiscordBot (https://example.com, 1.0)",
        "Authorization": "Bot " + str(token),
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            resp = json.loads(r.read().decode("utf-8"))
            return True, "https://discord.com/channels/%s/%s/%s" % (resp.get("guild_id", "@me"), channel, resp.get("id"))
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read().decode("utf-8", "replace")).get("message", "")
        except Exception:
            detail = ""
        return False, "HTTP %d %s" % (exc.code, detail[:120])
    except Exception as e:
        return False, str(e)


def main(argv=None):
    ap = argparse.ArgumentParser(description="任意股票的完整缠论事实卡（chanlun-pro-replica）→ 文档")
    ap.add_argument("--symbols", required=True, help="股票代码，逗号分隔，如 MU,MRVL 或 US.MU,US.MRVL")
    ap.add_argument("--out", default=DEFAULT_OUT, help="输出文件路径（默认 output/context/facts_cards.txt）")
    ap.add_argument("--levels", default=",".join(ALL_LEVELS), help="周期，逗号分隔（默认六周期全量）")
    ap.add_argument("--send", action="store_true", help="落盘后把文档发到 Discord（凭据读 .env）")
    args = ap.parse_args(argv)

    levels = [x.strip() for x in args.levels.split(",") if x.strip()]
    bad = [x for x in levels if x not in ALL_LEVELS]
    if bad:
        raise SystemExit("未知周期 %s，可选 %s" % (bad, ",".join(ALL_LEVELS)))
    syms = []
    for x in args.symbols.split(","):
        x = x.strip()
        if not x:
            continue
        bare = x.split(".")[-1]
        code = "US." + bare if not x.startswith("US.") else x
        if code not in syms:
            syms.append(code)
    if not syms:
        raise SystemExit("--symbols 不能为空")

    imp = _l2_imports()
    if imp is None:
        raise SystemExit("L2 入口不可用，无法计算缠论事实卡")
    l2_in, chanlun, chanlun_screen, cfg = imp
    rs_idx, rs_asof = _rs_map()

    out = ["# 完整缠论事实卡（chanlun-pro-replica）", "",
           "> 标的：%s · 数据日 %s · 周期 %s · 由 L2 唯一 owner `chanlun_screen.facts_card` 生成，纯事实、不下买卖结论。" % (
               " / ".join(syms), rs_asof, "/".join(levels)), "",
           "【指标原理、数据边界与体检】以上缠论标注由逐根前缀实时计算，会随新 K 线重绘、事后补标或消失，"
           "不是固定历史事实，也不能当成确定买卖信号。未完成笔/未锁死边界仅作动态参考，"
           "已标「ZG已锁死/ZD已锁死」的区间视为静态主边界。",
           "机器分解只是「结合律/多义性」下的一种合法划分，并非唯一答案；美股大缺口可等价视为一段极强推动，"
           "且易造成包含关系吞掉真实极值——有附图时须以真实 K 线核验并简述一次常见引擎异常（自引用中枢框、"
           "跨断崖关联旧框、MACD 红绿柱极性异常、吞极值），不展开刷屏。",
           "数据边界（严禁脑补）：事实卡已在背驰力度证据中下发 MACD 黄白线（DIF/DEA）末端与区间数值，"
           "可据此判断黄白线相对零轴的位置；未下发均线数值及 1m/5m K 线，"
           "若缺失 RS/ATR14/成交量/半日市标记/net4% 或附图，仅注明假设口径，不反复免责。", ""]

    gaps = []
    for code in syms:
        bare = code.split(".")[-1]
        series = {}
        for lv in levels:
            doc = l2_in.kline_doc(code, lv)
            bars = (doc or {}).get("bars") or []
            if not bars:
                continue
            norm = [{"ts": b.get("date"), "o": b.get("open"), "h": b.get("high"),
                     "l": b.get("low"), "c": b.get("close")} for b in bars]
            series[lv] = {"bars": norm, "asOf": doc.get("last_time"),
                          "indicators": {"chanlun": chanlun.compute(norm, cfg)}}
        if not series:
            gaps.append(code)
            out += ["=" * 80, "", "== %s 无本地 K 线（无法生成事实卡，需先抓数）==" % code, ""]
            continue
        rs = rs_idx.get(bare) or {}
        rsd = {"rs": rs.get("rs_rating"), "rs1m": rs.get("rs_rating_1m"),
               "rs3m": rs.get("rs_rating_3m"), "rs12m": rs.get("rs_rating_12m"),
               "week52HighDist": rs.get("week_52_high_distance"),
               "week52LowDist": rs.get("week_52_low_distance"),
               "marketCapUsd": rs.get("market_cap_usd"), "atr14Pct": rs.get("se_atr14_pct")}
        card = chanlun_screen.facts_card(series, code, rs=rsd, config=cfg)
        out += ["=" * 80, "", render(card, rs if rs else None, levels), ""]

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="") as fh:
        fh.write("\n".join(out))
    print("写入 %s（%d 只，%d 行）" % (args.out, len(syms), len(out)))
    if gaps:
        print("无本地 K 线（标 N/A，未编）: " + ", ".join(gaps))
    if args.send:
        ok, msg = _send(args.out, syms, rs_asof)
        print("Discord: " + ("OK " + msg if ok else "FAIL " + msg))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
