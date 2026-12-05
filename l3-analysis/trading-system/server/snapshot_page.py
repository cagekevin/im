"""每日快照页：把一个读模型冻成一张静态 HTML。

它是**产物**，不是投影。

三条硬约束（Plan5 §1.2）：
1. **单文件**：CSS / SVG 全内联，断网双击能开，发微信也能开。
2. **历史日永不覆盖**：重跑昨天 = 用今天的代码篡改当时。想改只能手工删文件——
   这是故意的摩擦，让"篡改历史"必须是一次有意识的动作。
3. **只搬不重算**：行情来自当日落盘 Fact，状态来自事件流，额度来自 params。
   这里不出现任何指标公式。

为什么单独一个文件、不叫 snapshot.py：
`l3-analysis/review-system/snapshot.py` 是 L3 六区快照（`快照_YYYY-MM-DD.json`，给分析用）。
两个都叫"快照"，`import snapshot` 取谁取决于 sys.path 顺序——那就是同名两份。

**为什么在 L3 的 server/（2026-12-05 两层修正）：**
它渲染的是 L3 的判定 + 依据，owner 是 L3，页面就该归 L3。
它 `import read_model`，两者都在 server/，放一起依赖方向干净。
L2 不该 import 它——消费者只需要产物（HTML）。
"""
import html
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_L2 = os.path.abspath(os.path.join(HERE, "..", "..", "..", "l2-processing"))
sys.path.insert(0, HERE)                     # server：read_model
sys.path.insert(0, os.path.dirname(HERE))    # trading-system：decide
sys.path.insert(0, _L2)                      # L2 根：constants / paths / timeutil
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "ledger"))  # L3 账本：events / writer

import constants  # noqa: E402
import decide     # noqa: E402
import paths_l3 as paths  # noqa: E402
import read_model  # noqa: E402
import timeutil   # noqa: E402

# 快照里只放这些。完整 K 线不进快照：20 只 × 5 周期 ≈ 6MB，手机直接卡死。
MAX_KB = 2048


def esc(v):
    return html.escape("" if v is None else str(v))


def num(v, digits=2):
    if v is None:
        return "—"
    try:
        return ("%." + str(digits) + "f") % float(v)
    except (TypeError, ValueError):
        return "—"


def money(v):
    if v is None:
        return "—"
    try:
        n = float(v)
    except (TypeError, ValueError):
        return "—"
    return ("−" if n < 0 else "") + "$" + ("{:,.0f}".format(abs(n)))


def pct(v):
    if v is None:
        return "—"
    try:
        n = float(v)
    except (TypeError, ValueError):
        return "—"
    return ("+" if n > 0 else "") + ("%.2f" % n) + "%"


def ts_cn(ts):
    if not ts:
        return "—"
    return ts[5:10] + " " + ts[11:16] + " ET"


