#!/usr/bin/env python3
"""任意股票的完整缠论事实卡导出（默认离线只读；--fetch 先抓六周期 K 线，不下买卖结论）。

复用 L2 唯一 owner `chanlun_screen.facts_card` 生成 6 块纯事实，固定模板渲染成文本；
股票清单、输出路径、周期均由命令行指定，零硬编码标的。

用法：
  python3 agents/scripts/facts_card.py --symbols MU,MRVL,FSLY,HPE,EXTR
  python3 agents/scripts/facts_card.py --symbols US.MU,US.SPY --out agents/output/context/foo.txt
  python3 agents/scripts/facts_card.py --symbols MU --levels weekly,daily,4h,60m
  python3 agents/scripts/facts_card.py --symbols SOXX --fetch   # 自动抓六周期 K 线再生成
  python3 agents/scripts/facts_card.py --symbols MU --send      # 落盘并把文档发到 Discord

--fetch 复用 L3 executor.fetch 调 L1 kline.mjs（每个周期一次，默认六周期全抓）；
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
import _boot_agents
import periods

ALL_LEVELS = tuple(periods.order(periods.KNOWN))
DEFAULT_OUT = os.path.join(_boot_agents.OUTPUT_DIR, "context", "facts_cards.txt")


def _l2_imports():
    import _boot_agents
    import data_ctx
    import l2_in, chanlun, chanlun_screen
    return l2_in, chanlun, chanlun_screen, data_ctx.RoundContext().chanlun_config


def _rs_map():
    import l1_out
    dates = l1_out.rs_history_dates()
    if not dates:
        return {}, "—"
    with open(l1_out.rs_history_path(dates[-1]), encoding="utf-8") as f:
        d = json.load(f)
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


def _path_stats(b):
    parts = []
    if b.get("chg_pct") is not None:
        parts.append("%+.2f%%" % b["chg_pct"])
    if b.get("bars") is not None:
        parts.append("%d根" % b["bars"])
    if b.get("speed_pct_per_bar") is not None:
        parts.append("均速%+.2f%%/根" % b["speed_pct_per_bar"])
    return (" (" + "，".join(parts) + ")") if parts else ""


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


def render(card, levels):
    """6 块纯事实的固定模板渲染，零计算。"""
    L = []
    meta = card.get("meta") or {}
    L.append("== %s 缠论事实卡（纯事实，判定请自行给出）==" % meta.get("symbol"))
    rs = card.get("rs")
    if rs:
        L.append("RS 相对强度（全市场百分位）: %s · 1月 %s · 3月 %s · 12月 %s" % (
            _fmt(rs.get("rs"), "", 0), _fmt(rs.get("rs1m"), "", 0),
            _fmt(rs.get("rs3m"), "", 0), _fmt(rs.get("rs12m"), "", 0)))
        L.append("  52周位置: 距52周高 %s%%（0=在最高，越大离高越远）· 高于52周低 %s%%" % (
            _fmt(rs.get("week52HighDist")), _fmt(rs.get("week52LowDist"))))
        cap = rs.get("marketCapUsd") or 0
        L.append("  市值 %.1f亿$ · ATR14日均波幅 %s%%（供 OCO 远端 Stop 留 1.5–2 倍）" % (
            cap / 1e8, _fmt(rs.get("atr14Pct"))))
    else:
        L.append("RS 相对强度: N/A（RS 快照无此票）")
    L.append("参考收盘 %s；asOf %s；ATR14 %s；来源 K 线；configHash %s；引擎 %s。" % (
        _p2(meta.get("closeRef")), _asof(meta.get("asOfTs")),
        _p2(meta.get("atr14Abs")),
        meta.get("configHash") or "—", meta.get("engineVersion") or "—"))
    mlevels = meta.get("levels") or {}
    issues = []
    for lv in levels:
        if lv not in (card.get("timeframe_state") or {}):
            continue
        st = card["timeframe_state"][lv] or {}
        m = mlevels.get(lv) or {}
        if m.get("error"):
            issues.append("%s 缠论算不出" % periods.cn(lv))
        elif st.get("status") != "ok":
            issues.append("%s 无K线" % periods.cn(lv))
        elif m.get("staleVsDaily"):
            issues.append("%s 落后日线(%s)" % (
                periods.cn(lv), str((mlevels.get("daily") or {}).get("asOfTs") or "")[:10]))
    L.append("数据完整性：" + ("；".join(issues) if issues else "各周期齐全，无落后"))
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
            periods.cn(lv), m.get("bars"), _asof(m.get("asOfTs")), _p2(m.get("close"))))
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
            box = ("" if az.get("box_atr") is None
                   else " · 箱宽 %s×ATR14" % _p2(az.get("box_atr")))
            L.append("  活跃笔中枢 [%s, %s] %s · DD %s · GG %s · 构成笔数 %s · %s%s · 收盘位置 %s(%s%%) · 距ZG %s%%" % (
                _p2(az.get("zd")), _p2(az.get("zg")), "完成" if az.get("done") else "未完成",
                _p2(az.get("dd")), _p2(az.get("gg")), az.get("lines"), lock, box,
                cz.get("enum"), cz.get("pos_in_zs_pct"),
                _fmt(cz.get("dist_to_zg_pct"), "", 1)))
        axd = st.get("active_xd_zs")
        if axd:
            L.append("  活跃段中枢 [%s, %s] %s" % (
                _p2(axd.get("zd")), _p2(axd.get("zg")), "完成" if axd.get("done") else "未完成"))
        sk = st.get("strokes") or {}
        L.append("  笔路径" + _trunc(sk) + ":")
        for b in (sk.get("items") or []):
            L.append("    %s%s->%s%s (%s->%s) %s" % (
                "↑" if b.get("dir") == "up" else "↓", _p2(b.get("from")), _p2(b.get("to")),
                _path_stats(b), b.get("fromDate"), b.get("toDate"),
                "完成" if b.get("done") else "未完成"))
        xdsk = st.get("xd_strokes") or {}
        if xdsk.get("items"):
            L.append("  段路径" + _trunc(xdsk) + ":")
            for b in xdsk["items"]:
                L.append("    %s%s->%s%s (%s->%s) %s" % (
                    "↑" if b.get("dir") == "up" else "↓", _p2(b.get("from")), _p2(b.get("to")),
                    _path_stats(b), b.get("fromDate"), b.get("toDate"),
                    "完成" if b.get("done") else "未完成"))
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
                periods.cn(lv), ",".join(a) or "无", ",".join(r) or "无", ",".join(m) or "无"))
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
    ap.add_argument("--out", default=DEFAULT_OUT, help="输出文件路径（默认 agents/output/context/facts_cards.txt）")
    ap.add_argument("--levels", default=",".join(ALL_LEVELS), help="周期，逗号分隔（默认六周期全量）")
    ap.add_argument("--fetch", action="store_true", help="先经 L1 kline.mjs 抓取所选周期 K 线，再生成事实卡")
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

    if args.fetch:
        import executor
        result = executor.fetch(syms, levels)
        if not result.get("ok"):
            failed = ", ".join(str(x.get("level") if isinstance(x, dict) else x)
                               for x in (result.get("failed") or []))
            raise SystemExit("K 线抓取失败：%s（未生成事实卡）" % (failed or "未知周期"))
        print("K 线已抓取：%s（%d 个周期）" % ("/".join(levels), len(levels)))

    imp = _l2_imports()
    if imp is None:
        raise SystemExit("L2 入口不可用，无法计算缠论事实卡")
    l2_in, chanlun, chanlun_screen, cfg = imp
    rs_idx, rs_asof = _rs_map()

    import data_ctx
    import read_model
    ctx = data_ctx.RoundContext()
    prompt = read_model.facts_prompt_text(ctx, syms)

    out = [prompt, "", "# 完整缠论事实卡（chanlun-pro-replica）", "",
           "> 标的：%s · 数据日 %s · 周期 %s · 由 L2 唯一 owner `chanlun_screen.facts_card` 生成，纯事实、不下买卖结论。" % (
               " / ".join(syms), rs_asof, "/".join(levels)), ""]

    gaps = []
    for code in syms:
        bare = code.split(".")[-1]
        series = {}
        for lv in levels:
            doc = l2_in.kline_doc(code, lv)
            bars = (doc or {}).get("bars") or []
            if not bars:
                continue
            from bars import normalize_bars, chart_bars
            norm = chart_bars(normalize_bars(bars, lv), time_key="ts")
            series[lv] = {"bars": norm, "asOf": doc.get("last_time"),
                          "indicators": {"chanlun": chanlun.compute(norm, cfg)}}
        if not series:
            gaps.append(code)
            out += ["=" * 80, "", "== %s 无本地 K 线（无法生成事实卡，需先抓数）==" % code, ""]
            continue
        rs = rs_idx.get(bare) or {}
        atr14_pct = rs.get("se_atr14_pct")
        if atr14_pct is None and "daily" in series:
            from indicators import atr_pct_series
            daily_bars = series["daily"]["bars"]
            atr_values = atr_pct_series(
                [b["h"] for b in daily_bars],
                [b["l"] for b in daily_bars],
                [b["c"] for b in daily_bars], 14)
            atr14_pct = atr_values[-1] if atr_values else None
        daily_series = series.get("daily") or {}
        rsd = {"rs": rs.get("rs_rating"), "rs1m": rs.get("rs_rating_1m"),
               "rs3m": rs.get("rs_rating_3m"), "rs12m": rs.get("rs_rating_12m"),
               "rsAsOf": rs_asof if rs else None,
               "week52HighDist": rs.get("week_52_high_distance"),
               "week52LowDist": rs.get("week_52_low_distance"),
               "week52AsOf": daily_series.get("asOf") if daily_series else None,
               "marketCapUsd": rs.get("market_cap_usd"), "atr14Pct": atr14_pct}
        has_rs = bool(rs) or bool(daily_series)
        card = chanlun_screen.facts_card(series, code, rs=rsd if has_rs else None,
                                         config=cfg, source="kline")
        out += ["=" * 80, "", render(card, levels), ""]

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
