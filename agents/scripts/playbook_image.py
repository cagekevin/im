#!/usr/bin/env python3
"""把「核实过的剧本」渲染成结构化卡片图（仪表盘 + K线 + 关键价位），发到 Discord。

定位：技术分析师附属工具（CONVENTIONS §1.4），不进 L1/L2/L3 运行时。
只读已落盘 K 线（l2_in.kline_doc），支持单图或 --split 双图发送（Discord Bot API multipart）。
每次出图同时在同目录生成电脑端完整剧本 HTML（同名 .html，默认 agents/output/playbook/US_XXX.html），供用户直接打开看全文。

用法：
    python3 agents/scripts/playbook_image.py --data <单票注册剧本JSON>
    python3 agents/scripts/playbook_image.py --symbol US.XXX --no-send
    python3 agents/scripts/playbook_image.py --data <单票注册剧本JSON> --split
    python3 agents/scripts/playbook_image.py --data <json> --no-send --out /tmp/x.png
    cat <json> | python3 agents/scripts/playbook_image.py --data -
"""
import argparse
import base64
import datetime
import io
import json
import math
import os
import sys
import urllib.error
import urllib.request
import uuid

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(os.path.dirname(_HERE))
_L2 = os.path.join(_REPO, "l2-compute")
_TRADING = os.path.join(_REPO, "l3-analysis", "trading_system")
for _p in (_L2, os.path.join(_REPO, "common"), _TRADING):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

try:
    import indicators
    import l2_in  # noqa: E402
except ImportError:
    l2_in = None

try:
    import envfile  # noqa: E402
except ImportError:
    envfile = None

import playbook_doc  # noqa: E402  电脑端完整剧本 HTML 的唯一 owner（运行时模块，离线脚本只读复用）

# ---------------------------------------------------------------------------
# 全局设计令牌（1280 宽仪表盘，统一 20px 外边距 / 16px 内边距 / 14px 面板间距）
# ---------------------------------------------------------------------------
W = 1280
PAD = 20          # 页面左右/上下外边距
INNER_PAD = 16    # 面板与卡片统一内边距
GAP = 14          # 顶层面板间距
CARD_GAP = 10     # 同级卡片间距
R = 12            # 大面板圆角
R_SM = 8          # 内嵌卡片圆角

CHART_H = 286     # 单个 K 线图卡片总高度
CHART_HEAD_H = 34
AXIS_W = 66       # 右侧 Y 轴价格刻度宽度
CAP_W = 216       # 右侧价位胶囊列宽度
VOL_H = 36        # 成交量区高度
XAX_H = 18        # X 轴时间刻度高度（严格位于卡片底边之内）

S = 2             # 2x 超采样抗锯齿

# 移动端开关：--mobile 时由 _apply_mobile_tokens() 覆盖上面的令牌为竖屏单列尺寸
MOBILE = False


def _apply_mobile_tokens():
    """切到 750 逻辑宽 × 2x 超采样、单列卡片流的移动端令牌。"""
    global MOBILE, W, PAD, INNER_PAD, GAP, CARD_GAP, R, R_SM
    global CHART_H, CHART_HEAD_H, AXIS_W, CAP_W, VOL_H, XAX_H
    MOBILE = True
    W = 750
    PAD = 16
    INNER_PAD = 14
    GAP = 12
    CARD_GAP = 10
    R = 12
    R_SM = 8
    CHART_H = 330
    CHART_HEAD_H = 36
    AXIS_W = 56       # 仅保留紧凑 Y 轴，价位标签改画在图内避免挤占 K 线
    CAP_W = 0         # 关闭宽胶囊列
    VOL_H = 40
    XAX_H = 20

# 美股语义配色
BG = "#eef2f6"
SURFACE = "#ffffff"
SUBTLE = "#f8fafc"
TINT = "#f1f5f9"
BORDER = "#dde5ee"
GRID = "#e5e7eb"
INK = "#0f172a"
INK2 = "#334155"
MUTED = "#64748b"

LONG = "#059669"
LONG_BG = "#ecfdf5"
LONG_BD = "#a7f3d0"

SHORT = "#dc2626"
SHORT_BG = "#fef2f2"
SHORT_BD = "#fecaca"

WATCH = "#2563eb"
WATCH_BG = "#eff6ff"
WATCH_BD = "#bfdbfe"

WARN = "#b45309"
WARN_ACCENT = "#d97706"
WARN_BG = "#fffbeb"
WARN_BD = "#fcd34d"

GOOD_FG = "#3730a3"
GOOD_BG = "#eef2ff"
GOOD_BD = "#c7d2fe"

UP = "#16a34a"
DOWN = "#dc2626"
EMA_COL = "#f59e0b"
CURRENT_COL = "#111827"
LEVEL_COLORS = {"up": "#dc2626", "down": "#2563eb", "mid": "#64748b"}

# ---------------------------------------------------------------------------
# 字体加载与缓存（避免重复 truetype 构造；纯 ASCII 走 HelveticaNeue，中文/特殊符号走 CJK）
# ---------------------------------------------------------------------------
_CJK_REG = [
    ("/System/Library/Fonts/PingFang.ttc", 0),
    ("/System/Library/Fonts/Supplemental/SourceHanSansSC-Regular.otf", 0),
    ("/Library/Fonts/SourceHanSansSC-Regular.otf", 0),
    (os.path.expanduser("~/Library/Fonts/SourceHanSansSC-Regular.otf"), 0),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 2),
    ("/usr/share/fonts/truetype/noto/NotoSansSC-Regular.otf", 0),
    ("/System/Library/Fonts/Supplemental/msyh.ttc", 0),
    ("/Library/Fonts/msyh.ttf", 0),
    ("/System/Library/Fonts/Hiragino Sans GB.ttc", 0),
    ("/System/Library/Fonts/STHeiti Light.ttc", 1),
]
_CJK_BOLD = [
    ("/System/Library/Fonts/PingFang.ttc", 1),
    ("/System/Library/Fonts/Supplemental/SourceHanSansSC-Bold.otf", 0),
    ("/Library/Fonts/SourceHanSansSC-Bold.otf", 0),
    (os.path.expanduser("~/Library/Fonts/SourceHanSansSC-Bold.otf"), 0),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 2),
    ("/usr/share/fonts/truetype/noto/NotoSansSC-Bold.otf", 0),
    ("/System/Library/Fonts/Supplemental/msyhbd.ttc", 0),
    ("/System/Library/Fonts/Hiragino Sans GB.ttc", 2),
    ("/System/Library/Fonts/STHeiti Medium.ttc", 1),
]
_NUM_REG = [
    ("/System/Library/Fonts/HelveticaNeue.ttc", 0),
    ("/System/Library/Fonts/Supplemental/Arial.ttf", 0),
    ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", 0),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 0),
]
_NUM_BOLD = [
    ("/System/Library/Fonts/HelveticaNeue.ttc", 1),
    ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 0),
    ("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", 0),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 0),
]

_PICK_CACHE = {}
_FONT_CACHE = {}

# 仅纯 ASCII 字母/数字/常用符号/空格切给西文字体；其余（中文、×、≈、–、—、≥、≤、·、→、…）走 CJK
_WESTERN_CHARS = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789.,:%+-/$<>=([])_ ")
# 折行保护 token：保持价格、百分比、英文缩写、带小数/负号区间不被拆成两行
_TOKEN_CHARS = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789.,:%+-~≈×−–/$<>=([])_")
_NO_LINE_START = set(".,:%):；，。！？、】）》]")


def _split_western(txt):
    """按「西文字符段（含空格）/ 其它」切段 → [(段, 是否西文), ...]。"""
    out, cur, cur_w = [], "", None
    for ch in txt:
        w = ch in _WESTERN_CHARS
        if cur and w != cur_w:
            out.append((cur, cur_w))
            cur = ""
        cur += ch
        cur_w = w
    if cur:
        out.append((cur, cur_w))
    return out


def _tokens(text):
    """折行 token：token 字符块 / 空白块 / 其它单字符。"""
    out, cur, kind = [], "", None
    for ch in text:
        if ch in _TOKEN_CHARS:
            k = "t"
        elif ch.isspace():
            k = "s"
        else:
            k = "c"
        if k == "c":
            if cur:
                out.append(cur)
                cur, kind = "", None
            out.append(ch)
            continue
        if cur and k != kind:
            out.append(cur)
            cur = ""
        cur += ch
        kind = k
    if cur:
        out.append(cur)
    return out


def _numbers(text):
    """抽字符串里的数字（含小数）→ [float, ...]。"""
    out, i, n = [], 0, len(text)
    while i < n:
        if text[i].isdigit():
            j = i + 1
            while j < n and text[j].isdigit():
                j += 1
            if j + 1 < n and text[j] == "." and text[j + 1].isdigit():
                j += 2
                while j < n and text[j].isdigit():
                    j += 1
            out.append(float(text[i:j]))
            i = j
        else:
            i += 1
    return out


def _pick(cands):
    key = tuple(cands)
    if key not in _PICK_CACHE:
        found = ("", 0)
        for p, idx in cands:
            if not os.path.exists(p):
                continue
            try:
                ImageFont.truetype(p, 12, index=idx)
                found = (p, idx)
                break
            except OSError:
                continue
        _PICK_CACHE[key] = found
    return _PICK_CACHE[key]


def _font(size, bold=False, num=False):
    key = (int(size), bool(bold), bool(num))
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    p, idx = _pick((_NUM_BOLD if bold else _NUM_REG) if num else (_CJK_BOLD if bold else _CJK_REG))
    f = None
    if p:
        try:
            f = ImageFont.truetype(p, int(size) * S, index=idx)
        except OSError:
            f = None
    if f is None:
        try:
            f = ImageFont.load_default(size=int(size) * S)
        except TypeError:
            f = ImageFont.load_default()
    f._size = int(size)
    f._bold = bool(bold)
    f._num = bool(num)
    f._is_ft = isinstance(f, ImageFont.FreeTypeFont)
    _FONT_CACHE[key] = f
    return f


def _rgb(c):
    s = str(c or "#000000").lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) != 6:
        return (0, 0, 0)
    try:
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    except ValueError:
        return (0, 0, 0)


def _blend(fg, bg, alpha):
    a, b = _rgb(fg), _rgb(bg)
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(a[i] * alpha + b[i] * (1 - alpha)))) for i in range(3))


