#!/usr/bin/env python3
"""把「核实过的剧本」画成一张图（K线 + 关键价位水平线 + 剧本），发到 Discord。

**定位**：技术分析师的附属工具（CONVENTIONS §1.4），与仓库主链路完全撇开——
不进 L1/L2/L3 运行时、不进判定/账本/告警、不参与任何测试门禁。
只读已落盘 K 线（l2_in.kline_doc），只发一张图（Discord Bot API multipart）。

**用法**（仓库任意目录可跑，pyenv 3.12.13）：
    python3 agents/scripts/playbook_image.py --data output/playbook/US_AVAV.json
    python3 agents/scripts/playbook_image.py --data <json> --no-send   # 只出图，不发送
    python3 agents/scripts/playbook_image.py --data <json> --out /tmp/x.png
    cat <json> | python3 agents/scripts/playbook_image.py --data -      # 从 stdin 读

剧本不写死在源码里，由 `--data` 传入 JSON（字段见 output/playbook/US_AVAV.json）：
模型把用户核实过的分析理解后落成 JSON，再跑本脚本；`-` 表示从 stdin 读。
凭据读仓库根 .env（DISCORD_TOKEN / DISCORD_CHANNEL_ID），token 只写不回显。
"""
import argparse
import datetime
import io
import json
import os
import sys
import urllib.error
import urllib.request
import uuid

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(os.path.dirname(_HERE))
_L2 = os.path.join(_REPO, "l2-compute")
for p in (_L2, os.path.join(_REPO, "common")):
    if p not in sys.path:
        sys.path.insert(0, p)

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

import l2_in  # noqa: E402
import envfile  # noqa: E402

# ---------------------------------------------------------------------------
# 出图（剧本由 main() 从 --data 读入，作为参数传入，不留全局可变状态）
# ---------------------------------------------------------------------------
W = 1280           # 1280 宽仪表盘，与 HTML 模板同宽
PAD = 20           # 页面外边距
HEAD = 30
GAP = 14           # 面板间距
CHART_H = 268
SIDE_W = 270       # 右侧价位胶囊 + 价格刻度列
VOL_H = 34         # 半透明成交量带
XAX_H = 18
# 语义配色：绿=多/涨，红=空/跌，蓝=突破待确认，琥珀=摩擦警示
BG = "#eef2f6"         # 页面底色
SURFACE = "#ffffff"    # 卡片白底
SUBTLE = "#f8fafc"     # 浅灰底
BORDER = "#dde5ee"     # 卡片描边
INK = "#0f172a"        # 主文字近黑
INK2 = "#334155"       # 次文字
MUTED = "#64748b"      # 辅助灰
GRID = "#e5e7eb"
LONG = "#059669"; LONG_BG = "#ecfdf5"; LONG_BD = "#a7f3d0"
SHORT = "#dc2626"; SHORT_BG = "#fef2f2"; SHORT_BD = "#fecaca"
WATCH = "#2563eb"; WATCH_BG = "#eff6ff"; WATCH_BD = "#bfdbfe"
WARN = "#b45309"; WARN_BG = "#fffbeb"; WARN_BD = "#fcd34d"
UP = "#16a34a"
DOWN = "#dc2626"
LEVEL_COLORS = {"up": "#dc2626", "down": "#2563eb", "mid": "#9ca3af"}
CURRENT_COL = "#111827"
# 字体回退链：苹方 → 思源黑体 → 微软雅黑，取第一个能加载的；末尾留系统兜底防退化成位图字体
FONT_CANDIDATES = [
    ("/System/Library/Fonts/PingFang.ttc", 0),
    ("/System/Library/PrivateFrameworks/FontServices.framework/Versions/A/Resources/Reserved/PingFangUI.ttc", 0),
    ("/System/Library/Fonts/Supplemental/SourceHanSansSC-Regular.otf", 0),
    ("/Library/Fonts/SourceHanSansSC-Regular.otf", 0),
    (os.path.expanduser("~/Library/Fonts/SourceHanSansSC-Regular.otf"), 0),
    ("/System/Library/Fonts/Supplemental/msyh.ttc", 0),
    ("/Library/Fonts/msyh.ttf", 0),
    (os.path.expanduser("~/Library/Fonts/msyh.ttf"), 0),
    ("/System/Library/Fonts/Hiragino Sans GB.ttc", 2),
    ("/System/Library/Fonts/STHeiti Medium.ttc", 1),
]
S = 2  # 2x 超采样：2 倍绘制再 LANCZOS 缩回，抗锯齿，视觉字号不变
_FONT = None


