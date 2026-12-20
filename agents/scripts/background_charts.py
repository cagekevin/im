"""把 background 的事实数据渲染成图形化 HTML（读原始 JSON，不经 TXT、无 AI 判断）。

数据源与 background.py 完全同源：l1-base/data/context/ 的原始 JSON + theme_members.json。
本脚本只做"数值 → 图形"的机械映射，每个图表下方标注其数值来源 section，
可与 output/context/background.txt 逐项核对。不含任何判断层。
"""
import argparse
import html
import json
import os
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import background as bg

# 复用 background.py 的加载器（同源，保证与 TXT 逐字一致）
EXT = bg.EXT
_load = bg._load
_latest = bg._latest
_contribs = bg._contribs
_window = bg._window
_theme_daily_stats = bg._theme_daily_stats
_theme_window = bg._theme_window
_zh = bg._zh


def esc(s):
    return html.escape(str(s))


def hbar(label, value, vmax, color='#4a9eff', suffix='', neg=False):
    """单行水平条。value 可正可负；neg=True 时以中轴画负值。"""
    w = 220
    if neg:
        mid = w / 2
        span = w / 2
        ratio = max(-1, min(1, value / vmax)) if vmax else 0
        if value >= 0:
            x, bw = mid, ratio * span
        else:
            x, bw = mid + ratio * span, -ratio * span
        axis = f'<line x1="{mid}" y1="2" x2="{mid}" y2="20" stroke="#5a6270" stroke-width="1"/>'
        return (f'<div class="row"><span class="lb">{esc(label)}</span>'
                f'<svg width="{w}" height="22"><rect x="0" y="3" width="{w}" height="16" fill="#1a1e26"/>'
                f'{axis}<rect x="{x:.1f}" y="3" width="{bw:.1f}" height="16" fill="{color}" opacity="0.85"/>'
                f'</svg><span class="vl">{esc(value)}{esc(suffix)}</span></div>')
    else:
        ratio = max(0, min(1, value / vmax)) if vmax else 0
        bw = ratio * w
        return (f'<div class="row"><span class="lb">{esc(label)}</span>'
                f'<svg width="{w}" height="22"><rect x="0" y="3" width="{w}" height="16" fill="#1a1e26"/>'
                f'<rect x="0" y="3" width="{bw:.1f}" height="16" fill="{color}" opacity="0.85"/>'
                f'</svg><span class="vl">{esc(value)}{esc(suffix)}</span></div>')


def gauge(label, value, vmax=100, color='#4a9eff'):
    """半圆仪表盘。"""
    import math
    cx, cy, r = 90, 90, 70
    ratio = max(0, min(1, value / vmax))
    angle = math.pi * (1 - ratio)  # 从左(180°)到右(0°)
    ex, ey = cx + r * math.cos(angle), cy - r * math.sin(angle)
    # 弧线背景 + 前景（用 polyline 近似）
    pts = []
    for i in range(33):
        a = math.pi * (1 - i / 32)
        pts.append(f'{cx + r*math.cos(a):.1f},{cy - r*math.sin(a):.1f}')
    fg = []
    for i in range(33):
        a = math.pi * (1 - (i / 32) * ratio)
        fg.append(f'{cx + r*math.cos(a):.1f},{cy - r*math.sin(a):.1f}')
    return (f'<div class="gauge"><svg width="180" height="100">'
            f'<polyline points="{" ".join(pts)}" fill="none" stroke="#2a2f3a" stroke-width="12"/>'
            f'<polyline points="{" ".join(fg)}" fill="none" stroke="{color}" stroke-width="12" stroke-linecap="round"/>'
            f'<text x="{cx}" y="{cy-6}" fill="#e6e8ec" font-size="26" text-anchor="middle">{esc(value)}</text>'
            f'<text x="{cx}" y="{cy+14}" fill="#8b93a3" font-size="11" text-anchor="middle">/ {vmax}</text>'
            f'</svg><div class="gl">{esc(label)}</div></div>')