CSS = """
*{box-sizing:border-box}
body{margin:0;background:#f6f7f9;color:#111827;font:14px/1.55 -apple-system,
BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB",sans-serif}
.wrap{max-width:760px;margin:0 auto;padding:14px 14px 40px}
.top{background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:12px 14px}
.top h1{margin:0 0 4px;font-size:17px;font-weight:650}
.top .sub{color:#6b7280;font-size:12.5px}
.kpi{display:flex;gap:14px;margin-top:10px;flex-wrap:wrap}
.kpi div{font-size:12px;color:#6b7280}
.kpi b{display:block;font-size:19px;color:#111827;font-weight:650}
h2{font-size:13px;color:#6b7280;font-weight:600;margin:20px 0 8px}
.card{background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:10px 12px;
margin-bottom:8px}
.row{display:flex;align-items:center;gap:8px}
.sym{font-weight:650}
.pos{margin-left:auto;font-size:12px;padding:1px 7px;border-radius:999px}
.p2{background:#ecfdf5;color:#047857}.p1{background:#f3f4f6;color:#4b5563}
.p0{background:#fef2f2;color:#b91c1c}
.nums{display:flex;gap:12px;font-size:12px;color:#6b7280;margin-top:6px;flex-wrap:wrap}
.nums b{color:#111827;font-weight:600}
.empty{background:#fff;border:1px dashed #e5e7eb;border-radius:10px;padding:18px;
text-align:center;color:#6b7280;font-size:13px}
.empty b{display:block;color:#111827;margin-bottom:3px}
table{width:100%;border-collapse:collapse;background:#fff;
border:1px solid #e5e7eb;border-radius:10px;overflow:hidden}
th,td{padding:7px 10px;text-align:left;font-size:12.5px;border-bottom:1px solid #e5e7eb}
th{background:#fafafa;color:#6b7280;font-weight:500}
tr:last-child td{border-bottom:0}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
.up{color:#16a34a}.down{color:#dc2626}.mut{color:#6b7280}.faint{color:#9ca3af}
.nav{display:flex;justify-content:space-between;margin-top:24px;font-size:13px}
.nav a{color:#2563eb;text-decoration:none}
.foot{margin-top:22px;color:#6b7280;font-size:12px;line-height:1.7;
border-top:1px solid #e5e7eb;padding-top:10px;
/* 数据来源是一长串路径：break-all 会把 l1-base/data 从中间劈开，
   读起来像乱码。改成按斜杠断行 + 限宽，一行不超过 90 字。 */
overflow-wrap:anywhere;max-width:64em}
.legend{display:flex;gap:12px;font-size:12px;color:#6b7280;margin:6px 0 0}
.legend i{display:inline-block;width:12px;height:2px;margin-right:4px;vertical-align:middle}
"""


def _mini_svg(close, up, dn):
    """迷你梯子：一条带 + 一个收盘点。约 0.3KB/张。

    完整蜡烛图只在系统里看——快照是"扫一眼"，不是"深挖某只票"。
    """
    lo = min(dn, close)
    hi = max(up, close)
    span = (hi - lo) or 1.0
    y = lambda v: 26 - (v - lo) / span * 20 - 3
    pos_color = "#16a34a" if close > up else ("#dc2626" if close < dn else "#6b7280")
    return (
        '<svg width="120" height="30" viewBox="0 0 120 30">'
        '<rect x="2" y="%s" width="116" height="%s" fill="#eff6ff" stroke="#bfdbfe"/>'
        '<line x1="2" x2="118" y1="%s" y2="%s" stroke="#2563eb" stroke-width="1"/>'
        '<line x1="2" x2="118" y1="%s" y2="%s" stroke="#2563eb" stroke-width=".7" opacity=".6"/>'
        '<circle cx="60" cy="%s" r="2.8" fill="%s"/>'
        '</svg>'
        % (y(up), max(1.0, y(dn) - y(up)),
           y(up), y(up), y(dn), y(dn), y(close), pos_color)
    )


def _market_block(payload):
    rows = []
    for m in payload.get("market") or []:
        pos = {2: "站上", 1: "带内", 0: "跌破"}.get(m["position"], "?")
        rows.append(
            '<div class="card"><div class="row"><span class="sym">%s</span>'
            '<span class="pos p%d">%s</span></div>%s'
            '<div class="nums"><span>收 <b>%s</b></span><span>上 <b>%s</b></span>'
            '<span>下 <b>%s</b></span></div></div>'
            % (esc(m["symbol"].replace("US.", "")), m["position"], pos,
               _mini_svg(m["close"], m["blueUp"], m["blueDn"]),
               num(m["close"]), num(m["blueUp"]), num(m["blueDn"])))
    return "".join(rows)


