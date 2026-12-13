"""每日快照页：把一个读模型冻成可离线打开的单文件 HTML。

快照和在线页共用同一份前端渲染器：
- 数据由 read_model 生成，内嵌进 HTML；
- app.js 检测到 #snapshot-data 后进入静态模式，不请求后端、不写账本；
- 页面之间用 hash 路由跳转，所以仍然只有一个文件。

历史日永不覆盖：重跑昨天 = 用今天的代码篡改当时。
"""
import html
import json
import os
import sys

# 直接运行本文件时指向 trading_system 根目录；_boot_trading 负责依赖路径。
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _boot_trading  # noqa: E402,F401  sys.path 只在这里设一次

import data_ctx    # noqa: E402
import decide      # noqa: E402
import paths_l3 as paths  # noqa: E402
import read_model  # noqa: E402
import timeutil    # noqa: E402

# 快照体积上限。超了就跳过生成（不生成半份，也不静默写坏）。
#
# 2048 → 2560（2026-12-09 用户定）。原因：卡片折线改成固定 60 点后，
# 信号池 40 张卡 × 6 周期的 spark 序列变大，实测从 2007 KB 涨到 2113 KB，
# 卡在旧上限上。上限是"防打不开"的人为设定，不是硬约束——2560 KB 仍秒开。
#
# 2560 → 3072（2026-12-13）。原因：数据继续增长，实测 2654 KB 又卡在旧上限，
# generate() 跳过不生成，test_snapshot 全组读不到文件而失败。同样不是数据异常，
# 是上限定得比需求紧——3072 KB 仍秒开，留约 400 KB 余量。
#
# 调这个数之前先问：是数据真的太大，还是上限定得比需求紧？
MAX_KB = 3072
HERE = os.path.dirname(os.path.abspath(__file__))


def esc(v):
    return html.escape("" if v is None else str(v))


def _web_file(name):
    with open(os.path.join(HERE, "web", name), encoding="utf-8") as f:
        return f.read()


def _web_css():
    return _web_file("style.css")


def _web_js():
    return _web_file("app.js").replace("</script", "<\\/script")


def _payload(date):
    # 一张快照 = 一次请求：观察台 + 每个概念 + 每只票共用同一个上下文，
    # 否则"daily 算一轮、concept_detail 再算一轮"（同一天被算两遍）。
    # 静态快照 = 纯 REST 产物：构造时不加载 live 快照，display_* 自然走 REST。
    ctx = data_ctx.RoundContext(date, with_quotes=False)
    daily = read_model.daily(date, ctx)
    if "error" in daily:
        return daily

    health = read_model.health_payload(ctx)

    concepts = {}
    for c in daily.get("concepts") or []:
        name = c.get("concept")
        if not name:
            continue
        sub = c.get("sub") or ""
        try:
            # 成员行情不随概念详情复制：成员行只存状态 + byLevel，
            # 前端统一按 symbol 从 `daily.brief` 取（在线与静态同一份投影）。
            detail = read_model.concept_detail(name, sub or None, days=10,
                                               ctx=ctx, brief_rows=daily.get("brief"))
        except KeyError:
            detail = {"concept": name, "sub": sub, "summary": {}, "members": [],
                      "error": {"message": "快照里没有这个概念"}}
        concepts[name + "|" + sub] = detail

    stocks = {}
    for row in daily.get("brief") or []:
        sym = row.get("symbol")
        if not sym:
            continue
        level = row.get("level") or decide.default_level()
        # 摘要，不是整条序列：快照只需要最后一根，`stock()` 会把
        # 全历史铺成 6 条等长数组再丢掉——85 只票各来一遍。
        s = read_model.stock_facts(sym, level, ctx)
        if not s:
            continue
        stocks[sym] = {
            "symbol": sym, "level": level, "bars": [],
            "facts": {
                "ts": s["ts"], "o": s["o"], "h": s["h"],
                "l": s["l"], "c": s["c"], "chg": s["chg"],
                "blueUpper": s["blueUpper"], "blueLower": s["blueLower"],
                "cdBuyCount": s["cdBuyCount"], "cdSellCount": s["cdSellCount"],
            },
            "asOf": s["asOf"], "source": s["source"],
            "profile": read_model.company_profile(sym),
        }

    sources = sorted({m.get("source") for m in (daily.get("market") or [])
                      if m.get("source")})
    return {
        "date": daily.get("date") or date,
        "health": health,
        "daily": daily,
        "concepts": concepts,
        "stocks": stocks,
        "meta": {
            "generated": timeutil.now_iso(),
            "runId": daily.get("runId"),
            "paramsVersion": daily.get("paramsVersion"),
            "asOf": daily.get("asOf"),
            "scope": daily.get("scope"),
            "g3Passed": daily.get("g3Passed"),
            "sources": sources,
        },
    }