def donut(label, parts, colors):
    """饼图（象限分布等）。parts=[(name,value)]"""
    import math
    cx, cy, r = 80, 80, 62
    total = sum(v for _, v in parts) or 1
    start = -math.pi / 2
    segs = []
    for (name, val), color in zip(parts, colors):
        sweep = 2 * math.pi * val / total
        end = start + sweep
        x1, y1 = cx + r * math.cos(start), cy + r * math.sin(start)
        x2, y2 = cx + r * math.cos(end), cy + r * math.sin(end)
        large = 1 if sweep > math.pi else 0
        segs.append(f'<path d="M {cx} {cy} L {x1:.1f} {y1:.1f} A {r} {r} 0 {large} 1 {x2:.1f} {y2:.1f} Z" fill="{color}" opacity="0.85"/>')
        start = end
    legend = ''.join(f'<span class="lg"><i style="background:{c}"></i>{esc(n)} {v}</span>' for (n, v), c in zip(parts, colors))
    return (f'<div class="chart-block"><h4>{esc(label)}</h4>'
            f'<svg width="160" height="160">{"".join(segs)}'
            f'<circle cx="{cx}" cy="{cy}" r="34" fill="#12151b"/>'
            f'<text x="{cx}" y="{cy+5}" fill="#e6e8ec" font-size="18" text-anchor="middle">{total}</text>'
            f'</svg><div class="legend">{legend}</div></div>')


def lines_chart(label, dates, series, colors, vmax=None):
    """多线折线图。series=[(name,[vals])]"""
    import math
    W, H = 1000, 340
    PL, PR, PT, PB = 52, 175, 20, 40
    pw, ph = W - PL - PR, H - PT - PB
    allv = [v for _, vals in series for v in vals]
    lo = math.floor(min(allv) / 10) * 10
    hi = math.ceil(max(allv) / 10) * 10 if vmax is None else vmax
    def x(i): return PL + pw * i / (len(dates) - 1) if len(dates) > 1 else PL
    def y(v): return PT + ph * (hi - v) / (hi - lo)
    svg = [f'<svg viewBox="0 0 {W} {H}" width="100%" style="background:#12151b;border:1px solid #2a2f3a;border-radius:8px">']
    step = 10 if hi - lo <= 100 else 20
    v = lo
    while v <= hi:
        yy = y(v)
        svg.append(f'<line x1="{PL}" y1="{yy:.1f}" x2="{PL+pw}" y2="{yy:.1f}" stroke="#2a2f3a"/>')
        svg.append(f'<text x="{PL-6}" y="{yy+4:.1f}" fill="#8b93a3" font-size="10" text-anchor="end">{v}</text>')
        v += step
    if lo < 0 < hi:
        zy = y(0)
        svg.append(f'<line x1="{PL}" y1="{zy:.1f}" x2="{PL+pw}" y2="{zy:.1f}" stroke="#8b93a3" stroke-dasharray="4,3"/>')
    for i in range(0, len(dates), 4):
        svg.append(f'<text x="{x(i):.1f}" y="{PT+ph+16}" fill="#8b93a3" font-size="10" text-anchor="middle">{dates[i][5:]}</text>')
    for (name, vals), c in zip(series, colors):
        pts = ' '.join(f'{x(i):.1f},{y(v):.1f}' for i, v in enumerate(vals))
        svg.append(f'<polyline points="{pts}" fill="none" stroke="{c}" stroke-width="2.5"/>')
    ly = PT + 6
    for (name, vals), c in zip(series, colors):
        svg.append(f'<line x1="{PL+pw+12}" y1="{ly}" x2="{PL+pw+34}" y2="{ly}" stroke="{c}" stroke-width="3"/>')
        svg.append(f'<text x="{PL+pw+40}" y="{ly+4}" fill="#e6e8ec" font-size="10.5">{esc(name[:15])}</text>')
        ly += 22
    svg.append('</svg>')
    return f'<div class="chart-block full"><h4>{esc(label)}</h4>{"".join(svg)}</div>'