class _ScaledDraw:
    """2x 超采样绘图代理：坐标统一用逻辑像素，混排文本统一按 anchor='ls' 对齐同一基线。"""

    def __init__(self, img):
        self._img = img
        self._d = ImageDraw.Draw(img)
        self._metric_cache = {}

    def _pt(self, p):
        return (p[0] * S, p[1] * S)

    def _box(self, b):
        return [b[0] * S, b[1] * S, b[2] * S, b[3] * S]

    def _vmetrics(self, font):
        key = (id(font), getattr(font, "_size", 12))
        if key not in self._metric_cache:
            if getattr(font, "_is_ft", False):
                try:
                    _, top, _, bot = font.getbbox("国Ag0", anchor="ls")
                    self._metric_cache[key] = (top / S, bot / S)
                except (ValueError, TypeError):
                    sz = getattr(font, "_size", 12)
                    self._metric_cache[key] = (-sz * 0.85, sz * 0.2)
            else:
                sz = getattr(font, "_size", 12)
                self._metric_cache[key] = (-sz * 0.85, sz * 0.2)
        return self._metric_cache[key]

    @staticmethod
    def _segments(text, font):
        txt = str(text or "")
        if not txt:
            return []
        if getattr(font, "_num", False):
            return [(txt, font)]
        size = getattr(font, "_size", 12)
        bold = getattr(font, "_bold", False)
        nf = _font(size, bold=bold, num=True)
        # 若西文字体未找到则不切分，避免空转
        if not getattr(nf, "_is_ft", False) or nf is font:
            return [(txt, font)]
        out = []
        for seg, is_western in _split_western(txt):
            out.append((seg, nf if is_western else font))
        return out

    def textlength(self, text, font=None):
        f = font or _font(12)
        return sum(self._d.textlength(seg, font=sf) for seg, sf in self._segments(text, f)) / S

    def text(self, xy, text, fill=INK, font=None, anchor=None):
        txt = str(text or "")
        if not txt:
            return
        f = font or _font(12)
        segs = self._segments(txt, f)
        x, y = xy
        top, bot = self._vmetrics(f)
        if anchor == "lm":
            by = y - (top + bot) / 2.0
        elif anchor == "ls":
            by = y
        else:
            # 默认将 y 视为视觉行盒顶部
            by = y - top
        cx = x
        for seg, sf in segs:
            if getattr(sf, "_is_ft", False):
                self._d.text((cx * S, by * S), seg, fill=fill, font=sf, anchor="ls")
            else:
                self._d.text((cx * S, y * S), seg, fill=fill, font=sf)
            cx += self._d.textlength(seg, font=sf) / S

    def rectangle(self, box, **kw):
        if "width" in kw:
            kw["width"] = max(1, int(round(kw["width"] * S)))
        return self._d.rectangle(self._box(box), **kw)

    def rounded_rectangle(self, box, **kw):
        if "radius" in kw:
            kw["radius"] = kw["radius"] * S
        if "width" in kw:
            kw["width"] = max(1, int(round(kw["width"] * S)))
        return self._d.rounded_rectangle(self._box(box), **kw)

    def line(self, xy, **kw):
        if "width" in kw:
            kw["width"] = max(1, int(round(kw["width"] * S)))
        return self._d.line([self._pt(p) for p in xy], **kw)

    def dashed_h(self, x0, x1, y, fill, width=1, dash=5, gap=5):
        xx = float(x0)
        while xx < x1:
            self.line([(xx, y), (min(xx + dash, x1), y)], fill=fill, width=width)
            xx += dash + gap

    def ellipse(self, box, **kw):
        if "width" in kw:
            kw["width"] = max(1, int(round(kw["width"] * S)))
        return self._d.ellipse(self._box(box), **kw)

    def polygon(self, pts, **kw):
        return self._d.polygon([self._pt(p) for p in pts], **kw)

    def top_band(self, x, y, w, band_h, radius, fill):
        """在圆角卡片顶部填充裁切到圆角的色带（彻底避免顶条戳破圆角）。"""
        w_px = max(1, int(round(w * S)))
        bh_px = max(1, int(round(band_h * S)))
        r_px = max(0, int(round(radius * S)))
        mask_h = max(bh_px, 2 * r_px + 2)
        mask = Image.new("L", (w_px, mask_h), 0)
        md = ImageDraw.Draw(mask)
        md.rounded_rectangle([0, 0, w_px - 1, mask_h - 1], radius=r_px, fill=255)
        strip = mask.crop((0, 0, w_px, bh_px))
        self._img.paste(_rgb(fill), (int(round(x * S)), int(round(y * S))), strip)

    def left_accent(self, x, y, w_bar, h, fill, radius=2):
        self.rounded_rectangle([x, y, x + w_bar, y + h], radius=radius, fill=fill)

    def left_band(self, x, y, w, h, band_w, radius, fill):
        """在圆角卡片左侧填充裁切到圆角的竖色带：上下顶到边、不戳破圆角。"""
        w_px = max(1, int(round(w * S)))
        h_px = max(1, int(round(h * S)))
        bw_px = max(1, int(round(band_w * S)))
        r_px = max(0, int(round(radius * S)))
        mask = Image.new("L", (w_px, h_px), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, w_px - 1, h_px - 1], radius=r_px, fill=255)
        strip = mask.crop((0, 0, bw_px, h_px))
        self._img.paste(_rgb(fill), (int(round(x * S)), int(round(y * S))), strip)


# ---------------------------------------------------------------------------
# 文本折行 / 截断 / 通用组件
# ---------------------------------------------------------------------------
def _fit(d, text, font, max_w):
    txt = str(text or "")
    if max_w <= 0:
        return ""
    if d.textlength(txt, font=font) <= max_w:
        return txt
    out = txt
    while out and d.textlength(out + "…", font=font) > max_w:
        out = out[:-1]
    return (out + "…") if out else "…"


def _force_break(d, token, font, max_w):
    """超长无空格 token 强行按字符断开，保证绝不溢出边框。"""
    parts, cur = [], ""
    for ch in token:
        if cur and d.textlength(cur + ch, font=font) > max_w:
            parts.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        parts.append(cur)
    return parts or [""]


def _wrap(d, text, font, max_w):
    txt = str(text or "")
    if not txt:
        return [""]
    lines = []
    for raw_para in txt.split("\n"):
        if not raw_para:
            lines.append("")
            continue
        cur = ""
        for tk in _tokens(raw_para):
            if not cur and tk.isspace():
                continue
            trial = cur + tk
            if cur and d.textlength(trial, font=font) > max_w:
                if tk in _NO_LINE_START:
                    lines.append(trial.rstrip())
                    cur = ""
                else:
                    lines.append(cur.rstrip())
                    cur = "" if tk.isspace() else tk
                    if cur and d.textlength(cur, font=font) > max_w:
                        broken = _force_break(d, cur, font, max_w)
                        lines.extend(broken[:-1])
                        cur = broken[-1]
            else:
                if not cur and d.textlength(tk, font=font) > max_w:
                    broken = _force_break(d, tk, font, max_w)
                    lines.extend(broken[:-1])
                    cur = broken[-1]
                else:
                    cur = trial
        if cur:
            lines.append(cur.rstrip())
    return lines or [""]


def _pill_metrics(d, text, font, pad_x=8, pad_y=3):
    fpx = getattr(font, "_size", 12)
    h = max(18, fpx + 2 * pad_y + 2)
    w = d.textlength(text, font=font) + 2 * pad_x
    return w, h


def _pill(d, x, y, text, font, fg, bg, bd=None, pad_x=8, pad_y=3, r=6, do=True):
    txt = str(text or "")
    if not txt:
        return 0, 0
    w, h = _pill_metrics(d, txt, font, pad_x, pad_y)
    if do:
        d.rounded_rectangle([x, y, x + w, y + h], radius=r, fill=bg, outline=bd or bg, width=1)
        d.text((x + pad_x, y + h / 2.0), txt, fill=fg, font=font, anchor="lm")
    return w, h


def _box(d, x, y, w, h, fill=SURFACE, outline=BORDER, r=R, do=True):
    if do:
        d.rounded_rectangle([x, y, x + w, y + h], radius=r, fill=fill, outline=outline, width=1)


def _warn_icon(d, x, cy, sz=13, color=WARN_ACCENT, do=True):
    """矢量警告三角（不依赖 emoji 字体，全平台零豆腐块）。"""
    if not do:
        return sz
    half = sz / 2.0
    top = cy - half + 0.5
    bot = cy + half - 0.5
    d.polygon([(x + half, top), (x + sz, bot), (x, bot)], fill=color)
    d.line([(x + half, top + 4), (x + half, bot - 4)], fill="#ffffff", width=1.6)
    d.ellipse([x + half - 0.9, bot - 2.9, x + half + 0.9, bot - 1.1], fill="#ffffff")
    return sz


def _sec_head(d, x, y, w, title, hint="", do=True, title_size=15):
    h = max(22, title_size + 7)
    if do:
        d.text((x, y + h / 2.0), title, fill=INK, font=_font(title_size, bold=True), anchor="lm")
        if hint:
            fh = _font(11)
            hw = d.textlength(hint, font=fh)
            d.text((x + w - hw, y + h / 2.0), hint, fill=MUTED, font=fh, anchor="lm")
    return h


# ---------------------------------------------------------------------------
# 输入规范化（防止 AI 微调 JSON 键名导致脚本崩盘）
# ---------------------------------------------------------------------------
def _fmt_price(v):
    if v is None or v == "":
        return "—"
    if isinstance(v, (int, float)):
        return "%.2f" % float(v)
    return str(v)


def _norm_date(raw):
    digits = "".join(ch for ch in str(raw or "") if ch.isdecimal())
    return digits[:8] if len(digits) >= 8 else str(raw or "")


def _fmt_date(raw):
    d = _norm_date(raw)
    return "%s-%s-%s" % (d[:4], d[4:6], d[6:8]) if len(d) == 8 else str(raw or "")


def _fmt_clock(bar):
    tk = bar.get("time_key")
    if not tk:
        return ""
    sec = float(tk) / 1000.0 if float(tk) > 1e12 else float(tk)
    tz = datetime.timezone(datetime.timedelta(hours=bar.get("time_zone", -5)))
    return datetime.datetime.fromtimestamp(sec, tz).strftime("%H:%M")


def _extract_chart_levels(pb):
    """严格区分表格行 levels 与画线锚点 chart_levels；缺失时优雅回退。"""
    src = pb.get("chart_levels")
    if isinstance(src, list) and src:
        out = []
        for it in src:
            if isinstance(it, dict) and "price" in it:
                try:
                    cp = dict(it)
                    cp["price"] = float(cp["price"])
                    out.append(cp)
                except (TypeError, ValueError):
                    continue
        if out:
            return out

    # 回退 1：旧格式把 price 放进 levels
    tbl = pb.get("levels") or []
    legacy = []
    for it in tbl:
        if isinstance(it, dict) and "price" in it:
            try:
                cp = dict(it)
                cp["price"] = float(cp["price"])
                legacy.append(cp)
            except (TypeError, ValueError):
                continue
    if legacy:
        return legacy

    # 回退 2：从表格 box 字符串 "[11.11, 12.35]" 自动抽主周期边界
    inferred = []
    for it in tbl:
        if not isinstance(it, dict):
            continue
        tf = str(it.get("tf", ""))
        if tf not in ("daily", "4h", "60m"):
            continue
        m = _numbers(str(it.get("box", "")))
        if len(m) >= 2:
            lo, hi = m[0], m[1]
            pos = it.get("pos", "in")
            inferred.append({"price": hi, "side": "up", "group": tf + "_hi", "tag": tf + " ZG"})
            inferred.append({"price": lo, "side": "down" if pos != "below" else "mid",
                             "group": tf + "_lo", "tag": tf + " ZD", "faint": True})
    return inferred


