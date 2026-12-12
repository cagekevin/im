"""把「观察台那一屏」和告警发到 Discord。**只发，不做判断。**

唯一的通知通道（PLAN-13 §七已从 Telegram 改为 Discord）。Bot API 走
`POST /channels/{channelId}/messages`，用 embed 结构化卡片——展示效果比
Telegram 的纯文本好，也是换通道的原因。

凭据放 `config/discord.json`（**不进 git**）：
    {"token": "MTI...", "channelId": "1581174922137309224"}
token 从 Developer Portal → Bot 拿；channelId 是目标文字频道的 ID。
**token 只写不回显**：日志、返回、diff 里都不许出现它。

什么时候发：只跟着 tick 的档位走（时刻表在 config/intent.json，这里不抄）。
手动跑一轮不发。失败不许影响这一轮——push() 永远不抛，只返回结果。
"""
import json
import os
import sys
import urllib.error
import urllib.request

import _boot_trading  # noqa: E402,F401  sys.path 只 here 设一次

import decide         # noqa: E402
import paths_l3 as paths  # noqa: E402

API = "https://discord.com/api/v10/channels/%s/messages"
MAX_EMBEDS = 10          # 一条消息最多 10 个 embed
MAX_FIELDS = 25          # 一个 embed 最多 25 个 field
MAX_TOTAL = 6000         # 一条消息所有 embed 的字符合计
MAX_FIELD_VALUE = 1024
COLOR_REVIEW = 0x2E86C1  # 观察台：蓝
COLOR_ALERT = 0xE67E22   # 告警：橙


def _read_config():
    """读凭据。没有就是没有，不猜、不从环境变量兜（两个来源迟早分叉）。"""
    path = paths.discord_config_path()
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(doc, dict) or not doc.get("token") or not doc.get("channelId"):
        return None
    return doc


def _pct(v):
    if v is None:
        return "—"
    n = float(v)
    return ("+" if n > 0 else "") + "%.2f%%" % n


def _num(v):
    return "—" if v is None else "%.2f" % float(v)


def compose(b, slot=None):
    """一轮结果 → embed 对象（纯函数，不读盘、不发网络）。

    Discord embed 没有 HTML 转义问题（文本就是纯文本），票名里的 & < > 原样即可。
    """
    params = b["params"]
    breach = b["breach"]
    state = b["state"]
    idx = b.get("fact_index") or {}
    decisions = b.get("decisions") or []
    anomalies = b.get("anomalies") or []

    opens = sum(1 for d in decisions if d.action == "open")
    closes = sum(1 for d in decisions if d.action == "close")
    quota = decide.quota_ratio(breach["effective"], params) * 100
    head = "%s %s" % (b["today"], slot) if slot else b["today"]

    fields = [
        {"name": "概览", "value": "破位 %d/%d · 额度 %.0f%% · 数据截止 %s"
         % (breach["effective"], breach["total"], quota, (b.get("as_of") or "—")[:16]),
         "inline": False},
        {"name": "判定", "value": "开仓 %d · 平仓 %d · 持仓 %d · 异常 %d"
         % (opens, closes, len(state.get("positions") or []), len(anomalies)),
         "inline": False},
    ]

    pool = state.get("watchlist") or []
    rows = []
    for w in pool[:8]:
        f = idx.get((w["symbol"], w.get("level")))
        if f is None:
            rows.append("· %s（无数据）" % w["symbol"])
            continue
        res = w.get("resonance")
        res_txt = (" · 共振 %d" % res) if res else ""
        rows.append("· **%s** %s %s · 距上沿 %s · CD %s%s"
                    % (w["symbol"].replace("US.", ""), _num(f.close),
                       _pct(f.chg), _pct(getattr(f, "distBlueUpper", None)),
                       (w.get("cdDate") or "—")[5:], res_txt))
    if len(pool) > 8:
        rows.append("…另 %d 只" % (len(pool) - 8))
    fields.append({"name": "信号池", "value": "\n".join(rows) or "（空）",
                   "inline": False})

    return {"title": "美股复盘 · %s" % head, "color": COLOR_REVIEW, "fields": fields}


def _post(embeds, cfg, content=None):
    """发一条带 embed 的消息。返回 (ok, 说明)。**说明里不许出现 token。**"""
    body = {"embeds": embeds, "allowed_mentions": {"parse": []}}
    if content:
        body["content"] = content[:2000]
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    url = API % str(cfg["channelId"])
    req = urllib.request.Request(
        url, data=data,
        headers={"Content-Type": "application/json",
                 "User-Agent": "DiscordBot (https://example.com, 1.0)",
                 "Authorization": "Bot " + str(cfg["token"])})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status == 200, "HTTP %d" % r.status
    except urllib.error.HTTPError as exc:
        # 只留状态码 + 前 80 字的 message，绝不回显 URL 或 token。
        try:
            detail = json.loads(exc.read().decode("utf-8", "replace")).get("message", "")
        except Exception:
            detail = ""
        return False, "HTTP %d %s" % (exc.code, str(detail)[:80])
    except (urllib.error.URLError, OSError) as exc:
        return False, "网络错误 %s" % type(exc).__name__


def send(embeds, cfg, content=None):
    """发一条消息（embeds 列表）。告警模块用它发自己的 embed。"""
    return _post(embeds, cfg, content)


def push(b, slot=None, document=None):
    """发一轮。永远不抛异常，返回结果供 tick 写进日志。

    `document` 保留是为了兼容调用方——Discord 不上传 HTML 快照附件
    （embed 已经承载同样信息，附件体验反而差），参数收到后忽略。
    """
    cfg = _read_config()
    if cfg is None:
        return {"skipped": "no_config"}

    embed = compose(b, slot)
    push_advice(cfg)  # 每次推送前先发纪律提示，正文在后
    ok, detail = _post([embed], cfg)
    if not ok:
        print("[discord] 发送失败：%s" % detail, file=sys.stderr)
    return {"ok": ok, "detail": detail, "sent": "embed"}


# ---------------------------------------------------------------------------
# 纪律提示：文案在 config/advice.txt（用户常年维护），代码不硬编码任何内容
# ---------------------------------------------------------------------------

def advice_text():
    """读纪律提示。文件不存在 / 空 → None，跳过——不硬编码兜底文案。"""
    path = paths.advice_path()
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read().strip()
    except (OSError, ValueError):
        return None
    return text or None


def _advice_embed(text):
    """纪律提示 → 一个 embed。Discord 正文纯文本，特殊字符无需转义。"""
    return {"title": "⏸ 先看这条 · 交易纪律", "color": 0xF1C40F,
            "description": text[:4000]}


def push_advice(cfg):
    """发纪律提示。失败不抛、不影响正文——它是提醒，不是判定。"""
    text = advice_text()
    if text is None:
        return {"skipped": "no_advice"}
    ok, detail = _post([_advice_embed(text)], cfg)
    if not ok:
        print("[discord] 纪律提示发送失败：%s" % detail, file=sys.stderr)
    return {"ok": ok, "detail": detail, "sent": "advice"}