def _watch_block(payload):
    wl = payload.get("watchlist") or []
    if not wl:
        return ('<div class="empty"><b>观察池为空</b>CD 触发才会入池。'
                '事件流 %d 条。</div>' % (payload.get("eventsCount") or 0))
    out = []
    for w in wl:
        out.append(
            '<div class="card"><div class="row"><span class="sym">%s</span>'
            '<span class="mut">%s</span><span class="pos p1">%s</span></div>'
            '<div class="nums"><span>CD %s</span><span>入池 %s 天</span>'
            '<span>现价 <b>%s</b></span><span>上沿 %s</span>'
            '<span>距上沿 %s</span></div></div>'
            % (esc(w["symbol"].replace("US.", "")), esc(w["level"]),
               esc(w.get("reasonText") or "观察中"),
               esc((w.get("cdDate") or "")[5:]), esc(w.get("days")),
               num(w.get("close")), num(w.get("blueUpper")),
               pct(w.get("distBlueUpper"))))
    return "".join(out)


# 原因码 → 人话。只做翻译，不在这里新增或删改原因码（唯一 owner 是 decide.REASONS）
SKIP_CN = dict(decide.REASONS, **{
    "quota_insufficient": "额度不足",
    "concept_limit": "同概念已满",
    "no_cash": "现金不足",
})
DECISION_REASONS = read_model.DECISION_REASONS


def _actions_block(payload):
    a = payload.get("actions") or {}
    opens, closes, skips = a.get("open") or [], a.get("close") or [], a.get("skipped") or []
    # skipped 的三种口径必须分开说，混成一张"放弃原因"表会骗人：
    #   · 被放弃（钱/概念）  → 有名字、有排序、有剩余额度
    #   · 没资格（not_in_pool 等）→ 不是"放弃"，是"本来就不该开"
    #   · 过期               → 数据没到
    abandon = [s for s in skips if s["reason"] in DECISION_REASONS]
    other = [s for s in skips if s["reason"] not in DECISION_REASONS]
    detail_all = a.get("skippedDetail") or []
    detail = [x for x in detail_all if x.get("reason") in DECISION_REASONS]
    if not (opens or closes or skips):
        return '<div class="empty">今天没有动作：既没有要平的，也没有可开的。</div>'

    out = []
    for x in opens:
        out.append('<div class="card"><div class="row"><span class="sym">开 %s</span>'
                   '<span class="mut">%s</span><span class="pos p2">%s</span></div>'
                   '<div class="nums"><span>价格 <b>%s</b></span><span>%s</span></div></div>'
                   % (esc(x["symbol"].replace("US.", "")), esc(x["level"]),
                      esc(x.get("concept") or ""), num(x.get("price")),
                      esc(x.get("detail") or "")))
    for x in closes:
        out.append('<div class="card"><div class="row"><span class="sym">平 %s</span>'
                   '<span class="mut">%s</span><span class="pos p0">跌破下沿</span></div>'
                   '<div class="nums"><span>价格 <b>%s</b></span><span>%s</span></div></div>'
                   % (esc(x["symbol"].replace("US.", "")), esc(x["level"]),
                      num(x.get("price")), esc(x.get("detail") or "")))
    if abandon:
        out.append(
            '<table><thead><tr><th>放弃原因</th><th class="n">只数</th></tr></thead><tbody>'
            + "".join('<tr><td>%s</td><td class="n">%d</td></tr>'
                      % (esc(SKIP_CN.get(s["reason"], s["reason"])), s["count"]) for s in abandon)
            + "</tbody></table>")
    if other:
        out.append(
            '<table><thead><tr><th>未开的原因（不是放弃）</th><th class="n">只数</th>'
            '</tr></thead><tbody>'
            + "".join('<tr><td>%s</td><td class="n">%d</td></tr>'
                      % (esc(SKIP_CN.get(s["reason"], s["reason"])), s["count"]) for s in other)
            + "</tbody></table>")

    # PRD「放弃了哪几只」：名字必须看得见，只给个数等于没回答。
    # 名单直接来自 Decision，不在这里再按额度/概念重算一遍。
    if detail:
        out.append(
            '<table><thead><tr><th>放弃的标的</th><th>级别</th><th>原因</th>'
            '<th class="n">排序</th><th class="n">剩余额度</th></tr></thead><tbody>'
            + "".join(
                '<tr><td class="sym">%s</td><td>%s</td><td>%s</td><td class="n">%s</td>'
                '<td class="n">%s</td></tr>'
                % (esc(x["symbol"].replace("US.", "")), esc(x["level"]),
                   esc(SKIP_CN.get(x["reason"], x["reason"])),
                   esc(x.get("rank") if x.get("rank") is not None else "—"),
                   num(x.get("quotaRemain")))
                for x in detail)
            + "</tbody></table>")
    return "".join(out)