def _normalize(pb):
    out = dict(pb)
    meta = dict(out.get("meta") or {})
    symbol = out.get("symbol") or meta.get("ticker") or "UNKNOWN"
    meta["ticker"] = meta.get("ticker") or symbol
    as_of = meta.get("asOf") or out.get("asOf") or "—"
    meta["asOf"] = as_of
    if "close" not in meta or meta["close"] in (None, ""):
        meta["close"] = _fmt_price(out.get("current"))
    else:
        meta["close"] = _fmt_price(meta["close"])
    meta["headline"] = str(meta.get("headline") or "%s 静态边界与剧本卡" % symbol)
    meta["kpis"] = list(meta.get("kpis") or [])

    out["symbol"] = symbol
    out["asOf"] = as_of
    out["meta"] = meta
    out["scenes"] = list(out.get("scenes") or [])[:4]
    out["levels"] = [r for r in (out.get("levels") or []) if isinstance(r, dict) and "tf" in r]
    out["chart_levels"] = _extract_chart_levels(out)
    out["groups"] = dict(out.get("groups") or {})
    out["friction"] = [str(x) for x in (out.get("friction") or []) if x]
    out["pa"] = [str(x) for x in (out.get("pa") or []) if x]
    dedup = out.get("dedup")
    out["dedup"] = ([str(x) for x in dedup if x] if isinstance(dedup, list)
                    else ([str(dedup)] if dedup else []))
    out["levels_to_show"] = list(out.get("levels_to_show") or ["daily", "60m"])
    out["bars"] = int(out.get("bars") or 60)
    out.setdefault("footerLeft", "风控铁律：逻辑级别 close[1] 离场 + 1.5–2×ATR14 远端 OCO 硬 Stop；亏损严禁往大级别挪。")
    out.setdefault("footerRight", "盈亏比均为含滑点估算 · 快照来自静态 facts · 常规放量时段确认")
    return out


# ---------------------------------------------------------------------------
# 仪表盘组件（全部严格遵循：先量高，再画框，再绘内容；do=False 零绘制）
# ---------------------------------------------------------------------------
def _header(d, x, y, w, m, do=True):
    pw = w - 2 * INNER_PAD
    tx, ty = x + INNER_PAD, y + INNER_PAD
    right_w = 180
    left_w = pw - right_w - CARD_GAP

    f_tick = _font(16, bold=True)
    f_sess = _font(11, bold=True)
    f_head = _font(19, bold=True)
    f_asof = _font(11)
    f_bias = _font(12, bold=True)
    f_price = _font(34, bold=True)
    f_sub = _font(11)

    # 左侧第 1 行：ticker + session 胶囊
    tw, th = _pill(d, tx, ty, m["ticker"], f_tick, "#ffffff", INK, INK, 11, 3, r=7, do=do)
    sess = m.get("session", "")
    if sess:
        smax = max(60, left_w - tw - CARD_GAP)
        stxt = _fit(d, sess, f_sess, smax - 16)
        _, sh = _pill_metrics(d, stxt, f_sess, 8, 2)
        _pill(d, tx + tw + CARD_GAP, ty + (th - sh) / 2.0, stxt, f_sess,
              WARN, WARN_BG, WARN_BD, 8, 2, r=999, do=do)

    # 左侧第 2 行：主标题
    hy = ty + th + 10
    h_lines = _wrap(d, m["headline"], f_head, left_w)
    h_lh = 26
    if do:
        for i, ln in enumerate(h_lines):
            d.text((tx, hy + i * h_lh), ln, fill=INK, font=f_head)

    # 左侧第 3 行：bias 定性（左栏够宽，完整显示不截断）
    by = hy + len(h_lines) * h_lh + 6
    bias = m.get("bias", "")
    bias_h = 0
    if bias:
        b_lines = _wrap(d, bias, f_bias, left_w)
        bias_lh = 18
        bias_h = len(b_lines) * bias_lh
        if do:
            for i, ln in enumerate(b_lines):
                d.text((tx, by + i * bias_lh), ln, fill=INK2, font=f_bias)

    # 左侧第 4 行：asOf
    ay = by + bias_h + 6
    asof_txt = "asOf %s · 缠论 × 价格行为静态边界卡" % m.get("asOf", "—")
    if do:
        d.text((tx, ay), _fit(d, asof_txt, f_asof, left_w), fill=MUTED, font=f_asof)
    left_h = (ay + 15) - ty

    # 右侧：收盘大字 + 标签（bias 已移至左栏，避免窄栏截断）
    rx = x + w - INNER_PAD
    p_txt = str(m.get("close", "—"))
    if do:
        d.text((rx - d.textlength(p_txt, font=f_price), ty), p_txt, fill=INK, font=f_price)
        lab = "参考收盘"
        d.text((rx - d.textlength(lab, font=f_sub), ty + 42), lab, fill=MUTED, font=f_sub)
    right_h = 56

    return max(left_h, right_h) + 2 * INNER_PAD


def _kpi(d, x, y, w, kpis, do=True):
    if not kpis:
        return 0
    pw = w - 2 * INNER_PAD
    n = len(kpis)
    cw = (pw - CARD_GAP * (n - 1)) / n
    kp = 12  # 小卡片内部独立内边距
    f_lab = _font(11)
    f_val = _font(18, bold=True)
    f_sub = _font(10)
    tone_map = {"up": LONG, "dn": SHORT, "warn": WARN}

    sub_lh = 14
    max_sub = max(1, max(len(_wrap(d, k.get("sub", ""), f_sub, cw - 2 * kp)) for k in kpis))
    # 严格垂直预算：kp + label(16) + val(24) + gap(4) + sub + kp
    ch = kp + 16 + 24 + 4 + max_sub * sub_lh + kp

    for i, k in enumerate(kpis):
        cx = x + INNER_PAD + i * (cw + CARD_GAP)
        _box(d, cx, y, cw, ch, SUBTLE, BORDER, R_SM, do)
        if do:
            d.text((cx + kp, y + kp), _fit(d, k.get("label", ""), f_lab, cw - 2 * kp),
                   fill=MUTED, font=f_lab)
            val_txt = _fit(d, k.get("value", "—"), f_val, cw - 2 * kp)
            d.text((cx + kp, y + kp + 16), val_txt,
                   fill=tone_map.get(k.get("tone", ""), INK), font=f_val)
            sub_lines = _wrap(d, k.get("sub", ""), f_sub, cw - 2 * kp)
            for j, ln in enumerate(sub_lines):
                d.text((cx + kp, y + kp + 44 + j * sub_lh), ln, fill=MUTED, font=f_sub)
    return ch


def _verdict(d, x, y, w, verdict, skip, do=True):
    """核心结论与放弃/预案各自独占全宽一行，名实相符、不互相挤压。"""
    if not verdict and not skip:
        return 0
    pw = w - 2 * INNER_PAD
    f_t = _font(11, bold=True)
    f_v = _font(13, bold=True)
    f_s = _font(12)
    lh_v, lh_s = 21, 18
    cy = y

    if verdict:
        l_lines = _wrap(d, verdict, f_v, pw - 2 * INNER_PAD - 6)
        h = INNER_PAD + 18 + len(l_lines) * lh_v + INNER_PAD
        lx = x + INNER_PAD
        _box(d, x, cy, w, h, TINT, BORDER, R_SM, do)
        if do:
            d.left_band(x, cy, w, h, 4, R_SM, INK)
            d.text((lx, cy + INNER_PAD - 2), "核心结论", fill=MUTED, font=f_t)
            for i, ln in enumerate(l_lines):
                d.text((lx, cy + INNER_PAD + 18 + i * lh_v), ln, fill=INK, font=f_v)
        cy += h + (GAP if skip else 0)

    if skip:
        r_lines = _wrap(d, skip, f_s, pw - 2 * INNER_PAD)
        h = INNER_PAD + 18 + len(r_lines) * lh_s + INNER_PAD
        rx = x + INNER_PAD
        _box(d, x, cy, w, h, SUBTLE, "#94a3b8", R_SM, do)
        if do:
            d.text((rx, cy + INNER_PAD - 2), "放弃现价 · 破位预案与最简盯盘", fill=MUTED, font=f_t)
            for i, ln in enumerate(r_lines):
                d.text((rx, cy + INNER_PAD + 18 + i * lh_s), ln, fill=INK2, font=f_s)
        cy += h

    return cy - y


def _scene_levels(p, *roles):
    return [lv for lv in (p.get("price_levels") or [])
            if isinstance(lv, dict) and any(r in (lv.get("roles") or []) for r in roles)]


def _scene_stop_text(p):
    for lv in _scene_levels(p, "stop"):
        return lv.get("note") or str(lv.get("price", ""))
    return ""


def _target_pills(d, x, y, w, targets, do=True):
    f = _font(11, bold=True)
    if not targets:
        return 0
    row_gap = 5
    cx, cy = x, y
    row_h = 20
    for t in targets:
        if isinstance(t, str):
            txt, good = t, False
        else:
            price = ("~" if t.get("approximate") else "") + str(t.get("price", ""))
            if t.get("high") is not None:
                price += "–" + str(t["high"])
            txt = ("%s %s %s" % (t.get("label", ""), price, t.get("proof", ""))).strip()
            good = bool(t.get("good", False))
        pw, ph = _pill_metrics(d, txt, f, 7, 2)
        row_h = max(row_h, ph)
        if cx + pw > x + w and cx > x:
            cx, cy = x, cy + row_h + row_gap
        _pill(d, cx, cy, txt, f,
              GOOD_FG if good else INK,
              GOOD_BG if good else TINT,
              GOOD_BD if good else BORDER,
              7, 2, r=5, do=do)
        cx += pw + 6
    return (cy - y) + row_h


_DIR_STYLE = {
    "short": (SHORT, SHORT_BG, SHORT_BD),
    "long":  (LONG,  LONG_BG,  LONG_BD),
    "watch": (WATCH, WATCH_BG, WATCH_BD),
}