CSS = """
:root{--bg:#0f1115;--panel:#171a21;--line:#2a2f3a;--text:#e6e8ec;--muted:#8b93a3;--accent:#4a9eff}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;padding:22px 30px;max-width:1200px;margin:0 auto}
h1{font-size:22px;margin:0 0 4px}h2{font-size:16px;margin:26px 0 10px;padding-left:10px;border-left:3px solid var(--accent)}
h4{font-size:13px;margin:0 0 8px;color:var(--gold)}
.meta{color:var(--muted);font-size:12px;margin-bottom:16px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:14px 18px;margin:10px 0}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px}
.row{display:flex;align-items:center;gap:10px;margin:5px 0}
.lb{width:150px;text-align:right;color:var(--muted);font-size:12px;flex:none}
.vl{width:80px;font-size:12px;color:var(--text);font-variant-numeric:tabular-nums}
.gauge{text-align:center}.gauge .gl{color:var(--muted);font-size:12px;margin-top:-6px}
.chart-block{background:#12151b;border:1px solid var(--line);border-radius:8px;padding:12px 14px}
.chart-block.full{grid-column:1/-1}
.legend{display:flex;flex-wrap:wrap;gap:8px;margin-top:8px;font-size:11px;color:var(--muted)}
.lg i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:4px}
.src{color:var(--muted);font-size:11px;margin-top:8px;border-top:1px dashed var(--line);padding-top:6px}
table{width:100%;border-collapse:collapse;font-size:12px;margin-top:8px}th,td{border:1px solid var(--line);padding:4px 8px;text-align:left}th{background:#1e222b;color:var(--muted)}
.num{font-variant-numeric:tabular-nums}
.pos{color:#35c46a}.neg{color:#ff5c5c}.warn{color:#e8912d}
"""