def _concept_block(payload):
    cs = payload.get("concepts") or []
    if not cs:
        return ""
    total = sum(c["members"] for c in cs)
    have = sum(c["haveData"] for c in cs)
    if have == 0:
        return ('<div class="empty"><b>这些成员都不在行情范围内</b>'
                '%d 个概念成员，没有一个在本次扫描范围里，命中数必然是 0。'
                '<br>不是“今天没共振”，是“没数据”。</div>' % total)
    rows = "".join(
        '<tr><td>%s</td><td class="mut">%s</td><td class="n">%d</td>'
        '<td class="n">%d</td><td class="n">%d</td><td class="n">%d</td></tr>'
        % (esc(c["concept"]), esc(c.get("sub") or "—"), c["members"],
           c["haveData"], c["buyHits"], c["sellHits"]) for c in cs)
    return ('<table><thead><tr><th>概念</th><th>子类</th><th class="n">成员</th>'
            '<th class="n">有数据</th><th class="n">抄底</th><th class="n">卖出</th>'
            '</tr></thead><tbody>%s</tbody></table>' % rows)


def _anomaly_block(payload):
    an = payload.get("anomalies") or []
    if not an:
        return '<div class="empty">无异常</div>'
    rows = "".join(
        '<tr><td class="mut">%s</td><td>%s</td></tr>'
        % (esc(a["kind"]), esc((a.get("symbol") or "") + " " + (a.get("detail") or "")))
        for a in an)
    return ('<table><thead><tr><th>类型</th><th>说明</th></tr></thead>'
            '<tbody>%s</tbody></table>' % rows)


def render(payload, prev_date=None, next_date=None):
    """payload → 完整 HTML 字符串（单文件）。"""
    date = payload.get("date") or "—"
    as_of = ts_cn(payload.get("asOf"))
    breach = payload.get("breachCount")
    quota = payload.get("quotaPct")

    nav_prev = ('<a href="./%s.html">← %s</a>' % (prev_date, prev_date)
                if prev_date else "<span></span>")
    nav_next = ('<a href="./%s.html">%s →</a>' % (next_date, next_date)
                if next_date else "<span></span>")

    sources = sorted({m.get("source") for m in (payload.get("market") or [])
                      if m.get("source")})
    # 一行一个来源。原来是顿号连成一行，1280 宽下一行 126 字、手机上要折 5 行，
    # 而且路径从中间劈开（l1-base/data/kline/daily/US.DIA.json 断成两截）。
    # 路径本来就是一条一条的，摆成列表最省眼。
    src_line = ("<br>".join(esc(x) for x in sources) if sources
                else "（无行情数据）")

    return """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%(date)s · 蓝黄梯子快照</title>
<style>%(css)s</style></head><body><div class="wrap">

<div class="top">
  <h1>%(date)s 收盘快照</h1>
  <div class="sub">数据截止 %(asof)s · 参数 %(pv)s · 只记账不下单</div>
  <div class="kpi">
    <div>破位<b>%(breach)s/4</b></div>
    <div>额度<b>%(quota)s</b></div>
    <div>可开<b>%(canopen)d</b></div>
    <div>持仓<b>%(pos)d</b></div>
    <div>异常<b>%(anom)d</b></div>
  </div>
</div>

<h2>大盘</h2>
%(market)s

<h2>观察池</h2>
%(watch)s

<h2>今日动作</h2>
%(actions)s

<h2>概念（今日 CD）</h2>
%(concepts)s

<h2>异常（只显示，不处理）</h2>
%(anomalies)s

<div class="nav">%(nav_prev)s%(nav_next)s</div>

<div class="foot">
  生成时间 %(gen)s · 运行 %(run)s<br>
  数据来源 %(src)s<br>
  本页冻结于生成时刻。历史页永不覆盖——用今天的代码重画昨天，就是用后见之明伪造当时。
</div>

</div></body></html>""" % {
        "date": esc(date),
        "css": CSS,
        "asof": esc(as_of),
        "pv": esc(payload.get("paramsVersion") or "—"),
        "breach": esc(breach if breach is not None else "—"),
        "quota": (num(quota, 0) + "%") if quota is not None else "—",
        "canopen": sum(1 for w in (payload.get("watchlist") or [])
                       if w.get("action") == "open"),
        "pos": len(payload.get("positions") or []),
        "anom": len(payload.get("anomalies") or []),
        "market": _market_block(payload),
        "watch": _watch_block(payload),
        "actions": _actions_block(payload),
        "concepts": _concept_block(payload),
        "anomalies": _anomaly_block(payload),
        "nav_prev": nav_prev,
        "nav_next": nav_next,
        "gen": esc(timeutil.now_iso()),
        "run": esc(payload.get("runId") or "—"),
        "src": src_line,   # 已在上面逐条 esc 过
    }


