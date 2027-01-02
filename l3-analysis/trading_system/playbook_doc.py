"""交易剧本电脑端完整 HTML 的唯一 owner。

网站 `GET /playbook/{symbol}` 与离线出图脚本 `agents/scripts/playbook_image.py` 共用这份渲染：
纯字符串拼接，不 import 任何运行时模块；`chart_pngs` 是可选的内嵌 K 线图 PNG 字节列表
（网站路由不带图，离线出图会传同次渲染的图表）。
"""
import base64
import html


def _h(x):
    return html.escape(str(x if x is not None else ""), quote=True)


def _scene_levels(p, *roles):
    return [lv for lv in (p.get("price_levels") or [])
            if isinstance(lv, dict) and any(r in (lv.get("roles") or []) for r in roles)]


def _scene_stop_text(p):
    for lv in _scene_levels(p, "stop"):
        return lv.get("note") or str(lv.get("price", ""))
    return ""


def _level_row_cells(row):
    lock_txt = str(row.get("lock", "双锁") or "双锁")
    return [str(row.get("tf", "")), str(row.get("box", "")), lock_txt,
            str(row.get("posLabel", "")), str(row.get("note", ""))]


_HTML_CSS = """
*{box-sizing:border-box}
body{margin:0;background:#eef2f6;color:#0f172a;font:14px/1.65 -apple-system,BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif}
.page{max-width:1120px;margin:0 auto;padding:20px}
.box{background:#fff;border:1px solid #dde5ee;border-radius:12px;padding:16px;margin-top:14px}
.hd{display:flex;gap:16px;justify-content:space-between}
.hd-top{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.ticker{background:#0f172a;color:#fff;font-weight:700;border-radius:7px;padding:2px 10px;font-size:15px}
.session{background:#fffbeb;border:1px solid #fcd34d;color:#b45309;border-radius:999px;padding:1px 10px;font-size:12px;font-weight:600}
h1{font-size:21px;line-height:1.4;margin:8px 0 4px}
.bias{color:#334155;font-weight:600;font-size:13px}
.asof{color:#64748b;font-size:12px;margin-top:4px}
.hd-r{text-align:right;flex:none}
.close{font-size:34px;font-weight:700;line-height:1.15}
.close-lbl{color:#64748b;font-size:12px}
.box h2{font-size:12px;color:#64748b;font-weight:600;margin:0 0 6px}
.box h2.sec{font-size:15px;color:#0f172a;font-weight:700;display:flex;align-items:center;gap:10px;margin:0 0 10px}
.box h2.sec .hint{font-size:12px;color:#64748b;font-weight:400}
.verdict{background:#f1f5f9;border-left:4px solid #0f172a}
.verdict p{margin:0;font-weight:600}
.skip{background:#f8fafc;border-color:#94a3b8}
.skip p{margin:0;color:#334155;font-size:13px}
.grid2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
@media(max-width:820px){.grid2{grid-template-columns:1fr}}
.card{border:1px solid #dde5ee;border-top:4px solid #2563eb;border-radius:10px;padding:12px 14px;background:#fff}
.card.long{border-top-color:#059669}
.card.short{border-top-color:#dc2626}
.card.watch{border-top-color:#2563eb}
.card-top{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:6px}
.rank{background:#0f172a;color:#fff;border-radius:6px;font-weight:700;padding:0 7px;font-size:12px}
.dlabel{font-size:11px;font-weight:700;border-radius:5px;padding:0 7px;border:1px solid #dde5ee;background:#f1f5f9;color:#334155}
.dlabel.long{color:#059669;background:#ecfdf5;border-color:#a7f3d0}
.dlabel.short{color:#dc2626;background:#fef2f2;border-color:#fecaca}
.dlabel.watch{color:#2563eb;background:#eff6ff;border-color:#bfdbfe}
.title{font-weight:700;font-size:15px;flex:1 1 auto}
.lv{border:1px solid #dde5ee;background:#f1f5f9;border-radius:5px;padding:0 6px;font-size:11px;font-weight:700;color:#334155}
.kv{display:grid;grid-template-columns:64px 1fr;gap:6px;margin:4px 0}
.kv .k{color:#64748b;font-size:12px}
.kv .v.b{font-weight:600}
.why{background:#f8fafc;border-left:3px solid #94a3b8;padding:4px 9px;border-radius:0 6px 6px 0}
.tpill{display:inline-block;font-size:11px;border-radius:5px;padding:1px 7px;margin:0 5px 4px 0;background:#f1f5f9;border:1px solid #dde5ee;color:#0f172a}
.tpill.good{background:#eef2ff;border-color:#c7d2fe;color:#3730a3}
.card-foot{border-top:1px solid #e5e7eb;margin-top:8px;padding-top:6px;display:flex;gap:8px;align-items:flex-start}
.card-foot .note{color:#64748b;font-size:11px;flex:1 1 auto}
.prob{background:#f8fafc;border:1px solid #dde5ee;border-radius:999px;padding:0 9px;font-size:11px;color:#334155;white-space:nowrap}
ul.bul{margin:0;padding-left:18px}
ul.bul li{margin:4px 0;color:#334155}
.warnbox{background:#fffbeb;border-color:#fcd34d}
.warnbox h2.sec{color:#b45309}
table.lv{width:100%;border-collapse:collapse;font-size:12px}
table.lv th{text-align:left;color:#64748b;font-size:11px;background:#f8fafc;padding:6px 8px;border-bottom:1px solid #dde5ee}
table.lv td{padding:6px 8px;border-bottom:1px solid #e5e7eb;vertical-align:top;color:#334155}
table.lv td.tf{font-weight:700;color:#0f172a;white-space:nowrap}
.pill{display:inline-block;padding:1px 7px;border-radius:5px;font-size:11px;font-weight:700;white-space:nowrap}
.pill.long{color:#059669;background:#ecfdf5;border:1px solid #a7f3d0}
.pill.short{color:#dc2626;background:#fef2f2;border:1px solid #fecaca}
.pill.neutral{color:#334155;background:#f1f5f9;border:1px solid #dde5ee}
.kpis{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:10px}
@media(max-width:1000px){.kpis{grid-template-columns:repeat(3,minmax(0,1fr))}}
.kpi{background:#f8fafc;border:1px solid #dde5ee;border-radius:8px;padding:10px}
.kpi .lbl{font-size:11px;color:#64748b}
.kpi .val{font-size:18px;font-weight:700;margin:2px 0}
.kpi .val.up{color:#059669}
.kpi .val.dn{color:#dc2626}
.kpi .val.warn{color:#b45309}
.kpi .sub{font-size:10px;color:#64748b}
.charts img{display:block;width:100%;height:auto;border-radius:8px;margin:8px 0}
.ft{display:flex;justify-content:space-between;gap:12px;color:#64748b;font-size:11px;border-top:1px solid #dde5ee;margin-top:18px;padding-top:8px}
"""