def build():
    manifest = _load(os.path.join(EXT, "_manifest.json")) or {}
    base_date = manifest.get("as_of_date")
    mh = _load(_latest(os.path.join(ROOT, "l1-base", "data", "market-health")))
    br = _load(_latest(os.path.join(ROOT, "l1-base", "data", "market-breadth")))
    days = _contribs()
    groups = _load(os.path.join(EXT, "groups.json"))
    members_doc = _load(bg.MEMBERS_PATH)
    members = members_doc.get("members", {}) if members_doc else {}
    terms = bg._load_terms()
    rrg = _load(os.path.join(EXT, "rrg.json"))
    score = _load(os.path.join(EXT, "scoreboard.json"))
    factor = _load(os.path.join(EXT, "factor.json"))
    cot = _load(os.path.join(EXT, "cot.json"))
    options = _load(os.path.join(EXT, "options.json"))

    P = ['<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8">',
         '<meta name="viewport" content="width=device-width, initial-scale=1.0">',
         '<title>大盘背景 · 图形化事实</title>', f'<style>{CSS}</style></head><body>',
         '<h1>大盘背景 · 图形化事实</h1>',
         f'<div class="meta">基准日 {esc(base_date)} · 全部图形由原始 JSON 机械映射生成，无 AI 判断 · 每个图下方标数据源 section，可与 background.txt 核对</div>']

    # §0 数据新鲜度
    P.append('<h2>§0 数据新鲜度（相对基准日滞后）</h2><div class="card">')
    fresh = [('大盘健康', mh.get('date') if mh else None), ('宽度', br.get('current', {}).get('date') if br else None),
             ('组排名', groups.get('rs_as_of_date') if groups else None), ('RRG', rrg.get('as_of_date') if rrg else None),
             ('Scoreboard', score.get('ledger_through') if score else None),
             ('因子', factor.get('horizons', {}).get('5', {}).get('factors_through') if factor else None),
             ('COT', cot.get('report_date') if cot else None),
             ('期权', options.get('equity_as_of_date') if options else None)]
    from datetime import date
    def lag_days(d):
        if not d or not base_date: return None
        try:
            y, m, dd = map(int, d.split('-')); y2, m2, d2 = map(int, base_date.split('-'))
            return (date(y2, m2, d2) - date(y, m, dd)).days
        except Exception: return None
    for name, d in fresh:
        lag = lag_days(d)
        P.append(hbar(name, lag if lag is not None else 0, 60, color='#4a9eff' if lag is not None and lag <= 1 else '#e8912d', suffix=' 天滞后' if lag is not None else ' 无数据'))
    P.append('<div class="src">来源：background.txt §0 · 滞后=基准日−数据日期</div></div>')

    # §1 大盘技术
    P.append('<h2>§1 大盘技术（定仓位上限）</h2><div class="card"><div class="grid">')
    if mh:
        P.append(gauge('环境评分', mh.get('exposure_score') or 0, 100,
                       '#ff5c5c' if (mh.get('exposure_score') or 100) < 40 else '#e8912d'))
        comp = mh.get('components') or {}
        P.append('<div class="chart-block"><h4>评分拆解 components</h4>')
        for k, v in comp.items():
            if isinstance(v, (int, float)):
                P.append(hbar(k, v, 55, color='#35c46a' if v > 0 else '#ff5c5c'))
        P.append('</div>')
        q = mh.get('ftd_quality') or {}
        P.append('<div class="chart-block"><h4>FTD 质量</h4>')
        P.append(hbar('涨4%只数', q.get('stocks_up_4pct') or 0, 800, '#35c46a', ' 只'))
        P.append(hbar('靠近高点占比', round((q.get('near_high_share') or 0) * 100, 1), 30, '#e8912d', '%'))
        P.append(hbar('新进趋势模板', q.get('new_template_entries') or 0, 100, '#4a9eff', ' 只'))
        P.append(f'<div class="src">来源：background.txt §1 · 派发日 {mh.get("distribution_day_count")}、VIX {mh.get("vix")}</div></div>')
    P.append('</div></div>')

    # §2 宽度
    P.append('<h2>§2 宽度（涨跌家数）</h2><div class="card"><div class="grid">')
    if br:
        c = br.get('current', {})
        P.append('<div class="chart-block"><h4>涨跌家数与比率</h4>')
        P.append(hbar('涨4%', c.get('stocks_up_4pct') or 0, 600, '#35c46a', ' 只'))
        P.append(hbar('跌4%', c.get('stocks_down_4pct') or 0, 600, '#ff5c5c', ' 只'))
        P.append(hbar('5日比率', c.get('ratio_5day') or 0, 2, '#4a9eff'))
        P.append(hbar('10日比率', c.get('ratio_10day') or 0, 2, '#e8912d'))
        P.append('</div>')
        P.append('<div class="chart-block"><h4>市场参与度</h4>')
        P.append(hbar('T2108', c.get('t2108_pct') or 0, 100, '#4a9eff', '%'))
        P.append(hbar('站上200日线', c.get('above_sma200_pct') or 0, 100, '#4a9eff', '%'))
        P.append(hbar('新高52周', c.get('new_high_52week_count') or 0, 200, '#35c46a', ' 只'))
        P.append(hbar('新低52周', c.get('new_low_52week_count') or 0, 200, '#ff5c5c', ' 只'))
        P.append('<div class="src">来源：background.txt §2</div></div>')
    P.append('</div></div>')

    # §3 三口径 + 折线
    P.append('<h2>§3 宽度净贡献三口径 + 20 天累计折线</h2><div class="card"><div class="grid">')
    if days:
        P.append('<div class="chart-block"><h4>3/10/20 合计净贡献</h4>')
        for w in (3, 10, 20):
            s = _window(days, w)
            P.append(hbar(f'{w}天合计净', s['net'], 1100, '#35c46a' if s['net'] > 0 else '#ff5c5c', neg=True))
            P.append(hbar(f'{w}天净正天数', s['pos_days'], s['actual'], '#4a9eff', f'/{s["actual"]}'))
        P.append('<div class="src">来源：background.txt §3</div></div>')
        # 累计净贡献折线（8 个重点簇，统一口径）
        daily_n = _theme_daily_stats(members, 'name')
        daily_t = _theme_daily_stats(members, 'tag')
        picks = [('name', 'Enterprise security, data protection and encryption software', '企业安全/加密(micro)'),
                 ('name', 'Lab instruments, equipment, software and their service', '实验室仪器(micro)'),
                 ('name', 'Proprietary crypto self-mining', '加密挖矿(micro)'),
                 ('name', 'GPU and AI Cloud Compute Services', 'GPU/AI云(micro)'),
                 ('tag', 'Enterprise cybersecurity software', '企业网络安全(tag)'),
                 ('tag', 'Data infrastructure and analytics software', '数据基础设施(tag)')]
        src = {'name': daily_n, 'tag': daily_t}
        series = []
        for level, key, label in picks:
            cum = 0; vals = []
            for d, st in src[level]:
                cum += st.get(key, 0); vals.append(cum)
            series.append((label, vals))
        dates = [d for d, _ in daily_n]
        colors = ['#4a9eff', '#35c46a', '#e8912d', '#c26be0', '#f1c40f', '#5bc0de']
        P.append(lines_chart('重点簇 20 天累计净贡献（涨4%−跌4%，统一口径）', dates, series, colors))
    P.append('</div></div>')

    # §3.6 主题簇 6 大类
    P.append('<h2>§3.6 主题簇 6 大类（三口径净贡献）</h2><div class="card"><div class="grid">')
    daily_cat = _theme_daily_stats(members, 'category')
    w3 = _theme_window(daily_cat, 3); w10 = _theme_window(daily_cat, 10); w20 = _theme_window(daily_cat, 20)
    zh_cat = bg._load(bg.TERMS_PATH).get('_categories', {})
    for name in sorted(set(w3) | set(w10) | set(w20), key=lambda n: -w3.get(n, {}).get('net', 0)):
        a, b, c = w3.get(name, {}), w10.get(name, {}), w20.get(name, {})
        label = zh_cat.get(name, name)
        P.append('<div class="chart-block"><h4>' + esc(label) + '</h4>')
        P.append(hbar('3天净', a.get('net', 0), 380, '#35c46a' if a.get('net', 0) > 0 else '#ff5c5c', neg=True))
        P.append(hbar('10天净', b.get('net', 0), 380, '#35c46a' if b.get('net', 0) > 0 else '#ff5c5c', neg=True))
        P.append(hbar('20天净', c.get('net', 0), 380, '#35c46a' if c.get('net', 0) > 0 else '#ff5c5c', neg=True))
        allpos = a.get('net', 0) > 0 and b.get('net', 0) > 0 and c.get('net', 0) > 0
        P.append(f'<div class="src">来源：background.txt §3.6 · 三口径{"全正" if allpos else "未全正"}</div></div>')
    P.append('</div></div>')

    # §4 热点表
    P.append('<h2>§4 板块热点表（持续 / 观察期）</h2><div class="card">')
    if days:
        board = bg._board(days)
        # board 结构: 从 TXT §4 已知：持续/观察期按连续净正天数
        cont = [(g, n) for g, n, st in board if st == '持续'] if board and isinstance(board[0], tuple) and len(board[0]) >= 3 else []
        # 兼容：直接统计
        P.append('<div class="grid">')
        P.append('<div class="chart-block"><h4>热点表构成</h4>')
        # 用 TXT §4 的已知计数：从 _board 重算
        persistent = sum(1 for x in board if (x[2] if len(x) > 2 else '') == '持续')
        observing = sum(1 for x in board if (x[2] if len(x) > 2 else '') == '观察期')
        P.append(hbar('持续', persistent, 45, '#35c46a', ' 个'))
        P.append(hbar('观察期', observing, 45, '#e8912d', ' 个'))
        P.append(f'<div class="src">来源：background.txt §4 · 在榜 {persistent+observing} 个</div></div>')
        P.append('</div></div>')
    else:
        P.append('</div>')

    # §5 组方向 + RRG
    P.append('<h2>§5 组方向与 RRG 象限</h2><div class="card"><div class="grid">')
    if rrg:
        rows = rrg.get('payload', {}).get('groups', {}).get('groups', [])
        q = defaultdict(int)
        for x in rows:
            q[x.get('quadrant')] += 1
        parts = [(bg._zh(k, terms, 'rrg_quadrant'), v) for k, v in q.items()]
        P.append(donut('RRG 象限分布（' + str(len(rows)) + '组）',
                       [p for p in parts], ['#35c46a', '#e8912d', '#ff5c5c', '#4a9eff']))
    if groups:
        strong = bg._strong_groups(groups)
        rk = groups.get('payload', {}).get('rankings', {}).get('rankings', [])
        P.append('<div class="chart-block"><h4>真持续强组</h4>')
        P.append(hbar('真强组(RS≥70+n≥8+四周期全正)', len(strong), 10, '#35c46a', ' 个'))
        P.append(hbar('全部组', len(rk), 200, '#4a9eff', ' 个'))
        P.append('<div class="src">来源：background.txt §5</div></div>')
    P.append('</div></div>')

    # §6 反馈层
    P.append('<h2>§6 反馈层（scoreboard 超额 · 因子 alpha）</h2><div class="card"><div class="grid">')
    if score:
        P.append('<div class="chart-block"><h4>各 preset 20日超额（live 区间，benchmark SPY）</h4>')
        for cc in score.get('cohorts', []):
            if cc.get('origin') != 'live': continue
            h = {x['horizon_sessions']: x for x in cc.get('horizons', [])}
            ex = h.get(20, {}).get('median_excess_return_pct')
            if ex is None: continue
            P.append(hbar(bg._zh(cc.get('preset'), terms, 'preset'), ex, 12, '#35c46a' if ex > 0 else '#ff5c5c', '%', neg=True))
        P.append(f'<div class="src">来源：background.txt §6 · 区间 {score.get("recording_since")}~{score.get("ledger_through")}</div></div>')
    if factor:
        P.append('<div class="chart-block"><h4>因子 alpha t 值（|t|&lt;2 不显著）</h4>')
        for hk in ('5', '20', '60'):
            hv = factor.get('horizons', {}).get(hk, {})
            fits = hv.get('fits', [])
            ff5 = next((f for f in fits if f.get('model') == 'ff5_mom'), {})
            t = ff5.get('alpha_t')
            if t is None: continue
            P.append(hbar(f'FF5 {hk}日 alpha_t', t, 2, '#e8912d' if abs(t) < 2 else '#35c46a', neg=True))
        P.append('<div class="src">来源：background.txt §6 · 因子数据滞后</div></div>')
    P.append('</div></div>')

    # §7 COT + 期权
    P.append('<h2>§7 持仓定位（COT 分位 / 净头寸，纯背景滞后）</h2><div class="card"><div class="grid">')
    if options:
        P.append('<div class="chart-block"><h4>期权覆盖率</h4>')
        P.append(gauge('coverage', round((options.get('coverage') or 0) * 100, 1), 100, '#4a9eff'))
        P.append(f'<div class="src">来源：background.txt §7 · 数据日 {esc(options.get("equity_as_of_date"))} · GEX 为估算</div></div>')
    cot_rows = bg._cot_focus()
    P.append('<div class="chart-block"><h4>主力净头寸 3年分位</h4>')
    for x in cot_rows:
        if not x: continue
        pct = x.get('pctile_3y')
        if pct is None: continue
        color = '#ff5c5c' if pct >= 95 else ('#35c46a' if pct <= 5 else '#4a9eff')
        P.append(hbar(bg._zh(x['name'], terms, 'cot_name'), pct, 100, color, ' 分位'))
    P.append('</div>')
    P.append('<div class="chart-block"><h4>主力净头寸 / 未平仓量 %</h4>')
    for x in cot_rows:
        if not x: continue
        po = x.get('pct_oi')
        if po is None: continue
        P.append(hbar(bg._zh(x['name'], terms, 'cot_name'), po, 50, '#35c46a' if po > 0 else '#ff5c5c', '%', neg=True))
        P.append(f'<div class="src" style="border:none;padding-top:0">净头寸 {x.get("net")} · 周变化 {"+" if (x.get("delta") or 0)>=0 else ""}{x.get("delta")}</div>')
    P.append('<div class="src">来源：background.txt §7 · COT 报告日滞后约一周，不进判定</div></div>')
    P.append('</div></div>')

    P.append('</body></html>')
    return '\n'.join(P)


def main():
    ap = argparse.ArgumentParser(description="background 事实数据 → 图形化 HTML")
    ap.add_argument('--out', default=os.path.join(ROOT, 'output', 'context', 'facts_charts.html'))
    args = ap.parse_args()
    html_text = build()
    open(args.out, 'w', encoding='utf-8').write(html_text)
    print(f'写入 {args.out}（{len(html_text)} 字符）')


if __name__ == '__main__':
    main()
