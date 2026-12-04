"""从 L2 产出生成前端 data.json。只组装数据，不做判断。

输入：
  - L2 结果单（jsonl）：各标的的梯子、CD、涨跌等
  - concepts.json：概念 → 子类 → 成员
输出：
  - data.json：页面渲染需要的全部数据

为什么单独一个脚本（ADR-0004）：
  页面不该有硬编码数据。数据由这里统一生成，页面只负责渲染。
  以后加概念、改成员，只改 concepts.json，不改页面。
"""
import json
import os
import sys

import paths

ROOT = paths.ROOT


def load_l2(path):
    """读 L2 结果单，按标的聚合成 {symbol: {field: value}}"""
    out = {}
    names = {}
    if not os.path.exists(path):
        return out, names
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        r = json.loads(line)
        out.setdefault(r["symbol"], {})[r["field"]] = r["value"]
        names[r["symbol"]] = r["name"]
    return out, names


def load_concepts():
    p = os.path.join(ROOT, "l3-analysis", "concepts", "concepts.json")
    if not os.path.exists(p):
        return {}
    d = json.load(open(p, encoding="utf-8"))
    return {k: v for k, v in d.items() if not k.startswith("_")}


def build_stock(symbol, fields, names):
    """单只标的的页面数据"""
    f = fields
    close = f.get("close")
    bu, bd = f.get("蓝梯上沿"), f.get("蓝梯下沿")
    yu, yd = f.get("黄梯上沿"), f.get("黄梯下沿")
    if close is None or bu is None:
        return None
    # 位置：2=蓝梯上方 1=带内 0=下方
    pos = 2 if close > bu else (0 if close < bd else 1)
    # 蓝黄关系
    bm = (bu + bd) / 2
    ym = (yu + yd) / 2 if yu is not None and yd is not None else None
    by = None if ym is None else (1 if bm > ym else 0)
    return {
        "symbol": symbol.replace("US.", ""),
        "name": names.get(symbol, ""),
        "close": round(close, 2),
        "blueUp": round(bu, 2), "blueDn": round(bd, 2),
        "yellowUp": round(yu, 2) if yu else None,
        "yellowDn": round(yd, 2) if yd else None,
        "blueMid": round(bm, 2),
        "yellowMid": round(ym, 2) if ym else None,
        "position": pos,          # 2 上 / 1 带内 / 0 下
        "blueOverYellow": by,     # 1 蓝上 / 0 蓝下 / None 无黄梯
        "chg20": round(f.get("20日涨跌百分比") or 0, 2),
        "chg60": round(f.get("60日涨跌百分比") or 0, 2),
        "distHigh": round(f.get("距250日高点百分比") or 0, 2),
        "pct250": round(f.get("自身250日价格分位") or 0, 1),
        "cdBuy": int(f.get("CD抄底信号") or 0),
        "cdSell": int(f.get("CD卖出信号") or 0),
    }


def build_concepts(stocks_by_sym, concepts):
    """概念共振：概念 → 子类 → 级别 → 出信号成员数

    ⚠️ 当前只有日线数据，所以只输出日线一档。
    其他级别（30m/2h/4h/周）需要对应周期的 L2 产出，暂记缺口。
    """
    out = []
    for cname, cdef in concepts.items():
        for sub, members in cdef.get("subs", {}).items():
            total = len(members)
            buy = sum(1 for m in members if stocks_by_sym.get(m, {}).get("cdBuy") == 1)
            sell = sum(1 for m in members if stocks_by_sym.get(m, {}).get("cdSell") == 1)
            have = sum(1 for m in members if m in stocks_by_sym)
            out.append({
                "concept": cname,
                "sub": sub or None,
                "level": "日线",
                "members": total,
                "haveData": have,
                "buyHits": buy,
                "sellHits": sell,
            })
    return out


def main():
    req_id = sys.argv[1] if len(sys.argv) > 1 else "R-20261204-001"
    date = sys.argv[2] if len(sys.argv) > 2 else "2026-12-03"
    l2_path = paths.l2_data(date, req_id)
    fields_by_sym, names = load_l2(l2_path)
    concepts = load_concepts()

    # 补 close（L2 没输出 close 字段，从 L1 取）
    closes = {}
    for line in open(paths.l1_kline_jsonl(), encoding="utf-8"):
        r = json.loads(line)
        if r["field"] == "close":
            closes.setdefault(r["symbol"], {})[r["ts"]] = r["value"]
    for sym, f in fields_by_sym.items():
        cs = sorted(closes.get(sym, {}).items())
        if cs:
            f["close"] = cs[-1][1]

    stocks = []
    for sym, f in sorted(fields_by_sym.items()):
        s = build_stock(sym, f, names)
        if s:
            stocks.append(s)
    by_sym = {("US." + s["symbol"]): s for s in stocks}

    market = []
    for sym in ["US.SPY", "US.QQQ", "US.DIA", "US.IWM"]:
        s = by_sym.get(sym)
        if s:
            market.append({
                "symbol": s["symbol"], "name": s["name"],
                "close": s["close"], "blueUp": s["blueUp"], "blueDn": s["blueDn"],
                "breached": s["close"] < s["blueDn"],
                "position": s["position"],
                "blueOverYellow": s["blueOverYellow"],
            })

    breach = sum(1 for m in market if m["breached"])
    quota_pct = {0: 100, 1: 75, 2: 50, 3: 25, 4: 0}.get(breach, 0)

    data = {
        "date": date,
        "request": req_id,
        "market": market,
        "breachCount": breach,
        "quotaPct": quota_pct,
        "concepts": build_concepts(by_sym, concepts),
        "stocks": stocks,
        "gaps": [
            "只有日线；30分钟/2小时/4小时/周线的 CD 与梯子未接入",
            "观察池、持仓、账本需多日累积，当前为空",
            "概念共振只有日线一档",
        ],
    }
    out_path = os.path.join(ROOT, "l3-analysis", "trading-system", "mockup", "data.json")
    json.dump(data, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("[生成] %s" % out_path)

    # 同时把数据内联进 HTML —— file:// 下 fetch 会被 CORS 拦，双击打开必须靠内联
    html_path = os.path.join(ROOT, "l3-analysis", "trading-system", "mockup", "index.html")
    tpl_path = os.path.join(ROOT, "l3-analysis", "trading-system", "mockup", "gemini-v1.html")
    if os.path.exists(tpl_path):
        html = open(tpl_path, encoding="utf-8").read()
        payload = json.dumps(data, ensure_ascii=False)
        marker = "window.__DATA__ = null;"
        if marker in html:
            html = html.replace(marker, "window.__DATA__ = %s;" % payload, 1)
            # 内联后不需要再 fetch
            html = html.replace("document.addEventListener('DOMContentLoaded', loadData);",
                                "document.addEventListener('DOMContentLoaded', () => { applyData(); renderDailyView(); });", 1)
            html = html.replace("async function loadData() {", "function applyData() {", 1)
            # 去掉 fetch 段，改为直接用 window.__DATA__
            i = html.find("function applyData() {")
            j = html.find("const D = window.__DATA__;", i)
            html = html[:i] + "function applyData() {\n  const D = window.__DATA__;\n" + html[j + len("const D = window.__DATA__;"):]
            open(html_path, "w", encoding="utf-8").write(html)
            print("[生成] %s（数据已内联，可直接双击打开）" % html_path)

    print("  标的 %d | 大盘破位 %d/4 | 额度 %d%% | 概念行 %d"
          % (len(stocks), breach, quota_pct, len(data["concepts"])))


if __name__ == "__main__":
    main()