def _plan_card(d, x, y, w, h, p, do=True):
    cls = str(p.get("dir", "watch")).lower()
    accent, bg, bd = _DIR_STYLE.get(cls, _DIR_STYLE["watch"])
    label_w = 68
    vw = w - 2 * INNER_PAD - label_w
    f_kv_k = _font(12)
    f_kv_v = _font(12)
    f_kv_b = _font(12, bold=True)
    kv_lh = 18

    # 统一行序列：触发 → 目标赔率 → 主防守 → 远端 OCO（先对去哪/赔率，再看错了怎么防守）
    targets = _scene_levels(p, "target")
    tgt_h = _target_pills(d, 0, 0, vw, targets, False) if targets else 0
    rows = [("触发条件", "text",  p.get("trigger", ""), False)]
    if tgt_h:
        rows.append(("目标赔率", "pills", None, False))
    rows += [("主防守",   "text", _scene_stop_text(p), True),
             ("远端 OCO", "text", p.get("oco", ""),  False)]

    # 若仅测高（h is None），返回精确所需高度
    top_row_h = 24
    ky_rel = INNER_PAD + top_row_h + 10
    wrapped_rows = []
    for lab, kind, val, is_bold in rows:
        if kind == "pills":
            wrapped_rows.append((lab, kind, tgt_h, is_bold))
            ky_rel += tgt_h + 10
        else:
            lines = _wrap(d, val, f_kv_b if is_bold else f_kv_v, vw)
            wrapped_rows.append((lab, kind, lines, is_bold))
            ky_rel += len(lines) * kv_lh + 5

    note = str(p.get("note", "") or "")
    prob = str(p.get("probTag", "") or "")
    f_note = _font(11)
    f_prob = _font(11, bold=True)
    prob_w = (_pill_metrics(d, prob, f_prob, 8, 2)[0] + 10) if prob else 0
    note_lines = _wrap(d, note, f_note, max(60, w - 2 * INNER_PAD - prob_w))[:2] if note else []
    foot_content_h = max(len(note_lines) * 15, 20 if prob else 0)
    need_h = ky_rel + (8 + foot_content_h if foot_content_h else 0) + INNER_PAD
    if not do:
        return need_h

    # 绘制：先铺白底 → 顶部淡底渐层 → 顶部 4px 圆角裁切色条 → 外框描边（确保边角无穿模）
    _box(d, x, y, w, h, SURFACE, BORDER, R, True)
    d.top_band(x, y, w, 44, R, _blend(bg, SURFACE, 0.72))
    d.top_band(x, y, w, 4, R, accent)
    d.rounded_rectangle([x, y, x + w, y + h], radius=R, fill=None, outline=BORDER, width=1)

    cx = x + INNER_PAD
    cy = y + INNER_PAD
    # 头部行：rank + dirLabel + title + logicLevel 胶囊
    rw, rh = _pill(d, cx, cy, str(p.get("rank", "")), _font(12, bold=True), "#ffffff", INK, INK, 7, 2, r=6)
    dtag = str(p.get("dirLabel", "") or "")
    dw = 0
    if dtag:
        dw, dh = _pill(d, cx + rw + 6, cy + (rh - 20) / 2.0, dtag, _font(11, bold=True),
                       accent, bg, bd, 7, 2, r=5)
        dw += 6
    lv = str(p.get("logicLevel", "") or "")
    lvw = 0
    if lv:
        f_lv = _font(11, bold=True)
        lw_p, lh_p = _pill_metrics(d, lv, f_lv, 7, 2)
        _pill(d, x + w - INNER_PAD - lw_p, cy + (rh - lh_p) / 2.0, lv, f_lv,
              INK2, TINT, BORDER, 7, 2, r=5)
        lvw = lw_p + 8
    title_x = cx + rw + 6 + dw
    title_max = (x + w - INNER_PAD - lvw) - title_x
    if title_max > 10:
        d.text((title_x, cy + rh / 2.0), _fit(d, p.get("title", ""), _font(15, bold=True), title_max),
               fill=INK, font=_font(15, bold=True), anchor="lm")

    # KV 内容（顺序与测量同源）
    ky = y + INNER_PAD + top_row_h + 10
    for lab, kind, payload, is_bold in wrapped_rows:
        if kind == "pills":
            d.text((cx, ky + 2), lab, fill=MUTED, font=f_kv_k)
            _target_pills(d, cx + label_w, ky, vw, targets, True)
            ky += payload + 10
        else:
            d.text((cx, ky + 1), lab, fill=MUTED, font=f_kv_k)
            vf = f_kv_b if is_bold else f_kv_v
            vc = INK if is_bold else INK2
            for j, ln in enumerate(payload):
                d.text((cx + label_w, ky + j * kv_lh), ln, fill=vc, font=vf)
            ky += len(payload) * kv_lh + 5

    # 底部 footer（底对齐，使 2x2 同行卡片整齐）
    if foot_content_h:
        fy = y + h - INNER_PAD - foot_content_h
        d.line([(cx, fy - 7), (x + w - INNER_PAD, fy - 7)], fill=GRID, width=1)
        if prob:
            pw_p, ph_p = _pill_metrics(d, prob, f_prob, 8, 2)
            _pill(d, x + w - INNER_PAD - pw_p, fy + (foot_content_h - ph_p) / 2.0,
                  prob, f_prob, INK2, SUBTLE, BORDER, 8, 2, r=999)
        for j, ln in enumerate(note_lines):
            d.text((cx, fy + j * 15), ln, fill=MUTED, font=f_note)
    return need_h


def _level_row_cells(row):
    """单源：测量与绘制共用同一套单元格文本。"""
    lock_txt = str(row.get("lock", "双锁") or "双锁")
    return [
        str(row.get("tf", "")),
        str(row.get("box", "")),
        lock_txt,
        str(row.get("posLabel", "")),
        str(row.get("note", "")),
    ]


def _levels_panel(d, x, y, w, levels, min_h=0, do=True):
    """多级别活跃中枢速览面板（圆角白框 + 标题 + 无竖线清爽表格 + 彩色胶囊）。"""
    iw = w - 2 * INNER_PAD
    f_cell = _font(12)
    f_bold = _font(12, bold=True)
    f_head = _font(11, bold=True)
    f_pill = _font(11, bold=True)
    cols = [0.09, 0.20, 0.10, 0.25, 0.36]
    widths = [round(iw * c) for c in cols]
    widths[-1] += iw - sum(widths)
    heads = ["级别", "活跃区间", "锁死", "当前位置", "关键备注（去重后）"]
    pad_x, pad_y, lh = 9, 8, 17
    head_h = 28

    pos_styles = {
        "below": (SHORT, SHORT_BG, SHORT_BD),
        "above": (LONG,  LONG_BG,  LONG_BD),
        "in":    (INK2,  TINT,     BORDER),
    }

    rows_data = []
    tbl_h = head_h
    for row in levels:
        cells = _level_row_cells(row)
        w0 = _wrap(d, cells[0], f_bold, widths[0] - 2 * pad_x)
        w1 = _wrap(d, cells[1], f_cell, widths[1] - 2 * pad_x)
        w2 = _wrap(d, cells[2], f_cell, widths[2] - 2 * pad_x - 10)  # 预留圆点
        pos_txt = _fit(d, cells[3], f_pill, widths[3] - 2 * pad_x - 10) if cells[3] else ""
        w4 = _wrap(d, cells[4], f_cell, widths[4] - 2 * pad_x)
        max_lines = max(len(w0), len(w1), len(w2), 1, len(w4))
        rh = max(30, max_lines * lh + 2 * pad_y)
        rows_data.append((row, w0, w1, w2, pos_txt, w4, rh))
        tbl_h += rh

    sec_h = 22
    content_h = INNER_PAD + sec_h + 8 + tbl_h + INNER_PAD
    h = max(content_h, min_h)
    if not do:
        return h

    _box(d, x, y, w, h, SURFACE, BORDER, R, True)
    tx, ty = x + INNER_PAD, y + INNER_PAD
    _sec_head(d, tx, ty, iw, "多级别活跃中枢速览", "● 双锁 = ZG / ZD 均已锁死", True)
    ty += sec_h + 8

    # 表格外框 + 表头底色
    d.top_band(tx, ty, iw, head_h, R_SM, SUBTLE)
    cx = [tx]
    for cw in widths[:-1]:
        cx.append(cx[-1] + cw)
    for i, hd in enumerate(heads):
        d.text((cx[i] + pad_x, ty + head_h / 2.0), hd, fill=MUTED, font=f_head, anchor="lm")
    d.line([(tx, ty + head_h), (tx + iw, ty + head_h)], fill=BORDER, width=1)

    cy = ty + head_h
    for r_idx, (row, w0, w1, w2, pos_txt, w4, rh) in enumerate(rows_data):
        if r_idx > 0:
            d.line([(tx, cy), (tx + iw, cy)], fill=GRID, width=1)
        # 列 0: tf
        for j, ln in enumerate(w0):
            d.text((cx[0] + pad_x, cy + pad_y + j * lh), ln, fill=INK, font=f_bold)
        # 列 1: box
        for j, ln in enumerate(w1):
            d.text((cx[1] + pad_x, cy + pad_y + j * lh), ln, fill=INK2, font=f_cell)
        # 全表统一按「第一行中线」对齐：备注折行导致行高参差时，各列仍齐平不漂移
        first_mid = cy + pad_y + lh / 2.0
        # 列 2: lock 圆点 + 文字
        lock_ok = "双锁" in (row.get("lock", "双锁") or "")
        dot_col = LONG if lock_ok else WARN_ACCENT
        d.ellipse([cx[2] + pad_x, first_mid - 3.5, cx[2] + pad_x + 7, first_mid + 3.5], fill=dot_col)
        for j, ln in enumerate(w2):
            d.text((cx[2] + pad_x + 11, cy + pad_y + j * lh), ln, fill=INK2, font=f_cell)
        # 列 3: posLabel 胶囊（与圆点、各列第一行齐平）
        if pos_txt:
            fg, bg, bd = pos_styles.get(row.get("pos", "in"), pos_styles["in"])
            _, ph = _pill_metrics(d, pos_txt, f_pill, 6, 2)
            _pill(d, cx[3] + pad_x, first_mid - ph / 2.0, pos_txt, f_pill, fg, bg, bd, 6, 2, r=5)
        # 列 4: 备注
        for j, ln in enumerate(w4):
            d.text((cx[4] + pad_x, cy + pad_y + j * lh), ln, fill=INK2, font=f_cell)
        cy += rh

    d.rounded_rectangle([tx, ty, tx + iw, ty + tbl_h], radius=R_SM, fill=None, outline=BORDER, width=1)
    return h