def _font(size):
    global _FONT
    if _FONT is None:
        _FONT = ("", 0)
        for p, idx in FONT_CANDIDATES:
            try:
                ImageFont.truetype(p, 12, index=idx)
                _FONT = (p, idx)
                break
            except OSError:
                continue
    if _FONT[0]:
        try:
            return ImageFont.truetype(_FONT[0], size * S, index=_FONT[1])
        except OSError:
            pass
    return ImageFont.load_default()


class _ScaledDraw:
    """绘图代理：坐标乘 S、textlength 除以 S，让全部绘图代码继续用逻辑坐标、
    测量口径不变，只在底层 2x 画布上抗锯齿渲染。"""
    def __init__(self, draw):
        self._d = draw

    def _pt(self, p):
        return tuple(c * S for c in p)

    def _box(self, b):
        return [c * S for c in b]

    def text(self, xy, *a, **kw):
        return self._d.text(self._pt(xy), *a, **kw)

    def textlength(self, *a, **kw):
        return self._d.textlength(*a, **kw) / S

    def rectangle(self, box, *a, **kw):
        return self._d.rectangle(self._box(box), *a, **kw)

    def rounded_rectangle(self, box, *a, **kw):
        if "radius" in kw:
            kw["radius"] = kw["radius"] * S
        if "width" in kw:
            kw["width"] = kw["width"] * S
        return self._d.rounded_rectangle(self._box(box), *a, **kw)

    def line(self, xy, *a, **kw):
        if "width" in kw:
            kw["width"] = kw["width"] * S
        return self._d.line([self._pt(p) for p in xy], *a, **kw)


def _blend(fg, bg, alpha):
    """alpha 为 fg 权重，模拟半透明。"""
    def rgb(c):
        c = c.lstrip("#")
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    a, b = rgb(fg), rgb(bg)
    return "#%02x%02x%02x" % tuple(int(a[i] * alpha + b[i] * (1 - alpha)) for i in range(3))


def _fit(draw, text, font, max_w):
    """按像素宽度截断并加省略号，保证胶囊不越界压到价格轴。"""
    if draw.textlength(text, font=font) <= max_w:
        return text
    out = text
    while out and draw.textlength(out + "…", font=font) > max_w:
        out = out[:-1]
    return out + "…"


def _wrap(draw, text, font, max_w):
    """按像素宽度折行（中文逐字，英文尽量按词）。"""
    lines, cur = [], ""
    for ch in text:
        trial = cur + ch
        if cur and draw.textlength(trial, font=font) > max_w:
            lines.append(cur)
            cur = ch
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines


