"""设置页的读写。**L3 的能力，不是页面的能力** —— `server/app.py` 只路由。

调度就是 `intent.json` 里的 `schedule.slots`：一天要刷的那几个时刻。
读就把它原样交出去，写就把整张表原样写回去。这里不判断"哪一档是收盘"、
不生成时刻表、不改节奏——代码只负责到点刷新。

通知段（token / chatId）仍是第二块：凭据不回显，读只给"配没配"。

读不放在 `server/read_model.py`：那儿拥有的是**派生**读模型（从事实和账本算出来的一屏），
设置屏**不派生任何东西** —— 它把配置文件原样读出来。
"""
import json

import _boot_trading  # noqa: E402,F401  sys.path 只在这里设一次

import atomic_json
import decide
import paths_l3 as paths
import scheduler
import timeutil


# ---------------------------------------------------------------------------
# 读
# ---------------------------------------------------------------------------

def read():
    """设置屏要的东西。一次出齐。**不 build、不读事实表。**"""
    sked = decide.intent()["schedule"]
    st = scheduler.status()
    return {
        "schedule": {
            "enabled": bool(st.get("enabled")),
            "changedAt": st.get("changedAt"),
            "slots": list(sked["slots"]),
            "notifyAt": list(sked["notifyAt"]),
            "delayMinutes": sked["delayMinutes"],
            "scheduleChangedAt": sked.get("changedAt"),
        },
        "notify": _read_notify(),
        "opend": _read_opend(),
    }


def _read_notify():
    """通知段状态。**只给"配没配"，不给 token 本身。**

    chatId 是数字不是凭据，回显它才能确认发到的是不是那个群；
    token 一旦显示就留在 DOM / 截图 / 浏览器历史里，所以只回一个布尔。
    """
    doc = atomic_json.read_json(paths.telegram_config_path(), default={}) or {}
    chat = doc.get("chatId")
    return {
        "tokenConfigured": bool(doc.get("token")),
        "chatId": "" if chat is None else str(chat),
        "chatConfigured": bool(chat),
    }


# ---------------------------------------------------------------------------
# 写
# ---------------------------------------------------------------------------

def write(section, payload):
    """写一块。返回 `{"ok": True, "diff": [...]}`。校验不过抛 ValueError。"""
    if not isinstance(payload, dict):
        raise ValueError("请求体必须是对象")
    if section == "schedule":
        return _write_schedule(payload)
    if section == "notify":
        return _write_notify(payload)
    if section == "opend":
        return _write_opend(payload)
    raise ValueError("没有这个 section：%r（可选 schedule / notify / opend）" % (section,))


def _write_schedule(payload):
    """写调度段：刷新时刻表 + 推送时刻。**只写 intent.json 一个文件。**"""
    slots = payload.get("slots")
    if not isinstance(slots, list) or not slots:
        raise ValueError("slots 必须是非空数组")
    for t in slots:
        if not _is_hhmm(t):
            raise ValueError("刷新时代 %r 不是 HH:MM" % (t,))
    notify_at = payload.get("notifyAt")
    if not isinstance(notify_at, list) or not notify_at:
        raise ValueError("notifyAt 必须是非空数组")
    for t in notify_at:
        if not _is_hhmm(t):
            raise ValueError("推送时刻 %r 不是 HH:MM" % (t,))

    path = paths.intent_path()
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    old = doc["schedule"]
    diff = []
    if slots != old["slots"]:
        diff.append({"field": "slots", "from": old["slots"], "to": slots})
    if notify_at != old["notifyAt"]:
        diff.append({"field": "notifyAt", "from": old["notifyAt"], "to": notify_at})
    if not diff:
        # 没改就不写。写一遍只会把 changedAt 刷成"现在"——
        # 页面上的"最后改动时间"就变成"最后点击保存的时间"了。
        return {"ok": True, "diff": []}

    doc["schedule"]["slots"] = slots
    doc["schedule"]["notifyAt"] = notify_at
    # 留痕用 changedAt。**不给 intent.version 造读者** —— 它没有读者（Plan D6）：
    # 每次保存都升一版加一条 changelog，一个月后那文件全是"把 11:30 改成 12:00"。
    doc["schedule"]["changedAt"] = timeutil.now_iso()
    atomic_json.write_json(path, doc)
    return {"ok": True, "diff": diff}


def _read_opend():
    """OpenD 盘中配置。读原样，不派生、不碰事实表。"""
    import opend_config
    return opend_config.read()


def _write_opend(payload):
    """写 OpenD 盘中配置（周期数组 + lookback）。只写 config/opend.json。"""
    import opend_config
    ps = payload.get("periods")
    if not isinstance(ps, list) or not ps or any(not isinstance(p, str) for p in ps):
        raise ValueError("periods 必须是非空字符串数组")
    n = payload.get("lookback")
    if not isinstance(n, int) or isinstance(n, bool) or n < 1 or n > 60:
        raise ValueError("lookback 必须是 1-60 的整数")
    path = paths.opend_path()
    old = opend_config.read()
    doc = {"periods": ps, "lookback": n}
    if doc == old:
        return {"ok": True, "diff": []}
    atomic_json.write_json(path, doc)
    return {"ok": True, "diff": [{"field": k, "from": old[k], "to": doc[k]}
                                 for k in doc if old[k] != doc[k]]}


def _write_notify(payload):
    """改通知段。**token 只写不读**：写进去就再也不回显。"""
    path = paths.telegram_config_path()
    doc = atomic_json.read_json(path, default={}) or {}
    diff = []

    token = payload.get("token")
    if token is not None:
        if not isinstance(token, str) or not token.strip():
            raise ValueError("token 必须是非空字符串")
        token = token.strip()
        if token != doc.get("token"):
            # diff 里也不回显 token —— 只说"改过了"。
            diff.append({"field": "token", "from": "***", "to": "***"})
        doc["token"] = token

    chat = payload.get("chatId")
    if chat is not None:
        if isinstance(chat, bool) or not isinstance(chat, (str, int)):
            raise ValueError("chatId 必须是字符串或整数")
        chat = str(chat).strip()
        if not chat:
            raise ValueError("chatId 不能为空")
        if chat != doc.get("chatId"):
            diff.append({"field": "chatId", "from": doc.get("chatId"), "to": chat})
        doc["chatId"] = chat

    if not diff:
        return {"ok": True, "diff": []}
    atomic_json.write_json(path, doc)
    return {"ok": True, "diff": diff}


# ---------------------------------------------------------------------------
# 校验
# ---------------------------------------------------------------------------

def _is_hhmm(v):
    """`HH:MM`。用 split 判，**不用正则**。"""
    if not isinstance(v, str):
        return False
    parts = v.split(":")
    if len(parts) != 2 or len(parts[0]) != 2 or len(parts[1]) != 2:
        return False
    if not parts[0].isdigit() or not parts[1].isdigit():
        return False
    return 0 <= int(parts[0]) <= 23 and 0 <= int(parts[1]) <= 59