def _html_targets(p):
    out = []
    for t in _scene_levels(p, "target"):
        price = ("~" if t.get("approximate") else "") + str(t.get("price", ""))
        if t.get("high") is not None:
            price += "–" + str(t["high"])
        out.append('<span class="tpill%s">%s %s %s</span>' % (
            " good" if t.get("good") else "", _h(t.get("label", "")), _h(price), _h(t.get("proof", ""))))
    return "".join(out)


def _html_scene_card(p):
    cls = str(p.get("dir", "watch")).lower()
    if cls not in ("long", "short", "watch"):
        cls = "watch"
    head = ['<span class="rank">%s</span>' % _h(p.get("rank", ""))]
    if p.get("dirLabel"):
        head.append('<span class="dlabel %s">%s</span>' % (cls, _h(p["dirLabel"])))
    head.append('<span class="title">%s</span>' % _h(p.get("title", "")))
    if p.get("logicLevel"):
        head.append('<span class="lv">%s</span>' % _h(p["logicLevel"]))
    kv = []
    if p.get("why"):
        kv.append('<div class="kv"><span class="k">为什么</span><div class="v why">%s</div></div>' % _h(p["why"]))
    kv.append('<div class="kv"><span class="k">触发条件</span><div class="v">%s</div></div>' % _h(p.get("trigger", "")))
    tgs = _html_targets(p)
    if tgs:
        kv.append('<div class="kv"><span class="k">目标赔率</span><div class="v">%s</div></div>' % tgs)
    kv.append('<div class="kv"><span class="k">主防守</span><div class="v b">%s</div></div>' % _h(_scene_stop_text(p)))
    if p.get("oco"):
        kv.append('<div class="kv"><span class="k">远端 OCO</span><div class="v">%s</div></div>' % _h(p["oco"]))
    foot = []
    if p.get("note"):
        foot.append('<div class="note">%s</div>' % _h(p["note"]))
    if p.get("probTag"):
        foot.append('<span class="prob">%s</span>' % _h(p["probTag"]))
    return '<article class="card %s"><div class="card-top">%s</div>%s%s</article>' % (
        cls, "".join(head), "".join(kv), ('<div class="card-foot">%s</div>' % "".join(foot)) if foot else "")


def _html_bullets(items, title, warn=False):
    if not items:
        return ""
    lis = "".join("<li>%s</li>" % _h(it) for it in items)
    return '<section class="box%s"><h2 class="sec">%s</h2><ul class="bul">%s</ul></section>' % (
        " warnbox" if warn else "", _h(title), lis)