def existing_dates():
    d = paths.snapshots_dir()
    out = []
    for name in os.listdir(d):
        if name.endswith(".html") and name != "index.html" and len(name) == 15:
            out.append(name[:-5])
    return sorted(out)


def render_index(dates):
    """索引页：一行一天，按月分组。每次遍历文件名重建，不解析老 HTML。"""
    items = []
    for date in reversed(dates):
        items.append('<tr><td><a href="./%s.html">%s</a></td></tr>' % (date, date))
    body = ("".join(items) if items
            else '<tr><td class="faint">还没有快照</td></tr>')
    return """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>快照索引</title><style>%(css)s</style></head><body><div class="wrap">
<div class="top"><h1>每日快照</h1>
<div class="sub">共 %(n)d 份 · 一天一份，历史永不覆盖</div></div>
<h2>全部</h2>
<table><tbody>%(body)s</tbody></table>
<div class="foot">由 snapshot_page.py 重建索引（只遍历文件名，不解析老页面）。</div>
</div></body></html>""" % {"css": CSS, "n": len(dates), "body": body}


def generate(date=None):
    """生成某天的快照。历史日已存在就跳过——**不覆盖**。"""
    today = timeutil.today()
    target = date or today

    # 未来日期必须拒绝。`daily(future)` 会走"现算"分支，拿今天的数据
    # 生成一份标着明天日期的快照——那是拿今天的盘面伪造未来。
    if target > today:
        return {"date": target, "skipped": True,
                "reason": "未来日期不生成（今天是 %s）" % today,
                "path": None, "kb": 0}

    path = paths.snapshot_page(target)
    if os.path.exists(path) and target < today:
        return {"date": target, "skipped": True,
                "reason": "历史日已存在，不覆盖（改历史请手工删文件）",
                "path": paths.rel(path), "kb": 0}

    payload = read_model.daily(target)
    if "error" in payload:
        return {"date": target, "skipped": True,
                "reason": payload["error"]["message"], "path": None, "kb": 0}

    dates = existing_dates()
    prev_date = max([d for d in dates if d < target], default=None)
    next_date = min([d for d in dates if d > target], default=None)

    html_text = render(payload, prev_date, next_date)
    size = len(html_text.encode("utf-8"))
    if size > MAX_KB * 1024:
        return {"date": target, "skipped": True,
                "reason": "体积 %.0f KB 超过预算 %d KB" % (size / 1024, MAX_KB),
                "path": None, "kb": size / 1024}

    # newline="" 关掉平台换行转换。产物要跨平台字节一致——
    # 否则 Windows 跑一次就整文件变 CRLF，diff 里看不出真改动。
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
