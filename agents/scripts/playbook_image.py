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
W = 1200
PAD = 16
HEAD = 28
GAP = 10
CHART_H = 248
SIDE_W = 250        # 右侧价位胶囊 + 价格刻度列
VOL_H = 32          # 半透明成交量带
XAX_H = 16
BG = "#ffffff"
INK = "#111827"
MUTED = "#6b7280"
GRID = "#e5e7eb"
UP = "#16a34a"
DOWN = "#dc2626"
LEVEL_COLORS = {"up": "#dc2626", "down": "#2563eb", "mid": "#9ca3af"}
CURRENT_COL = "#111827"
FONT_PATH = "/System/Library/Fonts/STHeiti Medium.ttc"


def _font(size):
    try:
        return ImageFont.truetype(FONT_PATH, size)
    except OSError:
        return ImageFont.load_default()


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
    draw.rectangle([PAD, y0, W - PAD, y0 + h], fill=BG, outline=GRID)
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
        col = _blend(it["color"], BG, 0.32) if it["faint"] else it["color"]
        if it["kind"] == "band":
            draw.rectangle([x0, yh, x1, yl], fill=_blend(it["color"], BG, 0.10))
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
        draw.text((W - PAD - 4 - tw, yc - 6), t, fill=BG, font=f_ax)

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
        pill_col = _blend(col, BG, 0.12) if not it["faint"] else _blend(col, BG, 0.06)
        txt_col = _blend(col, BG, 0.55) if it["faint"] else col
        lbl = _fit(draw, it["label"], f_lbl, cap_x1 - cap_x0 - 8)
        tw = draw.textlength(lbl, font=f_lbl)
        draw.rectangle([cap_x0, ty - 1, cap_x0 + tw + 8, ty + 14],
                       fill=pill_col, outline=_blend(col, BG, 0.45))
        draw.text((cap_x0 + 4, ty), lbl, fill=txt_col, font=f_lbl)
        draw.line([(x1, anchor), (cap_x0, anchor)], fill=_blend(col, BG, 0.5), width=1)
        draw.line([(cap_x0, anchor), (cap_x0, ty + 6)], fill=_blend(col, BG, 0.5), width=1)

    # 成交量柱（半透明，画在 K 线下方独立带）
    vols = [b.get("volume") or 0 for b in bars]
    vmax = max(vols) or 1
    for i, (b, v) in enumerate(zip(bars, vols)):
        cx = x0 + (i + 0.5) * slot
        vh = (v / vmax) * (vol_bot - vol_top)
        col = UP if b["close"] >= b["open"] else DOWN
        draw.rectangle([cx - bw / 2, vol_bot - vh, cx + bw / 2, vol_bot],
                       fill=_blend(col, BG, 0.28))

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


def render(pb):
    levels = pb["levels"]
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

    # 先量文字块高度
    probe = Image.new("RGB", (10, 10))
    pd = ImageDraw.Draw(probe)
    f_h1, f_h2, f_body = _font(20), _font(15), _font(13)
    text_w = W - 2 * PAD - 24
    head_lines = _wrap(pd, pb["title"], f_h1, text_w)
    badge_lines = _wrap(pd, pb["badge"], _font(11), text_w)
    conc_lines = _wrap(pd, pb["conclusion"], f_body, text_w)
    scen_lines = []
    for s in pb["scenarios"]:
        idx = int(s.split(".", 1)[0]) if s and s[0].isdigit() else 0
        best = idx in pb.get("best_scenarios", [])
        scen_lines += [(ln, best) for ln in _wrap(pd, s, f_body, text_w)]
    fric_lines = _wrap(pd, pb["friction"], f_body, text_w)
    note_lines = _wrap(pd, pb["note"], _font(11), text_w)

    lh = 20
    sections = 6  # 标题/徽章/结论/剧本/摩擦/备注
    text_h = (len(head_lines) + len(badge_lines) + len(conc_lines) +
              len(scen_lines) + len(fric_lines) + len(note_lines)) * lh + sections * 26
    chart_h = len(bars_by_lv) * (CHART_H + GAP)
    total_h = PAD + text_h + GAP + chart_h + PAD

    img = Image.new("RGB", (W, total_h), BG)
    d = ImageDraw.Draw(img)
    y = PAD

    def block(lines, font, color, label=None, gap=10, bg=None):
        nonlocal y
        if label:
            d.text((PAD + 4, y), label, fill=color, font=f_h2)
            y += 22
        for ln in lines:
            is_best = False
            row_bg = bg
            if isinstance(ln, tuple):
                ln, is_best = ln
                if is_best:
                    row_bg = "#fef2f2"
            if row_bg:
                d.rectangle([PAD + 1, y - 2, W - PAD - 1, y + lh - 1], fill=row_bg)
            d.text((PAD + 4, y), ln, fill=INK if color != MUTED else MUTED, font=font)
            y += lh
        y += gap

    block(head_lines, f_h1, INK, gap=4)
    block(badge_lines, _font(11), MUTED, gap=8, bg="#f3f4f6")
    block(conc_lines, f_body, MUTED, label="核心结论", gap=8)
    block(scen_lines, f_body, INK, label="剧本与触发/防守/目标", gap=8)
    block(fric_lines, f_body, "#1d4ed8", label="【交易摩擦】反拥挤体检", gap=8)
    block(note_lines, _font(11), MUTED, label="口径与风险", gap=4)

    y += GAP
    for lv, bars in bars_by_lv.items():
        y += _draw_chart(d, y, bars, lv, levels, groups, pb)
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