def _bullets(d, x, y, w, items, title, warn=False, min_h=0, do=True):
    if not items:
        return 0
    iw = w - 2 * INNER_PAD - (6 if warn else 0)
    f = _font(12)
    f_t = _font(13, bold=True)
    lh = 18
    head_h = 22
    wrapped = [_wrap(d, str(it), f, iw - 12) for it in items]
    content_h = INNER_PAD + head_h + sum(len(ws) * lh + 4 for ws in wrapped) - 4 + INNER_PAD
    h = max(content_h, min_h)
    if not do:
        return h

    _box(d, x, y, w, h, WARN_BG if warn else SURFACE, WARN_BD if warn else BORDER, R, True)
    tx = x + INNER_PAD
    if warn:
        d.left_accent(x, y + 6, 4, h - 12, WARN_ACCENT, radius=2)
        tx += 4
        iw_icon = _warn_icon(d, tx, y + INNER_PAD + 9, sz=13, color=WARN_ACCENT, do=True)
        d.text((tx + iw_icon + 6, y + INNER_PAD + 9), title, fill=WARN, font=f_t, anchor="lm")
    else:
        d.text((tx, y + INNER_PAD + 9), title, fill=INK, font=f_t, anchor="lm")

    cy = y + INNER_PAD + head_h + 2
    dot_col = WARN_ACCENT if warn else MUTED
    for lines in wrapped:
        d.ellipse([tx + 1, cy + 5.5, tx + 5.5, cy + 10], fill=dot_col)
        for ln in lines:
            d.text((tx + 12, cy), ln, fill=INK2, font=f)
            cy += lh
        cy += 4
    return h


def _footer(d, x, y, w, pb, do=True):
    fl = str(pb.get("footerLeft", "") or "")
    fr = str(pb.get("footerRight", "") or "")
    if not fl and not fr:
        return 0
    h = 28
    if do:
        f = _font(11)
        d.line([(x, y), (x + w, y)], fill=BORDER, width=1)
        if fl:
            d.text((x, y + h / 2.0 + 2), _fit(d, fl, f, w * 0.58), fill=MUTED, font=f, anchor="lm")
        if fr:
            ftxt = _fit(d, fr, f, w * 0.40)
            d.text((x + w - d.textlength(ftxt, font=f), y + h / 2.0 + 2),
                   ftxt, fill=MUTED, font=f, anchor="lm")
    return h


# ---------------------------------------------------------------------------
# 移动端布局函数（750 逻辑宽，单列卡片流；--mobile 时由 _dash 分派）
# ---------------------------------------------------------------------------
def _header_mobile(d, x, y, w, m, do=True):
    """移动端 Header：顶行 ticker + session + 收盘价，下方全宽标题与定性。"""
    pw = w - 2 * INNER_PAD
    tx, ty = x + INNER_PAD, y + INNER_PAD

    f_tick = _font(15, bold=True)
    f_sess = _font(11, bold=True)
    f_head = _font(18, bold=True)
    f_asof = _font(11)
    f_bias = _font(12, bold=True)
    f_price = _font(28, bold=True)
    f_sub = _font(10)

    p_txt = str(m.get("close", "—"))
    pw_price = d.textlength(p_txt, font=f_price) if do else 0

    tw, th = _pill(d, tx, ty, m["ticker"], f_tick, "#ffffff", INK, INK, 10, 3, r=7, do=do)
    sess = m.get("session", "")
    if sess:
        smax = max(40, pw - tw - pw_price - 24)
        stxt = _fit(d, sess, f_sess, smax - 14)
        _, sh = _pill_metrics(d, stxt, f_sess, 7, 2)
        _pill(d, tx + tw + 8, ty + (th - sh) / 2.0, stxt, f_sess,
              WARN, WARN_BG, WARN_BD, 7, 2, r=999, do=do)

    if do:
        rx = x + w - INNER_PAD
        d.text((rx - pw_price, ty - 2), p_txt, fill=INK, font=f_price)
        lab = "参考收盘"
        d.text((rx - d.textlength(lab, font=f_sub), ty + 32), lab, fill=MUTED, font=f_sub)

    hy = ty + max(th, 42) + 8
    h_lines = _wrap(d, m["headline"], f_head, pw)
    h_lh = 24
    if do:
        for i, ln in enumerate(h_lines):
            d.text((tx, hy + i * h_lh), ln, fill=INK, font=f_head)

    by = hy + len(h_lines) * h_lh + 6
    bias = m.get("bias", "")
    bias_h = 0
    if bias:
        b_lines = _wrap(d, bias, f_bias, pw)
        bias_lh = 17
        bias_h = len(b_lines) * bias_lh
        if do:
            for i, ln in enumerate(b_lines):
                d.text((tx, by + i * bias_lh), ln, fill=INK2, font=f_bias)

    ay = by + bias_h + 6
    asof_txt = "asOf %s · 缠论 × PA 移动端边界卡" % m.get("asOf", "—")
    if do:
        d.text((tx, ay), _fit(d, asof_txt, f_asof, pw), fill=MUTED, font=f_asof)
    return (ay + 16) - y + INNER_PAD


def _kpi_mobile(d, x, y, w, kpis, do=True):
    """移动端 KPI：固定 2 列网格，避免多指标挤成窄条。"""
    if not kpis:
        return 0
    pw = w - 2 * INNER_PAD
    cols = 2
    cw = (pw - CARD_GAP) / cols
    kp = 10
    f_lab = _font(11)
    f_val = _font(17, bold=True)
    f_sub = _font(10)
    tone_map = {"up": LONG, "dn": SHORT, "warn": WARN}

    rows = [kpis[i:i + cols] for i in range(0, len(kpis), cols)]
    cy = y
    for r_items in rows:
        sub_lh = 14
        max_sub = max(1, max(len(_wrap(d, k.get("sub", ""), f_sub, cw - 2 * kp)) for k in r_items))
        ch = kp + 15 + 22 + 4 + max_sub * sub_lh + kp
        for i, k in enumerate(r_items):
            cx = x + INNER_PAD + i * (cw + CARD_GAP)
            _box(d, cx, cy, cw, ch, SUBTLE, BORDER, R_SM, do)
            if do:
                d.text((cx + kp, cy + kp), _fit(d, k.get("label", ""), f_lab, cw - 2 * kp),
                       fill=MUTED, font=f_lab)
                val_txt = _fit(d, k.get("value", "—"), f_val, cw - 2 * kp)
                d.text((cx + kp, cy + kp + 15), val_txt,
                       fill=tone_map.get(k.get("tone", ""), INK), font=f_val)
                sub_lines = _wrap(d, k.get("sub", ""), f_sub, cw - 2 * kp)
                for j, ln in enumerate(sub_lines):
                    d.text((cx + kp, cy + kp + 41 + j * sub_lh), ln, fill=MUTED, font=f_sub)
        cy += ch + CARD_GAP
    return (cy - CARD_GAP) - y


def _levels_panel_mobile(d, x, y, w, levels, min_h=0, do=True):
    """移动端中枢速览：每级别一行卡片，杜绝 5 列宽表折行错位。"""
    iw = w - 2 * INNER_PAD
    f_tf = _font(12, bold=True)
    f_box = _font(12, bold=True)
    f_pill = _font(10, bold=True)
    f_note = _font(11)
    pos_styles = {
        "below": (SHORT, SHORT_BG, SHORT_BD),
        "above": (LONG,  LONG_BG,  LONG_BD),
        "in":    (INK2,  TINT,     BORDER),
    }

    cards = []
    total_h = 0
    for row in levels:
        tf = str(row.get("tf", ""))
        box_txt = str(row.get("box", ""))
        lock_txt = str(row.get("lock", "双锁") or "双锁")
        pos = str(row.get("pos", "in"))
        pos_label = str(row.get("posLabel", ""))
        note_lines = _wrap(d, str(row.get("note", "")), f_note, iw - 20)
        ch = 10 + 22 + 6 + len(note_lines) * 16 + 10
        cards.append((tf, box_txt, lock_txt, pos, pos_label, note_lines, ch))
        total_h += ch + 8

    sec_h = 22
    h = max(INNER_PAD + sec_h + 8 + max(0, total_h - 8) + INNER_PAD, min_h)
    if not do:
        return h

    _box(d, x, y, w, h, SURFACE, BORDER, R, True)
    tx, ty = x + INNER_PAD, y + INNER_PAD
    _sec_head(d, tx, ty, iw, "多级别活跃中枢速览", "● 双锁已确认", True, title_size=14)
    cy = ty + sec_h + 8

    for tf, box_txt, lock_txt, pos, pos_label, note_lines, ch in cards:
        _box(d, tx, cy, iw, ch, SUBTLE, GRID, R_SM, True)
        fg, bg, bd = pos_styles.get(pos, pos_styles["in"])
        d.text((tx + 10, cy + 10), tf, fill=INK, font=f_tf)
        bx = tx + 64
        d.text((bx, cy + 10), _fit(d, box_txt, f_box, 170), fill=INK2, font=f_box)
        pill_x = None
        if pos_label:
            pw_p, ph_p = _pill_metrics(d, pos_label, f_pill, 6, 2)
            pill_x = tx + iw - 10 - pw_p
            _pill(d, pill_x, cy + 9, pos_label, f_pill, fg, bg, bd, 6, 2, r=5)
        dot_col = LONG if "双锁" in lock_txt else WARN_ACCENT
        lock_right = (pill_x - 8) if pill_x is not None else (tx + iw - 10)
        lock_w = d.textlength(lock_txt, font=f_note)
        lock_x = lock_right - lock_w
        d.ellipse([lock_x - 12, cy + 16, lock_x - 6, cy + 22], fill=dot_col)
        d.text((lock_x, cy + 11), lock_txt, fill=MUTED, font=f_note)
        ny = cy + 34
        for ln in note_lines:
            d.text((tx + 10, ny), ln, fill=INK2, font=f_note)
            ny += 16
        cy += ch + 8
    return h