def _draw_chart(draw, y0, bars, lv, levels, groups, pb):
    """画一个周期的 K 线 + 成交量 + 关键价位（右侧胶囊）+ 现价虚线，返回占用高度。"""
    h = CHART_H
    draw.rectangle([PAD, y0, W - PAD, y0 + h], fill=SURFACE, outline=BORDER)
    x0, x1 = PAD + 8, W - PAD - SIDE_W
    axis_x = W - PAD - 62          # 右侧价格刻度列左边界
    cap_x0, cap_x1 = x1 + 6, axis_x - 8
    top, bot = y0 + HEAD, y0 + h - 8
    plot_top = top + 4
    vol_top = bot - XAX_H - VOL_H
    vol_bot = bot - XAX_H
    plot_bot = vol_top - 4
    plot_w, plot_h = x1 - x0, plot_bot - plot_top

    # 标题
    f_title = _font(14)
    last = bars[-1]
    draw.text((x0, y0 + 6), "%s · %s · 最近 %d 根 · 截至 %s · 收盘 %.2f"
              % (pb["symbol"], lv, len(bars), _date(last), last["close"]),
              fill=INK, font=f_title)

    # Y 轴聚焦关键价位（箱体），避免远端高价把箱体压成底部窄带；K 线超出部分裁剪
    lp = [it["price"] for it in levels]
    if lp:
        lo, hi = min(lp), max(lp)
        pad = (hi - lo) * 0.12 or 1.0
        lo, hi = lo - pad, hi + pad
    else:
        lo, hi = min(b["low"] for b in bars), max(b["high"] for b in bars)
        pad = (hi - lo) * 0.04 or 1.0
        lo, hi = lo - pad, hi + pad
    cur = pb.get("current", last["close"])

    def py(price):
        return plot_bot - (price - lo) / (hi - lo) * plot_h

    def clamp_y(y):
        return max(plot_top, min(plot_bot, y))

    slot = plot_w / len(bars)
    bw = max(1.0, min(slot * 0.7, 12.0))

    # 组装显示项：同 group 合并为阴影带；其余为单线
    by_group = {}
    for it in levels:
        g = it.get("group")
        if g:
            by_group.setdefault(g, []).append(it)
    items = []
    for g, members in by_group.items():
        ps = sorted(m["price"] for m in members)
        label = ("%.2f–%.2f  %s" % (ps[0], ps[-1], groups.get(g, ""))) if ps[-1] - ps[0] > 0.02 \
                else ("%.2f  %s" % (ps[0], groups.get(g, "")))
        items.append({"kind": "band", "lo": ps[0], "hi": ps[-1],
                      "color": LEVEL_COLORS.get(members[0].get("side"), "#9ca3af"),
                      "label": label, "faint": False})
    for it in levels:
        if it.get("group"):
            continue
        items.append({"kind": "line", "lo": it["price"], "hi": it["price"],
                      "color": LEVEL_COLORS.get(it.get("side"), "#9ca3af"),
                      "label": ("%.2f  %s" % (it["price"], it["tag"])) if it.get("tag") else "",
                      "faint": it.get("faint", False)})
    if pb.get("bands_by_level", {}).get(lv):
        items = [it for it in items if it["kind"] == "band"]

    # 右侧价格刻度（Y 轴）+ 淡网格；与现价胶囊过近的刻度文字让位，避免压字
    f_ax = _font(10)
    cur_y = py(cur) if lo <= cur <= hi else None
    n_tick = 5
    for i in range(n_tick):
        p = lo + (hi - lo) * i / (n_tick - 1)
        y = py(p)
        draw.line([(x0, y), (axis_x, y)], fill=GRID, width=1)
        if cur_y is not None and abs(y - cur_y) < 12:
            continue
        t = "%.2f" % p
        draw.text((W - PAD - 4 - draw.textlength(t, font=f_ax), y - 6), t, fill=MUTED, font=f_ax)

    # 价位水平线 + 阴影带
    for it in items:
        yh, yl = py(it["hi"]), py(it["lo"])
        col = _blend(it["color"], SURFACE, 0.32) if it["faint"] else it["color"]
        if it["kind"] == "band":
            draw.rectangle([x0, yh, x1, yl], fill=_blend(it["color"], SURFACE, 0.10))
            draw.line([(x0, yh), (x1, yh)], fill=col, width=1)
            draw.line([(x0, yl), (x1, yl)], fill=col, width=1)
        elif it["faint"]:
            for xx in range(int(x0), int(x1), 10):
                draw.line([(xx, yh), (min(xx + 5, x1), yh)], fill=col, width=1)
        else:
            draw.line([(x0, yh), (x1, yh)], fill=col, width=1)

    # 现价虚线 + 右侧胶囊
    if lo <= cur <= hi:
        yc = py(cur)
        for xx in range(int(x0), int(axis_x), 10):
            draw.line([(xx, yc), (min(xx + 5, axis_x), yc)], fill=CURRENT_COL, width=1)
        t = "%.2f" % cur
        tw = draw.textlength(t, font=f_ax)
        draw.rectangle([axis_x + 2, yc - 8, W - PAD - 2, yc + 8], fill=CURRENT_COL)
        draw.text((W - PAD - 4 - tw, yc - 6), t, fill=SURFACE, font=f_ax)

    # 右侧价位胶囊（按 y 防重叠、钳制在绘图区内，绝不压 K 线）
    f_lbl = _font(11)
    labels = sorted([((py(it["hi"]) + py(it["lo"])) / 2, it) for it in items if it["label"]],
                    key=lambda t: t[0])
    prev_y = plot_top - 16
    for anchor, it in labels:
        ty = max(plot_top + 2, max(anchor - 7, prev_y))
        prev_y = ty + 16
        if ty > plot_bot - 12:
            ty = plot_bot - 12
        col = it["color"]
        pill_col = _blend(col, SURFACE, 0.12) if not it["faint"] else _blend(col, SURFACE, 0.06)
        txt_col = _blend(col, SURFACE, 0.55) if it["faint"] else col
        lbl = _fit(draw, it["label"], f_lbl, cap_x1 - cap_x0 - 8)
        tw = draw.textlength(lbl, font=f_lbl)
        draw.rectangle([cap_x0, ty - 1, cap_x0 + tw + 8, ty + 14],
                       fill=pill_col, outline=_blend(col, SURFACE, 0.45))
        draw.text((cap_x0 + 4, ty), lbl, fill=txt_col, font=f_lbl)
        draw.line([(x1, anchor), (cap_x0, anchor)], fill=_blend(col, SURFACE, 0.5), width=1)
        draw.line([(cap_x0, anchor), (cap_x0, ty + 6)], fill=_blend(col, SURFACE, 0.5), width=1)

    # 成交量柱（半透明，画在 K 线下方独立带）
    vols = [b.get("volume") or 0 for b in bars]
    vmax = max(vols) or 1
    for i, (b, v) in enumerate(zip(bars, vols)):
        cx = x0 + (i + 0.5) * slot
        vh = (v / vmax) * (vol_bot - vol_top)
        col = UP if b["close"] >= b["open"] else DOWN
        draw.rectangle([cx - bw / 2, vol_bot - vh, cx + bw / 2, vol_bot],
                       fill=_blend(col, SURFACE, 0.28))

    # K 线（Y 裁剪到绘图区）
    for i, b in enumerate(bars):
        yh, yl = py(b["high"]), py(b["low"])
        if yl < plot_top or yh > plot_bot:
            continue
        cx = x0 + (i + 0.5) * slot
        col = UP if b["close"] >= b["open"] else DOWN
        draw.line([(cx, clamp_y(yh)), (cx, clamp_y(yl))], fill=col, width=1)
        yo, yc = clamp_y(py(b["open"])), clamp_y(py(b["close"]))
        draw.rectangle([cx - bw / 2, min(yo, yc), cx + bw / 2, max(yo, yc)], fill=col)

    # 时间轴（基础刻度 + 关键日期，防重叠）
    ticks = [(0, _date(bars[0])), (len(bars) // 2, _date(bars[len(bars) // 2])),
             (len(bars) - 1, _date(bars[-1]) + (" " + _clock(bars[-1]) if lv != "daily" else ""))]
    for ex in pb.get("x_extra", {}).get(lv, []):
        for i, b in enumerate(bars):
            if str(b.get("date")) == ex["date"]:
                ticks.append((i, ex["label"]))
                break
    ticks.sort(key=lambda t: t[0])
    prev_right = -1e9
    for idx, lbl in ticks:
        cx = x0 + (idx + 0.5) * slot
        lw = draw.textlength(lbl, font=f_ax)
        lx = cx - lw / 2
        if lx < prev_right + 6:
            continue
        prev_right = lx + lw
        draw.text((lx, bot + 2), lbl, fill=MUTED, font=f_ax)
    return h


def _date(bar):
    d = str(bar.get("date") or "")
    return "%s-%s-%s" % (d[:4], d[4:6], d[6:8]) if len(d) == 8 else d


def _clock(bar):
    tk = bar.get("time_key")
    if not tk:
        return ""
    tz = datetime.timezone(datetime.timedelta(hours=bar.get("time_zone", -5)))
    return datetime.datetime.fromtimestamp(tk / 1000, tz).strftime("%H:%M")


# ---------------------------------------------------------------------------
# 卡片式仪表盘排版（两遍：先量高度，再绘制；measure==draw 同一套口径）
# ---------------------------------------------------------------------------
_PANEL = 20          # 面板内边距
_INNER = 18          # 卡片内边距
_R = 12              # 圆角


def _box(d, x, y, w, h, fill=SURFACE, outline=BORDER, r=_R, do=True):
    if do:
        d.rounded_rectangle([x, y, x + w, y + h], radius=r, fill=fill, outline=outline, width=1)


def _para(d, x, y, text, font, color, max_w, lh, do=True):
    """按宽度折行画一段文字（支持显式 \\n），返回占用高度。"""
    lines = []
    for para in str(text or "").split("\n"):
        lines += _wrap(d, para, font, max_w) if para else [""]
    if do:
        for i, ln in enumerate(lines):
            d.text((x, y + i * lh), ln, fill=color, font=font)
    return len(lines) * lh


def _pill(d, x, y, text, font, fg, bg, bd, pad_x=8, pad_y=3, do=True):
    """画一枚胶囊标签，返回宽度。"""
    tw = d.textlength(text, font=font)
    w = tw + 2 * pad_x
    h = font.size + 2 * pad_y + 2
    if do:
        d.rounded_rectangle([x, y, x + w, y + h], radius=6, fill=bg, outline=bd)
        d.text((x + pad_x, y + pad_y), text, fill=fg, font=font)
    return w


def _sec_head(d, x, y, w, title, hint="", do=True):
    f = _font(15)
    d.text((x, y), title, fill=INK, font=f)
    if hint:
        fh = _font(11)
        hw = d.textlength(hint, font=fh)
        d.text((x + w - hw, y + 3), hint, fill=MUTED, font=fh)
    return 22


def _header(d, x, y, w, m, do=True):
    fh1, fh2, f3 = _font(21), _font(12), _font(13)
    pw = w - 2 * _PANEL
    tx, ty = x + _PANEL, y + _PANEL
    # 左侧：ticker + session + headline + asOf
    tw = _pill(d, tx, ty, m["ticker"], _font(16), "#ffffff", INK, INK, 10, 3, do)
    if m.get("session"):
        _pill(d, tx + tw + 8, ty + 2, m["session"], fh2, WARN, WARN_BG, WARN_BD, 8, 2, do)
    h = _para(d, tx, ty + 36, m["headline"], fh1, INK, pw - 210, 28, do)
    _para(d, tx, ty + 36 + h + 4, "asOf %s · 缠论 × 价格行为静态边界卡" % m.get("asOf", "—"),
          _font(11), MUTED, pw - 210, 16, do)
    # 右侧：收盘价大字 + bias 徽章
    rx = x + w - _PANEL
    price = str(m.get("close", "—"))
    fbig = _font(34)
    pwidth = d.textlength(price, font=fbig)
    d.text((rx - pwidth, ty + 2), price, fill=INK, font=fbig)
    lab = "参考收盘"
    d.text((rx - d.textlength(lab, font=fh2), ty + 42), lab, fill=MUTED, font=fh2)
    if m.get("bias"):
        fb = _font(11)
        bias = _fit(d, m["bias"], fb, 210 - 16)   # 限宽不越右边界，与左侧 headline 预留对齐
        bw = d.textlength(bias, font=fb) + 16
        _pill(d, rx - bw, ty + 64, bias, fb, INK2, "#f1f5f9", BORDER, 8, 2, do)
    return 120


def _kpi(d, x, y, w, kpis, do=True):
    pw = w - 2 * _PANEL
    n = len(kpis) or 1
    gap = 10
    cw = (pw - gap * (n - 1)) / n
    f_lab, f_val, f_sub = _font(11), _font(17), _font(10)
    tone = {"up": LONG, "dn": SHORT, "warn": WARN}
    for i, k in enumerate(kpis):
        cx = x + _PANEL + i * (cw + gap)
        # 两遍量高：label 1 行 + value 1 行 + sub 1~2 行
        sub_lines = _wrap(d, k.get("sub", ""), f_sub, cw - 20)
        ch = 8 + 15 + 22 + len(sub_lines) * 14 + 6
        _box(d, cx, y, cw, ch, SUBTLE, BORDER, 8, do)
        d.text((cx + 10, y + 7), k.get("label", ""), fill=MUTED, font=f_lab)
        d.text((cx + 10, y + 23), k.get("value", ""),
               fill=tone.get(k.get("tone", ""), INK), font=f_val)
        for j, ln in enumerate(sub_lines):
            d.text((cx + 10, y + 47 + j * 14), ln, fill=MUTED, font=f_sub)
    return 8 + 15 + 22 + max(len(_wrap(d, k.get("sub", ""), f_sub, cw - 20)) for k in kpis) * 14 + 6 + 8


def _verdict(d, x, y, w, verdict, skip, do=True):
    pw = w - 2 * _PANEL
    gap = 12
    left = round(pw * 0.66)
    right = pw - left - gap
    f = _font(13)
    lh = 20
    l_lines = _wrap(d, verdict, f, left - 28)
    r_lines = _wrap(d, skip, _font(12), right - 28)
    h = max(28 + len(l_lines) * lh, 28 + len(r_lines) * 17) + 8
    lx, rx = x + _PANEL, x + _PANEL + left + gap
    _box(d, lx, y, left, h, "#f1f5f9", BORDER, 8, do)
    if do:
        d.rectangle([lx, y + 8, lx + 4, y + h - 8], fill=INK)
        d.text((lx + 14, y + 8), "核心结论", fill=MUTED, font=_font(11))
        for i, ln in enumerate(l_lines):
            d.text((lx + 14, y + 28 + i * lh), ln, fill=INK, font=f)
    _box(d, rx, y, right, h, "#f8fafc", "#94a3b8", 8, do)
    if do:
        d.text((rx + 12, y + 8), "主动放弃区间", fill=MUTED, font=_font(11))
        for i, ln in enumerate(r_lines):
            d.text((rx + 12, y + 28 + i * 17), ln, fill=INK2, font=_font(12))
    return h


def _plan_card(d, x, y, w, h, p, do=True):
    cls = p.get("dir", "watch")
    top, bg, bd = {"short": (SHORT, SHORT_BG, SHORT_BD),
                   "long": (LONG, LONG_BG, LONG_BD),
                   "watch": (WATCH, WATCH_BG, WATCH_BD)}[cls]
    _box(d, x, y, w, h, SURFACE, BORDER, 10, do)
    if do:
        d.rounded_rectangle([x, y, x + w, y + 4], radius=2, fill=top)
        cx = x + _INNER
        cy = y + 12
        # 顶部：rank + dir-tag + title + level
        rw = _pill(d, cx, cy, str(p.get("rank", "")), _font(12), "#ffffff", INK, INK, 6, 2, do)
        dw = _pill(d, cx + rw + 7, cy, p.get("dirLabel", ""), _font(11), top, bg, bd, 6, 2, do)
        lv = p.get("logicLevel", "")
        lvw = d.textlength(lv, font=_font(11)) + 14
        d.text((x + w - _INNER - lvw, cy + 3), lv, fill=INK2, font=_font(11))
        title_x = cx + rw + dw + 16
        title_max = x + w - _INNER - lvw - title_x - 8
        d.text((title_x, cy + 1), _fit(d, p.get("title", ""), _font(15), title_max),
               fill=INK, font=_font(15))
        # KV 行
        ky = cy + 30
        fk, fv = _font(12), _font(13)
        for label, key in (("触发条件", "trigger"), ("主防守", "stop"), ("远端 OCO", "oco")):
            d.text((cx, ky), label, fill=MUTED, font=fk)
            for j, ln in enumerate(_wrap(d, p.get(key, ""), fv, w - 2 * _INNER - 76)):
                d.text((cx + 76, ky + j * 18), ln, fill=INK, font=fv)
            ky += max(1, len(_wrap(d, p.get(key, ""), fv, w - 2 * _INNER - 76))) * 18 + 4
        # 目标赔率胶囊
        d.text((cx, ky), "目标赔率", fill=MUTED, font=fk)
        px = cx + 76
        for t in p.get("targets", []):
            txt = "%s %s" % (t.get("label", ""), t.get("rr", ""))
            good = t.get("good", False)
            px += _pill(d, px, ky - 1, txt, _font(11),
                        "#3730a3" if good else INK,
                        "#eef2ff" if good else "#f1f5f9",
                        "#c7d2fe" if good else BORDER, 7, 2, do) + 6
        # 底部 note + probTag
        fy = y + h - 26
        d.line([(cx, fy - 4), (x + w - _INNER, fy - 4)], fill=GRID, width=1)
        prob = p.get("probTag", "")
        pw2 = d.textlength(prob, font=_font(11)) + 16
        _pill(d, x + w - _INNER - pw2, fy, prob, _font(11), INK2, SUBTLE, BORDER, 8, 2, do)
        note_lines = _wrap(d, p.get("note", ""), _font(11), w - 2 * _INNER - pw2 - 10)
        for j, ln in enumerate(note_lines[:2]):
            d.text((cx, fy + 2 + j * 15), ln, fill=MUTED, font=_font(11))


def _plan_h(d, x, y, w, p, do=True):
    fk, fv = _font(12), _font(13)
    vw = w - 2 * _INNER - 76
    ky = 12 + 30
    for key in ("trigger", "stop", "oco"):
        ky += max(1, len(_wrap(d, p.get(key, ""), fv, vw))) * 18 + 4
    # 目标胶囊一行(≈22) + 底部分隔/note(26) + 缓冲
    return ky + 56


def _levels_table(d, x, y, w, levels, do=True):
    iw = w - 2 * _INNER
    cols = [0.10, 0.19, 0.12, 0.17, 0.42]
    widths = [round(iw * c) for c in cols]
    widths[-1] += iw - sum(widths)
    heads = ["级别", "活跃区间", "锁死", "当前位置", "关键备注（去重后）"]
    f, fh = _font(12), _font(11)
    hh, pad, lh = 24, 6, 17
    cx = [x + _INNER]
    for cw in widths[:-1]:
        cx.append(cx[-1] + cw)
    if do:
        for i, h in enumerate(heads):
            d.rectangle([cx[i], y, cx[i] + widths[i], y + hh], fill=SUBTLE, outline=BORDER)
            d.text((cx[i] + pad, y + 5), h, fill=MUTED, font=fh)
    cy = y + hh
    pos_c = {"below": SHORT, "above": LONG, "in": INK2}
    for r, row in enumerate(levels):
        vals = [row.get("tf", ""), row.get("box", ""), "● " + row.get("lock", "双锁"),
                row.get("posLabel", ""), row.get("note", "")]
        wrapped = [_wrap(d, str(v), f, widths[i] - 2 * pad) for i, v in enumerate(vals)]
        rh = max(len(w0) for w0 in wrapped) * lh + 2 * pad
        if do:
            for i, lines in enumerate(wrapped):
                d.rectangle([cx[i], cy, cx[i] + widths[i], cy + rh], fill=SURFACE, outline=GRID)
                col = pos_c.get(row.get("pos", ""), INK2) if i == 3 else (INK if i == 0 else INK2)
                for j, ln in enumerate(lines):
                    d.text((cx[i] + pad, cy + pad + j * lh), ln, fill=col, font=f)
        cy += rh
    return hh + sum(max(len(_wrap(d, str(row.get(k, "")), f, widths[i] - 2 * pad))
                        for i, k in enumerate(("tf", "box", "lock", "posLabel", "note"))) * lh + 2 * pad
                    for row in levels)


def _bullets(d, x, y, w, items, title, warn=False, do=True):
    iw = w - 2 * _INNER
    f, fh = _font(12), _font(13)
    lh = 18
    wrapped = [_wrap(d, "· " + str(it), f, iw - 4) for it in items]
    h = 26 + sum(len(w0) * lh for w0 in wrapped) + 8 + 8
    if do:
        _box(d, x, y, w, h, WARN_BG if warn else SUBTLE, WARN_BD if warn else BORDER, 8, do)
        d.text((x + _INNER, y + 8), title, fill=WARN if warn else INK, font=fh)
        cy = y + 26
        for lines in wrapped:
            for ln in lines:
                d.text((x + _INNER, cy), ln, fill=INK2, font=f)
                cy += lh
    return h


def _dash(d, x, y, w, pb, do=True):
    """决策卡仪表盘主体，返回占用高度。"""
    pw = w - 2 * PAD
    m = pb.get("meta", {})
    cy = y
    # 1 header：先量高 → 画白底面板 → 再画内容
    hh = _header(d, x, cy, pw, m, False)
    _box(d, x, cy, pw, hh, SURFACE, BORDER, _R, do)
    _header(d, x, cy, pw, m, do)
    cy += hh + GAP
    # 2 kpi
    kh = _kpi(d, x, cy, pw, m.get("kpis", []), False)
    _box(d, x, cy, pw, kh, SURFACE, BORDER, _R, do)
    _kpi(d, x, cy, pw, m.get("kpis", []), do)
    cy += kh + GAP
    # 3 verdict + skip
    vh = _verdict(d, x, cy, pw, pb.get("verdict", ""), pb.get("skipZone", ""), False)
    _box(d, x, cy, pw, vh, SURFACE, BORDER, _R, do)
    _verdict(d, x, cy, pw, pb.get("verdict", ""), pb.get("skipZone", ""), do)
    cy += vh + GAP
    # 4 plans 2x2
    sh = _sec_head(d, x + 4, cy, pw, "可等待剧本（赔率优先 · 最多 4 档）",
                   "含滑点 R:R；紫框表示 ≥ 2:1", do)
    cy += sh + 4
    plans = pb.get("plans", [])
    gap = 12
    cw = (pw - gap) / 2
    ph = max([_plan_h(d, 0, 0, cw, p, False) for p in plans] or [0])
    for i, p in enumerate(plans):
        px = x + (i % 2) * (cw + gap)
        py = cy + (i // 2) * (ph + gap)
        _plan_card(d, px, py, cw, ph, p, do)
    cy += max(1, (len(plans) + 1) // 2) * (ph + gap)
    # 5 前提去重（用户强调的地基，单独一条）
    dedup = pb.get("dedup")
    if dedup:
        dh = _bullets(d, x, cy, pw, dedup if isinstance(dedup, list) else [dedup],
                      "前提 · 多级别同源去重（哪些周期走同一笔，避免重复计数）", False, do)
        cy += dh + GAP
    # 6 lower grid: levels table + friction/pa
    left = round(pw * 0.62)
    right = pw - left - GAP
    friction, pa = pb.get("friction", []), pb.get("pa", [])
    lh = _levels_table(d, x, cy, left, pb.get("levels", []), False)
    fh = _bullets(d, x + left + GAP, cy, right, friction,
                  "⚠ 交易摩擦 · 反拥挤警示", True, False) if friction else 0
    pah = _bullets(d, x + left + GAP, cy + fh + (GAP if fh and pa else 0), right, pa,
                   "价格行为（PA）补充", False, False) if pa else 0
    lbox_h = max(lh + 2 * _INNER, fh + (GAP if fh and pa else 0) + pah)
    _box(d, x, cy, left, lbox_h, SURFACE, BORDER, _R, do)
    _levels_table(d, x, cy, left, pb.get("levels", []), do)
    if friction:
        _bullets(d, x + left + GAP, cy, right, friction,
                 "⚠ 交易摩擦 · 反拥挤警示", True, do)
    if pa:
        _bullets(d, x + left + GAP, cy + fh + (GAP if fh else 0), right, pa,
                 "价格行为（PA）补充", False, do)
    cy += lbox_h
    return cy - y


def render(pb):
    chart_levels = pb.get("chart_levels", pb.get("levels", []))
    groups = pb.get("groups", {})
    bars_by_lv = {}
    for lv in pb["levels_to_show"]:
        doc = l2_in.kline_doc(pb["symbol"], lv)
        bars = (doc or {}).get("bars") or []
        if bars:
            n = pb.get("bars_by_level", {}).get(lv, pb["bars"])
            bars_by_lv[lv] = bars[-n:]
    if not bars_by_lv:
        raise SystemExit("[ERROR] 没有可用 K 线：" + pb["symbol"])

    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    dash_h = _dash(probe, 0, 0, W, pb, False)
    chart_h = len(bars_by_lv) * (CHART_H + GAP)
    total_h = PAD + dash_h + GAP + chart_h + PAD

    img = Image.new("RGB", (W, total_h), BG)
    d = ImageDraw.Draw(img)
    _dash(d, 0, PAD, W, pb, True)
    y = PAD + dash_h + GAP
    for lv, bars in bars_by_lv.items():
        y += _draw_chart(d, y, bars, lv, chart_levels, groups, pb)
        y += GAP
    return img


def _send(png_bytes, pb):
    cfg = envfile.read()
    token, channel = cfg.get("DISCORD_TOKEN"), cfg.get("DISCORD_CHANNEL_ID")
    if not token or not channel:
        raise SystemExit("[ERROR] .env 缺 DISCORD_TOKEN / DISCORD_CHANNEL_ID")
    boundary = "----playbook" + uuid.uuid4().hex
    payload = json.dumps({"content": "📊 %s 剧本图（数据截止 %s）"
                          % (pb["symbol"], pb.get("asOf", "—")),
                          "allowed_mentions": {"parse": []}}, ensure_ascii=False).encode("utf-8")
    parts = []
    parts.append(("--" + boundary + "\r\n"
                  + 'Content-Disposition: form-data; name="payload_json"\r\n'
                  + "Content-Type: application/json\r\n\r\n").encode("utf-8")
                 + payload + b"\r\n")
    parts.append(("--" + boundary + "\r\n"
                  + 'Content-Disposition: form-data; name="files[0]"; filename="%s.png"\r\n'
                    % pb["symbol"].replace(".", "_")
                  + "Content-Type: image/png\r\n\r\n").encode("utf-8")
                 + png_bytes + b"\r\n")
    parts.append(("--" + boundary + "--\r\n").encode("utf-8"))
    body = b"".join(parts)
    url = "https://discord.com/api/v10/channels/%s/messages" % channel
    req = urllib.request.Request(
        url, data=body,
        headers={"Content-Type": "multipart/form-data; boundary=" + boundary,
                 "User-Agent": "DiscordBot (https://example.com, 1.0)",
                 "Authorization": "Bot " + str(token)})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.status == 200, "HTTP %d" % r.status
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read().decode("utf-8", "replace")).get("message", "")
        except Exception:
            detail = ""
        return False, "HTTP %d %s" % (exc.code, detail[:120])


def _load_playbook(data):
    """从文件路径或 '-'（stdin）读剧本 JSON。"""
    try:
        if data == "-":
            pb = json.load(sys.stdin)
        else:
            with open(data, encoding="utf-8") as f:
                pb = json.load(f)
    except (OSError, ValueError) as exc:
        raise SystemExit("[ERROR] 读剧本失败 %s：%s" % (data, exc))
    if not isinstance(pb, dict) or not pb.get("symbol"):
        raise SystemExit("[ERROR] 剧本 JSON 缺 symbol 或不是对象")
    return pb


def main():
    ap = argparse.ArgumentParser(description="剧本 JSON → 图片 → Discord")
    ap.add_argument("--data", required=True, help="剧本 JSON 文件路径，'-' 表示 stdin")
    ap.add_argument("--no-send", action="store_true", help="只出图不发送")
    ap.add_argument("--out", default=None, help="图片输出路径")
    args = ap.parse_args()
    pb = _load_playbook(args.data)
    img = render(pb)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    png = buf.getvalue()
    out = args.out or os.path.join(_REPO, "output", "playbook",
                                   pb["symbol"].replace(".", "_") + ".png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "wb") as f:
        f.write(png)
    print("已出图：%s (%d×%d, %d 字节)" % (out, img.width, img.height, len(png)))
    if not args.no_send:
        ok, detail = _send(png, pb)
        print("Discord：" + ("已发送 " if ok else "发送失败 ") + detail)


if __name__ == "__main__":
    main()
