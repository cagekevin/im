"""把「观察台那一屏」发到 Telegram。**只发，不做判断。**

发什么：一条 HTML 文本消息——破位/额度、开平持仓、异常数、信号池前几只。
不发图片、不嵌套网页：Telegram 里能内嵌网页的是 Web App（需要 https 公网地址 +
inline keyboard），现在没有公网入口，先把"手机上能一眼看完"这件事做掉。

什么时候发：只跟着 `tick` 的档位走（档位表在 `config/intent.json` 的 `schedule`，
**这里不抄一遍时刻**——抄了改配置就会过期），同一个播放/暂停开关控制。
手动跑一轮不发——人按按钮不该打扰频道。

凭据放 `config/telegram.json`（**不进 git**）：

    {"token": "123456:ABC-DEF...", "chatId": "123456789"}

token 从 @BotFather 拿；chatId 给 bot 发一条消息后，
`https://api.telegram.org/bot<token>/getUpdates` 里能看。

**失败不许影响这一轮**：数据已经算完写进账本了，发不出去只是少一条消息。
所以 push() 永远不抛异常，只返回结果给调用方写日志。
"""
import json
import os
import sys
import urllib.error
import urllib.request

import _boot_trading  # noqa: E402,F401  sys.path 只在这里设一次

import decide         # noqa: E402
import paths_l3 as paths  # noqa: E402

API = "https://api.telegram.org/bot%s/sendMessage"
API_DOC = "https://api.telegram.org/bot%s/sendDocument"


def _esc(s):
    """Telegram 的 HTML 模式只认几个标签，正文里的 & < > 必须转义，
    否则一只票叫 "A&B" 就能把整条消息弄成解析错误。"""
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _pct(v):
    if v is None:
        return "—"
    n = float(v)
    return ("+" if n > 0 else "") + "%.2f%%" % n


def _num(v):
    return "—" if v is None else "%.2f" % float(v)


def compose(b, slot=None):
    """一轮结果 → Telegram 消息正文（HTML）。纯函数，不读盘、不发网络。"""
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
    lines = ["<b>美股复盘 · %s</b>" % _esc(head)]
    if b.get("marketStale"):
        lines.append("⚠ 全市场数据停在 %s" % _esc((b.get("as_of") or "")[:10]))
    lines.append("破位 %d/%d · 额度 %.0f%% · 数据截止 %s"
                 % (breach["effective"], breach["total"], quota,
                    _esc((b.get("as_of") or "—")[:16])))
    lines.append("开仓 %d · 平仓 %d · 持仓 %d · 异常 %d"
                 % (opens, closes, len(state.get("positions") or []), len(anomalies)))

    pool = state.get("watchlist") or []
    lines.append("")
    if not pool:
        lines.append("<b>信号池</b>\n（空）")
    else:
        rows = ["<b>信号池</b>"]
        for w in pool[:8]:
            f = idx.get((w["symbol"], w.get("level")))
            if f is None:
                rows.append("· %s（无数据）" % _esc(w["symbol"]))
                continue
            # 共振级由 executor.build_levels 回填在 watchlist 行的 resonance（数字）。
            # 原来读的是 resonanceLevels（列表），账本行从来没有这个字段 →
            # 通知里的"共振 N"从没显示过。收口时改成读真字段。
            res = w.get("resonance")
            res_txt = (" · 共振 %d" % res) if res else ""
            rows.append("· <b>%s</b> %s %s · 距上沿 %s · CD %s%s"
                        % (_esc(w["symbol"].replace("US.", "")), _num(f.close),
                           _pct(f.chg), _pct(getattr(f, "distBlueUpper", None)),
                           _esc((w.get("cdDate") or "—")[5:]), res_txt))
        if len(pool) > 8:
            rows.append("…另 %d 只" % (len(pool) - 8))
        lines.append("\n".join(rows))

    return "\n".join(lines)


def _read_config():
    """读凭据。没有就是没有，不猜、不从环境变量兜（两个来源迟早分叉）。"""
    path = paths.telegram_config_path()
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(doc, dict) or not doc.get("token") or not doc.get("chatId"):
        return None
    return doc


def _caption(text, limit=1024):
    """附件说明的字数上限是 1024，超了 Telegram 直接拒收。按行截，不留半句。"""
    if len(text) <= limit:
        return text
    out = []
    used = 0
    for line in text.split("\n"):
        if used + len(line) + 1 > limit - 12:
            break
        out.append(line)
        used += len(line) + 1
    out.append("…（截断）")
    return "\n".join(out)


def send(text, cfg):
    """发一条纯文本消息。返回 (ok, 说明)。**说明里不许出现 token。**"""
    body = json.dumps({
        "chat_id": cfg["chatId"],
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }).encode("utf-8")
    return _post(API % cfg["token"], body, "application/json")


def send_document(path, caption, cfg):
    """发一个文件（当天快照 HTML）+ 说明文字。

    Telegram 里它显示成附件，点开是完整页面（CSS/数据都内联，不需要联网）。
    **不是"内嵌网页"**——那是 Web App，需要 https 公网地址，现在没有。

    标准库没有 multipart，这里手拼：字段少（chat_id / caption / document），
    拼错的代价是 400，能在日志里看见，比引入 requests 划算。
    """
    name = os.path.basename(path)
    with open(path, "rb") as f:
        data = f.read()

    boundary = "----imreview" + os.urandom(8).hex()
    parts = []
    for field, value in (("chat_id", cfg["chatId"]),
                         ("caption", _caption(caption)),
                         ("parse_mode", "HTML")):
        parts.append(
            ("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n"
             % (boundary, field, value)).encode("utf-8"))
    parts.append(
        ("--%s\r\nContent-Disposition: form-data; name=\"document\"; filename=\"%s\"\r\n"
         "Content-Type: text/html\r\n\r\n" % (boundary, name)).encode("utf-8"))
    parts.append(data)
    parts.append(("\r\n--%s--\r\n" % boundary).encode("utf-8"))

    return _post(API_DOC % cfg["token"], b"".join(parts),
                 "multipart/form-data; boundary=%s" % boundary)


def _post(url, body, content_type):
    req = urllib.request.Request(url, data=body,
                                 headers={"Content-Type": content_type})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status == 200, "HTTP %d" % r.status
    except urllib.error.HTTPError as exc:
        # Telegram 的 4xx 会带 description（比如 chat not found），但它也可能
        # 回显 URL——所以只留状态码和前 80 字的描述，别把 token 写进日志。
        try:
            detail = json.loads(exc.read().decode("utf-8", "replace")).get("description", "")
        except Exception:
            detail = ""
        return False, "HTTP %d %s" % (exc.code, str(detail)[:80])
    except (urllib.error.URLError, OSError) as exc:
        return False, "网络错误 %s" % type(exc).__name__


def push(b, slot=None, document=None):
    """发一轮。**永远不抛异常**，返回结果供 tick 写进日志。

    `document` 给了就发"附件 + 说明"，否则发纯文本。
    附件只给我已有的产物（当天快照 HTML），不在这里现场生成任何东西。
    """
    cfg = _read_config()
    if cfg is None:
        return {"skipped": "no_config"}

    text = compose(b, slot)
    if document and os.path.exists(document):
        ok, detail = send_document(document, text, cfg)
        sent = "document"
    else:
        ok, detail = send(text, cfg)
        sent = "text"

    if not ok:
        print("[telegram] 发送失败：%s" % detail, file=sys.stderr)
    return {"ok": ok, "detail": detail, "sent": sent}