def render(payload):
    """payload → 单文件 HTML（CSS / JS / 数据全内联）。"""
    date = payload.get("date") or "—"
    data_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    data_json = data_json.replace("</", "<\\/")
    return """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>美股复盘终端 · %(date)s</title>
<style>%(css)s</style></head><body>
<header class="topbar">
  <div class="topbar-inner">
    <nav class="nav" aria-label="主导航">
      <a href="#/daily" data-nav="daily">观察台</a>
      <a href="#/ledger" data-nav="ledger">账本</a>
    </nav>
    <form class="jump" id="jump-form" autocomplete="off">
      <input id="jump-input" type="text" placeholder="跳转代码，如 US.QQQ" aria-label="跳转股票代码" spellcheck="false">
      <button class="btn btn-sm" type="submit">查看</button>
    </form>
    <div class="meta" id="meta" aria-live="polite"></div>
    <div id="datepick-slot" class="datepick-slot"></div>
    <div id="snapshot-slot" class="snapshot-slot"></div>
  </div>
</header>
<main id="view" class="view">
  <div class="loading">正在加载快照数据…</div>
</main>
<footer class="foot">
  <span>蓝梯 EMA(H,24)/EMA(L,23) · 黄梯 EMA(H,89)/EMA(L,90)</span>
  <span>模拟记账不下单 · 时间统一美东 ET</span>
  <span id="foot-status"></span>
  <span id="foot-src"></span>
</footer>
<script id="snapshot-data" type="application/json">%(data)s</script>
<script>%(js)s</script>
</body></html>""" % {
        "date": esc(date),
        "css": _web_css(),
        "data": data_json,
        "js": _web_js(),
    }


def existing_dates():
    d = paths.snapshots_dir()
    out = []
    for name in os.listdir(d):
        if name.endswith(".html") and name != "index.html" and len(name) == 15:
            out.append(name[:-5])
    return sorted(out)


def render_index(dates):
    items = []
    for date in reversed(dates):
        items.append('<tr><td><a href="./%s.html">%s</a></td></tr>' % (date, date))
    body = ("".join(items) if items
            else '<tr><td class="faint">还没有快照</td></tr>')
    return """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>快照索引</title><style>%(css)s</style></head><body><div class="view">
<section><div class="sec-head"><h2 class="sec-title">每日快照</h2>
<span class="sec-count">共 %(n)d 份 · 一天一份，历史永不覆盖</span></div>
<div class="tbl-wrap"><table><tbody>%(body)s</tbody></table></div></section>
</div></body></html>""" % {"css": _web_css(), "n": len(dates), "body": body}


def generate(date=None):
    """生成某天的快照。历史日已存在就跳过——**不覆盖**。"""
    today = timeutil.today()
    target = date or today
    if target > today:
        return {"date": target, "skipped": True,
                "reason": "未来日期不生成（今天是 %s）" % today,
                "path": None, "kb": 0}

    path = paths.snapshot_page(target)
    if os.path.exists(path) and target < today:
        return {"date": target, "skipped": True,
                "reason": "历史日已存在，不覆盖（改历史请手工删文件）",
                "path": paths.rel(path), "kb": 0}

    payload = _payload(target)
    if "error" in payload:
        return {"date": target, "skipped": True,
                "reason": payload["error"]["message"], "path": None, "kb": 0}

    html_text = render(payload)
    size = len(html_text.encode("utf-8"))
    if size > MAX_KB * 1024:
        return {"date": target, "skipped": True,
                "reason": "体积 %.0f KB 超过预算 %d KB" % (size / 1024, MAX_KB),
                "path": None, "kb": size / 1024}

    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(html_text)

    dates = existing_dates()
    with open(paths.snapshot_index(), "w", encoding="utf-8", newline="") as f:
        f.write(render_index(dates))

    return {"date": target, "skipped": False, "reason": "",
            "path": paths.rel(path), "kb": round(size / 1024, 1)}


def main():
    import argparse
    ap = argparse.ArgumentParser(description="生成每日快照页（历史日不覆盖）")
    ap.add_argument("--date", default=None, help="默认今天；历史日已存在会跳过")
    a = ap.parse_args()
    info = generate(a.date)
    if info["skipped"]:
        print("[跳过] %s：%s" % (info["date"], info["reason"]))
        return 0
    print("[生成] %s（%.1f KB）" % (info["path"], info["kb"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