def _dash(d, x, y, pw, pb, do=True, charts_cb=None):
    """仪表盘主体，左缘 x = PAD，宽 pw = W - 2 * PAD，返回占用总高度。

    charts_cb(d, cy) 若给出，在「剧本卡」之后紧邻插入 K 线图并返回其占用高度，
    让用户图文对照（剧本触发位与图上关键价位线相邻），其余结构说明排在图之后。
    """
    m = pb["meta"]
    cy = y

    # 1 Header
    _header_fn = _header_mobile if MOBILE else _header
    hh = _header_fn(d, x, cy, pw, m, False)
    _box(d, x, cy, pw, hh, SURFACE, BORDER, R, do)
    _header_fn(d, x, cy, pw, m, do)
    cy += hh + GAP

    # 2 核心结论 + 放弃/预案（各自独占全宽，_verdict 自绘框）
    verdict, skip = pb.get("verdict", ""), pb.get("skipZone", "")
    if verdict or skip:
        vh = _verdict(d, x, cy, pw, verdict, skip, False)
        _verdict(d, x, cy, pw, verdict, skip, do)
        cy += vh + GAP

    # 4 剧本 2x2 网格
    plans = pb.get("scenes", [])
    if plans:
        sh = _sec_head(d, x, cy, pw, "可等待剧本（赔率优先 · 最多 4 档）",
                       "赔率 名义 / 含滑点（以含滑点为准）；紫框 ≥ 2:1", do)
        cy += sh + 8
        if MOBILE or len(plans) == 1:
            for p in plans:
                ph = _plan_card(d, x, cy, pw, 0, p, False)
                _plan_card(d, x, cy, pw, ph, p, do)
                cy += ph + CARD_GAP
            cy += GAP - CARD_GAP
        else:
            cw = (pw - CARD_GAP) / 2.0
            ph = max(_plan_card(d, 0, 0, cw, 0, p, False) for p in plans)
            rows = (len(plans) + 1) // 2
            for i, p in enumerate(plans):
                px = x + (i % 2) * (cw + CARD_GAP)
                py = cy + (i // 2) * (ph + CARD_GAP)
                _plan_card(d, px, py, cw, ph, p, do)
            cy += rows * ph + (rows - 1) * CARD_GAP + GAP

    # 4.5 紧邻剧本插入 K 线图，图文对照（图表只在此处绘制一次）
    if charts_cb:
        ch = charts_cb(d, cy)
        if ch:
            cy += ch + GAP

    # 5 多级别同源去重（可选）
    dedup = pb.get("dedup", [])
    if dedup:
        dh = _bullets(d, x, cy, pw, dedup,
                      "前提 · 多级别同源去重（避免同一笔波动重复计数）", False, 0, do)
        cy += dh + GAP

    # 6 下半：桌面双栏（左中枢表 + 右摩擦/PA），移动端单列堆叠
    levels = pb.get("levels", [])
    friction, pa = pb.get("friction", []), pb.get("pa", [])
    has_tbl = bool(levels)
    has_side = bool(friction or pa)
    if MOBILE:
        _levels_fn = _levels_panel_mobile
        if has_tbl:
            cy += _levels_fn(d, x, cy, pw, levels, 0, do) + GAP
        if friction:
            cy += _bullets(d, x, cy, pw, friction, "交易摩擦 · 反拥挤警示", True, 0, do) + GAP
        if pa:
            cy += _bullets(d, x, cy, pw, pa, "价格行为（PA）补充", False, 0, do) + GAP
    elif has_tbl and has_side:
        left_w = round(pw * 0.61)
        right_w = pw - left_w - GAP
        lh = _levels_panel(d, x, cy, left_w, levels, 0, False)
        fh = _bullets(d, 0, 0, right_w, friction, "交易摩擦 · 反拥挤警示", True, 0, False) if friction else 0
        pah = _bullets(d, 0, 0, right_w, pa, "价格行为（PA）补充", False, 0, False) if pa else 0
        side_gap = GAP if (fh and pah) else 0
        row_h = max(lh, fh + side_gap + pah)
        _levels_panel(d, x, cy, left_w, levels, row_h, do)
        rx = x + left_w + GAP
        if fh and pah:
            _bullets(d, rx, cy, right_w, friction, "交易摩擦 · 反拥挤警示", True, fh, do)
            _bullets(d, rx, cy + fh + GAP, right_w, pa, "价格行为（PA）补充", False, row_h - fh - GAP, do)
        elif fh:
            _bullets(d, rx, cy, right_w, friction, "交易摩擦 · 反拥挤警示", True, row_h, do)
        else:
            _bullets(d, rx, cy, right_w, pa, "价格行为（PA）补充", False, row_h, do)
        cy += row_h + GAP
    elif has_tbl:
        cy += _levels_panel(d, x, cy, pw, levels, 0, do) + GAP
    elif has_side:
        fh = _bullets(d, x, cy, pw, friction, "交易摩擦 · 反拥挤警示", True, 0, do) if friction else 0
        if fh:
            cy += fh + GAP
        pah = _bullets(d, x, cy, pw, pa, "价格行为（PA）补充", False, 0, do) if pa else 0
        if pah:
            cy += pah + GAP

    # 7 背景指标 KPI（桌面横条 / 移动端 2 列网格，后置作决策背景，不占首屏）
    kpis = m.get("kpis", [])
    if kpis:
        _kpi_fn = _kpi_mobile if MOBILE else _kpi
        kh = _kpi_fn(d, x, cy, pw, kpis, False)
        _box(d, x, cy, pw, kh, SURFACE, BORDER, R, do)
        _kpi_fn(d, x, cy, pw, kpis, do)
        cy += kh + GAP

    # 8 Footer
    cy += _footer(d, x, cy, pw, pb, do)
    return cy - y


# ---------------------------------------------------------------------------
# K 线图表渲染（整洁刻度 + 双向胶囊避撞 + 完整序列 EMA20 + 超界裁剪提示）
# ---------------------------------------------------------------------------
def _nice_ticks(lo, hi, target=5):
    span = hi - lo
    if span <= 0:
        return [lo], "%.2f"
    raw = span / max(1, target - 1)
    exp = math.floor(math.log10(raw))
    frac = raw / (10.0 ** exp)
    if frac <= 1.0:
        m = 1.0
    elif frac <= 2.0:
        m = 2.0
    elif frac <= 2.5:
        m = 2.5
    elif frac <= 5.0:
        m = 5.0
    else:
        m = 10.0
    step = m * (10.0 ** exp)
    p = math.ceil((lo - 1e-12) / step) * step
    ticks = []
    while p <= hi + 1e-12:
        ticks.append(round(p, 6))
        p += step
    if step >= 1.0 and all(abs(t - round(t)) < 1e-6 for t in ticks):
        fmt = "%.0f"
    elif step >= 0.1 and all(abs(t * 10 - round(t * 10)) < 1e-5 for t in ticks):
        fmt = "%.1f"
    else:
        fmt = "%.2f"
    return ticks, fmt


def _layout_capsules(items_with_anchor, pill_h, y_min, y_max, gap=4.0):
    """双向松弛避撞：正扫推开 → 底边回推 → 反扫推回。保证绝不重叠、绝不出界。"""
    if not items_with_anchor:
        return []
    items = sorted(items_with_anchor, key=lambda t: (t[0], -t[1].get("priority", 0)))
    avail = y_max - y_min
    if avail < pill_h:
        return []
    while len(items) > 1:
        if len(items) * pill_h + (len(items) - 1) * 1.0 <= avail:
            break
        drop_i = min(range(len(items)),
                     key=lambda i: (items[i][1].get("priority", 0), i))
        items.pop(drop_i)
    n = len(items)
    eff_gap = max(1.0, min(float(gap), (avail - n * pill_h) / (n - 1))) if n > 1 else 0.0
    step = pill_h + eff_gap
    ys = [max(y_min, min(y_max - pill_h, a - pill_h / 2.0)) for a, _ in items]
    for i in range(1, n):
        if ys[i] < ys[i - 1] + step:
            ys[i] = ys[i - 1] + step
    if ys[-1] + pill_h > y_max:
        ys[-1] = y_max - pill_h
    for i in range(n - 2, -1, -1):
        if ys[i] > ys[i + 1] - step:
            ys[i] = ys[i + 1] - step
    if ys[0] < y_min:
        ys[0] = y_min
        for i in range(1, n):
            if ys[i] < ys[i - 1] + step:
                ys[i] = ys[i - 1] + step
    return [(ys[i], items[i][1], items[i][0]) for i in range(n)]


def _draw_chart(d, y0, bars, ema20, lv, levels, groups, pb):
    h = CHART_H
    pw = W - 2 * PAD
    _box(d, PAD, y0, pw, h, SURFACE, BORDER, R, True)

    x0 = PAD + 14
    axis_x = W - PAD - AXIS_W
    cap_x1 = axis_x - 8
    cap_x0 = cap_x1 - CAP_W
    x1 = cap_x0 - 8
    plot_w = x1 - x0

    # 严格垂直预算（全部在 [y0, y0+h] 之内，绝不溢出底框）
    plot_top = y0 + CHART_HEAD_H + 6
    xax_bot = y0 + h - 8
    xax_top = xax_bot - XAX_H
    vol_bot = xax_top - 4
    vol_top = vol_bot - VOL_H
    plot_bot = vol_top - 8
    plot_h = plot_bot - plot_top

    last = bars[-1]
    cur = float(pb.get("current", last["close"]))

    # Y 轴聚焦关键价位（默认聚焦 box，保证箱体可读）
    lp = [float(it["price"]) for it in levels]
    if pb.get("chart_fit_bars", False) or not lp:
        lo = min([float(b["low"]) for b in bars] + lp)
        hi = max([float(b["high"]) for b in bars] + lp)
        pad_y = (hi - lo) * 0.08 or 1.0
        lo, hi = lo - pad_y, hi + pad_y
    else:
        lo, hi = min(lp), max(lp)
        span = hi - lo or max(1.0, abs(cur) * 0.05)
        if abs(cur - (lo + hi) / 2.0) <= span * 1.1:
            lo, hi = min(lo, cur), max(hi, cur)
            span = hi - lo or 1.0
        pad_y = span * 0.14
        lo, hi = lo - pad_y, hi + pad_y

    def py(price):
        return plot_bot - (price - lo) / (hi - lo) * plot_h

    def clamp_y(yy):
        return max(plot_top, min(plot_bot, yy))

    # 统计完全超界裁剪的 K 线数
    clipped_hi = sum(1 for b in bars if float(b["low"]) > hi)
    clipped_lo = sum(1 for b in bars if float(b["high"]) < lo)

    # 标题 + 图例 + 裁剪提示
    f_title = _font(14, bold=True)
    f_leg = _font(11)
    title_txt = "%s · %s · 最近 %d 根 · 截至 %s · 收盘 %.2f" % (
        pb["symbol"], lv, len(bars), _fmt_date(last.get("date")), float(last["close"]))
    d.text((x0, y0 + CHART_HEAD_H / 2.0 + 1), title_txt, fill=INK, font=f_title, anchor="lm")

    rx_head = W - PAD - 14
    if pb.get("show_ema20", True) and ema20:
        leg = "EMA20"
        lw = d.textlength(leg, font=f_leg)
        d.text((rx_head - lw, y0 + CHART_HEAD_H / 2.0 + 1), leg, fill=MUTED, font=f_leg, anchor="lm")
        d.line([(rx_head - lw - 20, y0 + CHART_HEAD_H / 2.0 + 1),
                (rx_head - lw - 5, y0 + CHART_HEAD_H / 2.0 + 1)], fill=EMA_COL, width=2)
        rx_head -= lw + 32
    if clipped_hi or clipped_lo:
        ct = "注：超界K线已隐藏 ↑%d ↓%d" % (clipped_hi, clipped_lo)
        cw_p, ch_p = _pill_metrics(d, ct, f_leg, 7, 2)
        _pill(d, rx_head - cw_p, y0 + (CHART_HEAD_H - ch_p) / 2.0 + 1,
              ct, f_leg, WARN, WARN_BG, WARN_BD, 7, 2, r=5)

    # 组装显示项（同 group 合并为阴影带）
    by_group = {}
    for it in levels:
        g = it.get("group")
        if g:
            by_group.setdefault(g, []).append(it)
    items = []
    for g, members in by_group.items():
        ps = sorted(float(m["price"]) for m in members)
        g_txt = groups.get(g) or next((m.get("tag", "") for m in members if m.get("tag")), "")
        lbl = ("%.2f–%.2f  %s" % (ps[0], ps[-1], g_txt)).strip() if ps[-1] - ps[0] > 0.02 \
            else ("%.2f  %s" % (ps[0], g_txt)).strip()
        items.append({
            "kind": "band", "lo": ps[0], "hi": ps[-1],
            "color": LEVEL_COLORS.get(members[0].get("side"), LEVEL_COLORS["mid"]),
            "label": lbl, "faint": False, "priority": 3,
        })
    for it in levels:
        if it.get("group"):
            continue
        faint = bool(it.get("faint", False))
        items.append({
            "kind": "line", "lo": float(it["price"]), "hi": float(it["price"]),
            "color": LEVEL_COLORS.get(it.get("side"), LEVEL_COLORS["mid"]),
            "label": ("%.2f  %s" % (float(it["price"]), it.get("tag", ""))).strip() if it.get("tag") else "",
            "faint": faint, "priority": 0 if faint else 2,
        })
    if pb.get("bands_by_level", {}).get(lv):
        items = [it for it in items if it["kind"] == "band"]

    # 整洁 Y 轴刻度 + 淡网格
    f_ax = _font(10)
    cur_y = py(cur) if lo <= cur <= hi else None
    ticks, tick_fmt = _nice_ticks(lo, hi, target=5)
    for p in ticks:
        yy = py(p)
        if yy < plot_top + 2 or yy > plot_bot - 2:
            continue
        d.line([(x0, yy), (axis_x, yy)], fill=GRID, width=1)
        if cur_y is not None and abs(yy - cur_y) < 13:
            continue
        t = tick_fmt % p
        d.text((W - PAD - 8 - d.textlength(t, font=f_ax), yy), t, fill=MUTED, font=f_ax, anchor="lm")

    # 成交量区底线
    d.line([(x0, vol_bot), (x1, vol_bot)], fill=BORDER, width=1)

    # 水平阴影带 + 水平线
    for it in items:
        yh, yl = py(it["hi"]), py(it["lo"])
        if yl < plot_top or yh > plot_bot:
            continue
        yh_c, yl_c = clamp_y(yh), clamp_y(yl)
        col = _blend(it["color"], SURFACE, 0.35) if it["faint"] else it["color"]
        if it["kind"] == "band":
            d.rectangle([x0, yh_c, x1, yl_c], fill=_blend(it["color"], SURFACE, 0.10))
            d.line([(x0, yh_c), (x1, yh_c)], fill=col, width=1)
            d.line([(x0, yl_c), (x1, yl_c)], fill=col, width=1)
        elif it["faint"]:
            d.dashed_h(x0, x1, yh_c, col, width=1, dash=5, gap=5)
        else:
            d.line([(x0, yh_c), (x1, yh_c)], fill=col, width=1)

    # 成交量柱
    slot = plot_w / max(1, len(bars))
    bw = max(1.4, min(slot * 0.68, 12.0))
    vols = [float(b.get("volume") or 0) for b in bars]
    vmax = max(vols)
    if vmax > 0:
        for i, (b, v) in enumerate(zip(bars, vols)):
            if v <= 0:
                continue
            cx = x0 + (i + 0.5) * slot
            vh = (v / vmax) * (vol_bot - vol_top)
            col = UP if float(b["close"]) >= float(b["open"]) else DOWN
            d.rectangle([cx - bw / 2.0, vol_bot - vh, cx + bw / 2.0, vol_bot],
                        fill=_blend(col, SURFACE, 0.30))

    # K 线（部分超界则钳制绘制，绝不整根丢弃）
    for i, b in enumerate(bars):
        bo, bh, bl, bc = float(b["open"]), float(b["high"]), float(b["low"]), float(b["close"])
        cx = x0 + (i + 0.5) * slot
        col = UP if bc >= bo else DOWN
        if bl > hi:
            d.polygon([(cx, plot_top - 4), (cx - 2, plot_top), (cx + 2, plot_top)],
                      fill=_blend(col, SURFACE, 0.35))
            continue
        if bh < lo:
            d.polygon([(cx, plot_bot + 4), (cx - 2, plot_bot), (cx + 2, plot_bot)],
                      fill=_blend(col, SURFACE, 0.35))
            continue
        yh_c, yl_c = clamp_y(py(bh)), clamp_y(py(bl))
        d.line([(cx, yh_c), (cx, yl_c)], fill=col, width=1.1)
        yo, yc = clamp_y(py(bo)), clamp_y(py(bc))
        y_top_b, y_bot_b = min(yo, yc), max(yo, yc)
        if y_bot_b - y_top_b < 1.0:
            y_bot_b = y_top_b + 1.0
        d.rectangle([cx - bw / 2.0, y_top_b, cx + bw / 2.0, y_bot_b], fill=col)

    # EMA20 曲线
    if pb.get("show_ema20", True) and ema20 and len(ema20) == len(bars):
        for i in range(1, len(bars)):
            p0, p1 = ema20[i - 1], ema20[i]
            if (p0 < lo and p1 < lo) or (p0 > hi and p1 > hi):
                continue
            d.line([(x0 + (i - 0.5) * slot, clamp_y(py(p0))),
                    (x0 + (i + 0.5) * slot, clamp_y(py(p1)))],
                   fill=_blend(EMA_COL, SURFACE, 0.85), width=1.5)

    # 现价虚线 + 右侧黑胶囊
    if cur_y is not None:
        d.dashed_h(x0, axis_x, cur_y, CURRENT_COL, width=1, dash=4, gap=4)
        ct = "%.2f" % cur
        d.rounded_rectangle([axis_x + 2, cur_y - 9, W - PAD - 4, cur_y + 9], radius=4, fill=CURRENT_COL)
        d.text((W - PAD - 8 - d.textlength(ct, font=f_ax), cur_y), ct, fill=SURFACE, font=f_ax, anchor="lm")

    # 右侧价位胶囊（双向松弛防重叠 + 折线引导）
    f_lbl = _font(11, bold=False)
    pill_h = 17
    anchors = []
    for it in items:
        if not it["label"]:
            continue
        anc = (py(it["hi"]) + py(it["lo"])) / 2.0
        if it["hi"] < lo or it["lo"] > hi:
            continue
        anchors.append((clamp_y(anc), it))
    placed = _layout_capsules(anchors, pill_h, plot_top, plot_bot, gap=4.0)
    # 移动端 CAP_W=0：价位标签改画在图内左侧，防重叠 + 半透明白底避免压住 K 线
    in_cap_max_w = min(180.0, plot_w * 0.5)
    for ty, it, anc in placed:
        col = it["color"]
        faint = it["faint"]
        pill_bg = _blend(col, SURFACE, 0.07 if faint else 0.12)
        pill_bd = _blend(col, SURFACE, 0.30 if faint else 0.48)
        txt_col = _blend(col, SURFACE, 0.65) if faint else col
        if MOBILE:
            lbl = _fit(d, it["label"], f_lbl, in_cap_max_w - 10)
            tw = d.textlength(lbl, font=f_lbl)
            px0 = x0 + 12
            d.rounded_rectangle([px0, ty, px0 + tw + 10, ty + pill_h],
                                radius=4, fill=_blend(SURFACE, pill_bg, 0.45),
                                outline=pill_bd, width=1)
            d.text((px0 + 5, ty + pill_h / 2.0), lbl, fill=txt_col, font=f_lbl, anchor="lm")
            d.line([(px0 + tw + 15, anc), (px0 + tw + 10, ty + pill_h / 2.0)],
                   fill=_blend(col, SURFACE, 0.45), width=1)
        else:
            lbl = _fit(d, it["label"], f_lbl, CAP_W - 10)
            tw = d.textlength(lbl, font=f_lbl)
            d.rounded_rectangle([cap_x0, ty, cap_x0 + tw + 10, ty + pill_h],
                                radius=4, fill=pill_bg, outline=pill_bd, width=1)
            d.text((cap_x0 + 5, ty + pill_h / 2.0), lbl, fill=txt_col, font=f_lbl, anchor="lm")
            lc = _blend(col, SURFACE, 0.45)
            mid_x = x1 + 3
            d.line([(x1, anc), (mid_x, anc), (mid_x, ty + pill_h / 2.0), (cap_x0, ty + pill_h / 2.0)],
                   fill=lc, width=1)

    # X 轴时间刻度（锁住首尾绝不裁切，中间与关键日期不碰撞）
    n_b = len(bars)
    last_lbl = _fmt_date(last.get("date")) + (" " + _fmt_clock(last) if lv != "daily" else "")
    first_lbl = _fmt_date(bars[0].get("date"))
    placed_x = []

    def _draw_tick(idx, lbl, align="center"):
        cx = x0 + (idx + 0.5) * slot
        lw = d.textlength(lbl, font=f_ax)
        if align == "left":
            lx = x0
        elif align == "right":
            lx = x1 - lw
        else:
            lx = max(x0, min(x1 - lw, cx - lw / 2.0))
        for a, b_ in placed_x:
            if not (lx + lw + 10 <= a or lx >= b_ + 10):
                return
        placed_x.append((lx, lx + lw))
        d.text((lx, xax_top + XAX_H / 2.0), lbl, fill=MUTED, font=f_ax, anchor="lm")

    _draw_tick(0, first_lbl, "left")
    if n_b > 1:
        _draw_tick(n_b - 1, last_lbl, "right")
    for ex in pb.get("x_extra", {}).get(lv, []):
        ex_d = _norm_date(ex.get("date"))
        for i, b in enumerate(bars):
            if _norm_date(b.get("date")) == ex_d:
                _draw_tick(i, str(ex.get("label", "")))
                break
    if n_b >= 6:
        _draw_tick(n_b // 2, _fmt_date(bars[n_b // 2].get("date")))
    if n_b >= 24:
        _draw_tick(n_b // 4, _fmt_date(bars[n_b // 4].get("date")))
        _draw_tick((n_b * 3) // 4, _fmt_date(bars[(n_b * 3) // 4].get("date")))

    return h


# ---------------------------------------------------------------------------
# 渲染入口：支持单图合成或 --split 拆成「决策卡 + 双周期图」两张高清图
# ---------------------------------------------------------------------------
def _load_bars(pb):
    bars_by_lv = {}
    ema_by_lv = {}
    inline_bars = pb.get("bars_data") or {}
    for lv in pb["levels_to_show"]:
        if lv in inline_bars and inline_bars[lv]:
            all_bars = inline_bars[lv]
        elif l2_in is not None:
            doc = l2_in.kline_doc(pb["symbol"], lv)
            all_bars = (doc or {}).get("bars") or []
        else:
            all_bars = []
        if not all_bars:
            continue
        default_n = 200 if lv in ("60m", "30m") else pb["bars"]
        n = int(pb.get("bars_by_level", {}).get(lv, default_n))
        full_ema = indicators.ema([float(b["close"]) for b in all_bars], 20)
        bars_by_lv[lv] = all_bars[-n:]
        ema_by_lv[lv] = full_ema[-n:]
    return bars_by_lv, ema_by_lv


def render(raw_pb, split=False):
    pb = _normalize(raw_pb)
    bars_by_lv, ema_by_lv = _load_bars(pb)
    if not bars_by_lv:
        raise SystemExit("[ERROR] 没有可用 K 线：" + pb["symbol"])

    pw = W - 2 * PAD
    probe = _ScaledDraw(Image.new("RGB", (10 * S, 10 * S), BG))
    dash_h = _dash(probe, PAD, PAD, pw, pb, False)
    charts_h = len(bars_by_lv) * CHART_H + max(0, len(bars_by_lv) - 1) * GAP

    if split:
        # split 模式：决策卡与 K 线图分两张，卡片不含内嵌图表
        # 图 1：纯决策卡
        h1 = PAD + dash_h + PAD
        img1 = Image.new("RGB", (W * S, int(math.ceil(h1)) * S), BG)
        d1 = _ScaledDraw(img1)
        _dash(d1, PAD, PAD, pw, pb, True)
        # 图 2：纯 K 线双图
        h2 = PAD + charts_h + PAD
        img2 = Image.new("RGB", (W * S, int(math.ceil(h2)) * S), BG)
        d2 = _ScaledDraw(img2)
        y = PAD
        for lv, bars in bars_by_lv.items():
            y += _draw_chart(d2, y, bars, ema_by_lv[lv], lv, pb["chart_levels"], pb["groups"], pb) + GAP
        return [
            ("card",   img1.resize((W, int(math.ceil(h1))), Image.LANCZOS)),
            ("charts", img2.resize((W, int(math.ceil(h2))), Image.LANCZOS)),
        ]

    def _draw_charts(dd, cy):
        h = 0
        for i, (lv, bars) in enumerate(bars_by_lv.items()):
            if i:
                h += GAP
            h += _draw_chart(dd, cy + h, bars, ema_by_lv[lv], lv,
                             pb["chart_levels"], pb["groups"], pb)
        return h

    # 图表插在剧本卡之后（_dash 内 charts_cb），量高与绘制同一口径
    dash_with_charts_h = _dash(probe, PAD, PAD, pw, pb, False, charts_cb=lambda dd, cy: charts_h)
    total_h = int(math.ceil(PAD + dash_with_charts_h + PAD))
    img = Image.new("RGB", (W * S, total_h * S), BG)
    d = _ScaledDraw(img)
    _dash(d, PAD, PAD, pw, pb, True, charts_cb=_draw_charts)
    return [("full", img.resize((W, total_h), Image.LANCZOS))]


# ---------------------------------------------------------------------------
# Discord 上传（支持 1 张或 2 张图同条消息发送）
# ---------------------------------------------------------------------------
def _send(named_pngs, pb):
    if envfile is None:
        raise SystemExit("[ERROR] 未找到 envfile 模块，无法读取 Discord 凭据")
    cfg = envfile.read()
    token, channel = cfg.get("DISCORD_TOKEN"), cfg.get("DISCORD_CHANNEL_ID")
    if not token or not channel:
        raise SystemExit("[ERROR] .env 缺 DISCORD_TOKEN / DISCORD_CHANNEL_ID")

    boundary = "----playbook" + uuid.uuid4().hex
    sym_safe = pb["symbol"].replace(".", "_")
    as_of = pb.get("meta", {}).get("asOf") or pb.get("asOf") or "—"
    payload = json.dumps({
        "content": "📊 %s 剧本图（数据截止 %s）" % (pb["symbol"], as_of),
        "allowed_mentions": {"parse": []},
    }, ensure_ascii=False).encode("utf-8")

    parts = [
        ("--%s\r\nContent-Disposition: form-data; name=\"payload_json\"\r\n"
         "Content-Type: application/json\r\n\r\n" % boundary).encode("utf-8") + payload + b"\r\n"
    ]
    for idx, (tag, png_bytes) in enumerate(named_pngs):
        fname = "%s.png" % sym_safe if tag == "full" else "%s_%s.png" % (sym_safe, tag)
        parts.append(
            ("--%s\r\nContent-Disposition: form-data; name=\"files[%d]\"; filename=\"%s\"\r\n"
             "Content-Type: image/png\r\n\r\n" % (boundary, idx, fname)).encode("utf-8")
            + png_bytes + b"\r\n"
        )
    parts.append(("--%s--\r\n" % boundary).encode("utf-8"))
    body = b"".join(parts)

    url = "https://discord.com/api/v10/channels/%s/messages" % channel
    req = urllib.request.Request(
        url, data=body,
        headers={
            "Content-Type": "multipart/form-data; boundary=" + boundary,
            "User-Agent": "DiscordBot (https://example.com, 1.0)",
            "Authorization": "Bot " + str(token),
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return 200 <= r.status < 300, "HTTP %d" % r.status
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read().decode("utf-8", "replace")).get("message", "")
        except Exception:
            detail = ""
        return False, "HTTP %d %s" % (exc.code, detail[:120])


def _load_playbook(data):
    try:
        if data == "-":
            pb = json.load(sys.stdin)
        else:
            with open(data, encoding="utf-8") as f:
                pb = json.load(f)
    except (OSError, ValueError) as exc:
        raise SystemExit("[ERROR] 读剧本失败 %s：%s" % (data, exc))
    if not isinstance(pb, dict) or not (pb.get("symbol") or (pb.get("meta") or {}).get("ticker")):
        raise SystemExit("[ERROR] 剧本 JSON 缺 symbol / meta.ticker")
    if not pb.get("scenes"):
        raise SystemExit("[ERROR] 需要 L3 单票注册剧本 scenes；旧研究 JSON 已归档")
    return pb


def _chart_png_bytes(pb, images):
    """HTML 内嵌的 K 线图：--split 时复用 charts 图，否则单独渲一张只含图表的 PNG。"""
    for tag, img in images:
        if tag == "charts":
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            return buf.getvalue()
    bars_by_lv, ema_by_lv = _load_bars(pb)
    if not bars_by_lv:
        return None
    charts_h = len(bars_by_lv) * CHART_H + max(0, len(bars_by_lv) - 1) * GAP
    h2 = PAD + charts_h + PAD
    img2 = Image.new("RGB", (W * S, int(math.ceil(h2)) * S), BG)
    d2 = _ScaledDraw(img2)
    y = PAD
    for lv, bars in bars_by_lv.items():
        y += _draw_chart(d2, y, bars, ema_by_lv[lv], lv, pb["chart_levels"], pb["groups"], pb) + GAP
    img2 = img2.resize((W, int(math.ceil(h2))), Image.LANCZOS)
    buf = io.BytesIO()
    img2.save(buf, format="PNG")
    return buf.getvalue()


def write_playbook_html(pb, path, chart_pngs=()):
    text = playbook_doc.build_html(pb, chart_pngs)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return len(text.encode("utf-8"))


def main():
    ap = argparse.ArgumentParser(description="剧本 JSON → 结构化卡片图 → Discord")
    source = ap.add_mutually_exclusive_group(required=True)
    source.add_argument("--data", help="单票剧本 JSON 文件路径，'-' 表示 stdin")
    source.add_argument("--symbol", help="从 L3 注册表读取已发布的单票剧本，如 US.XXX")
    ap.add_argument("--no-send", action="store_true", help="只出图不发送")
    ap.add_argument("--split", action="store_true", help="拆成决策卡 + K线图两张同发（Discord 预览更清晰）")
    ap.add_argument("--mobile", dest="mobile", action="store_true", default=True,
                    help="移动端竖屏卡（750 宽单列）；默认开启")
    ap.add_argument("--desktop", dest="mobile", action="store_false",
                    help="桌面宽图（1280 宽）")
    ap.add_argument("--out", default=None, help="图片输出路径（--split 时自动加 _card/_charts 后缀）")
    args = ap.parse_args()

    if args.mobile:
        _apply_mobile_tokens()

    if args.symbol:
        import _boot_agents  # noqa: F401 复用项目模块路径
        import trade_plans
        try:
            data = trade_plans.playbook_for(args.symbol)
        except (ValueError, OSError) as exc:
            ap.error(str(exc))
    else:
        data = _load_playbook(args.data)
    pb = _normalize(data)
    images = render(pb, split=args.split)

    suffix = "_mobile" if args.mobile else ""
    base_out = args.out or os.path.join(_REPO, "agents", "output", "playbook",
                                        pb["symbol"].replace(".", "_") + suffix + ".png")
    root, ext = os.path.splitext(base_out)
    ext = ext or ".png"
    os.makedirs(os.path.dirname(os.path.abspath(base_out)), exist_ok=True)

    named_pngs = []
    for tag, img in images:
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        png = buf.getvalue()
        path = base_out if tag == "full" else "%s_%s%s" % (root, tag, ext)
        with open(path, "wb") as f:
            f.write(png)
        print("已出图：%s (%d×%d, %d 字节)" % (path, img.width, img.height, len(png)))
        named_pngs.append((tag, png))

    html_path = (root + ".html") if args.out else os.path.join(
        os.path.dirname(os.path.abspath(base_out)), pb["symbol"].replace(".", "_") + ".html")
    chart_png = _chart_png_bytes(pb, images)
    nbytes = write_playbook_html(pb, html_path, [chart_png] if chart_png else [])
    print("已生成 HTML：%s (%d 字节)" % (html_path, nbytes))

    if not args.no_send:
        ok, detail = _send(named_pngs, pb)
        print("Discord：" + ("已发送 " if ok else "发送失败 ") + detail)


if __name__ == "__main__":
    main()