def _html_levels(levels):
    if not levels:
        return ""
    rows = []
    for r in levels:
        cells = _level_row_cells(r)
        pos_cls = {"above": "long", "below": "short"}.get(r.get("pos", "in"), "neutral")
        pos_cell = ('<span class="pill %s">%s</span>' % (pos_cls, _h(cells[3]))) if cells[3] else ""
        rows.append('<tr><td class="tf">%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
            _h(cells[0]), _h(cells[1]), _h(cells[2]), pos_cell, _h(cells[4])))
    return ('<section class="box"><h2 class="sec">多级别活跃中枢速览<span class="hint">● 双锁 = ZG / ZD 均已锁死</span></h2>'
            '<table class="lv"><thead><tr><th>级别</th><th>活跃区间</th><th>锁死</th><th>当前位置</th><th>关键备注（去重后）</th></tr></thead>'
            '<tbody>%s</tbody></table></section>' % "".join(rows))


def _html_kpis(kpis):
    if not kpis:
        return ""
    cards = []
    for k in kpis:
        tone_cls = {"up": " up", "dn": " dn", "warn": " warn"}.get(k.get("tone", ""), "")
        cards.append('<div class="kpi"><div class="lbl">%s</div><div class="val%s">%s</div><div class="sub">%s</div></div>' % (
            _h(k.get("label", "")), tone_cls, _h(k.get("value", "—")), _h(k.get("sub", ""))))
    return '<section class="box"><div class="kpis">%s</div></section>' % "".join(cards)


def build_html(pb, chart_pngs=()):
    m = pb.get("meta") or {}
    tick = m.get("ticker") or pb.get("symbol")
    out = ["<!DOCTYPE html>", '<html lang="zh-CN"><head><meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width, initial-scale=1">',
           "<title>%s · 剧本 · %s</title>" % (_h(tick), _h(m.get("asOf") or pb.get("asOf") or "")),
           "<style>", _HTML_CSS, "</style></head><body><main class=\"page\">"]
    sess = ('<span class="session">%s</span>' % _h(m["session"])) if m.get("session") else ""
    out.append('<header class="box hd"><div class="hd-l"><div class="hd-top"><span class="ticker">%s</span>%s</div>'
               '<h1>%s</h1>%s<div class="asof">asOf %s · 缠论 × 价格行为静态边界卡 · 完整剧本</div></div>'
               '<div class="hd-r"><div class="close">%s</div><div class="close-lbl">参考收盘</div></div></header>' % (
                   _h(tick), sess, _h(m.get("headline", "")),
                   ('<div class="bias">%s</div>' % _h(m["bias"])) if m.get("bias") else "",
                   _h(m.get("asOf") or pb.get("asOf") or "—"), _h(m.get("close", "—"))))
    if pb.get("verdict"):
        out.append('<section class="box verdict"><h2>核心结论</h2><p>%s</p></section>' % _h(pb["verdict"]))
    if pb.get("skipZone"):
        out.append('<section class="box skip"><h2>放弃现价 · 破位预案与最简盯盘</h2><p>%s</p></section>' % _h(pb["skipZone"]))
    scenes = pb.get("scenes") or []
    if scenes:
        out.append('<section><h2 class="sec">可等待剧本（赔率优先 · 最多 4 档）'
                   '<span class="hint">赔率 名义 / 含滑点（以含滑点为准）；紫框 ≥ 2:1</span></h2>'
                   '<div class="grid2">%s</div></section>' % "".join(_html_scene_card(p) for p in scenes))
    if chart_pngs:
        imgs = "".join('<img alt="K 线图" src="data:image/png;base64,%s">' % base64.b64encode(b).decode("ascii")
                       for b in chart_pngs)
        out.append('<section class="box charts">%s</section>' % imgs)
    if pb.get("dedup"):
        out.append(_html_bullets(pb["dedup"], "前提 · 多级别同源去重（避免同一笔波动重复计数）"))
    if pb.get("levels"):
        out.append(_html_levels(pb["levels"]))
    if pb.get("friction"):
        out.append(_html_bullets(pb["friction"], "交易摩擦 · 反拥挤警示", warn=True))
    if pb.get("pa"):
        out.append(_html_bullets(pb["pa"], "价格行为（PA）补充"))
    if m.get("kpis"):
        out.append(_html_kpis(m["kpis"]))
    fl, fr = pb.get("footerLeft", ""), pb.get("footerRight", "")
    if fl or fr:
        out.append('<footer class="ft"><span>%s</span><span>%s</span></footer>' % (_h(fl), _h(fr)))
    out.append("</main></body></html>")
    return "\n".join(out)

