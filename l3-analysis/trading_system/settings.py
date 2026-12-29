"""设置页的读写。**L3 的能力，不是页面的能力** —— `server/app.py` 只路由。


通知段（token / channelId）仍是第二块：凭据不回显，读只给"配没配"。

读不放在 `server/read_model.py`：那儿拥有的是**派生**读模型（从事实和账本算出来的一屏），
设置屏**不派生任何东西** —— 它把配置文件原样读出来。
"""
import json
import os

import _boot_trading  # noqa: E402,F401  sys.path 只在这里设一次

import alert_service
import atomic_json
import envfile
import paths_l3 as paths
import periods
import timeutil


def load_params(path=None):
    """读 params.json。这是唯一的参数来源，代码里不许硬编码数字。"""
    path = path or os.path.join(paths.config_dir(), "params.json")
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    return doc["params"], doc.get("version", "unknown")


_INTENT_CACHE = {}


def intent():
    """L3 的意图：默认展示周期与概念名称。

    **周期集合不在这里。** 六个周期一视同仁，全都要算（2026-12-06 用户定）。
    留一个 `wantLevels` 白名单，等于允许"某些周期的信号天生不存在"——
    而它们的数据一直都在（L2 补表扫的是全部有 K 线的周期），只是没人判。

    **只有 L3 能读这个。** L1/L2 不许 import 本函数——
    "我要什么"是判断，不是事实；下面两层只接收它转成的参数。
    """
    path = paths.intent_path()
    mtime = os.path.getmtime(path)
    hit = _INTENT_CACHE.get(path)
    if hit and hit[0] == mtime:
        return hit[1]

    with open(path, encoding="utf-8") as f:
        doc = json.load(f)

    default = doc.get("defaultLevel")
    if default is None:
        raise ValueError("%s 缺 defaultLevel" % path)
    if default not in periods.KNOWN:
        raise ValueError("%s 的 defaultLevel=%r 不是合法周期（可选 %s）"
                         % (path, default, " / ".join(periods.KNOWN)))

    # 大盘是清单里的一个普通概念，名字是意图。
    # 缺了它不许兜一个默认值：兜了就是"破位判定找不到成员却照样算出 0/4"，
    # 额度按最坏情况缩到 0，看起来像"市场全破"，实际是配置没配。
    market = doc.get("marketConcept")
    if not isinstance(market, str) or not market.strip():
        raise ValueError("%s 缺 marketConcept（大盘在清单里的概念名，"
                         "破位判定按它找成员）" % path)

    out = {"defaultLevel": default, "version": doc.get("version"),
           "marketConcept": market}
    _INTENT_CACHE[path] = (mtime, out)
    return out


def want_levels():
    """这一轮要算的周期：**全部，从长到短。**

    不读配置。周期是数据的属性，不是意图：
    L1 有什么 → L2 算什么 → L3 就都判。
    """
    return list(periods.order(periods.KNOWN))


def default_level():
    """页面没指定周期时用哪个（意图）。"""
    return intent()["defaultLevel"]


def _config_json(name, what):
    """读 L3 自己的配置。只有 L3 能调——下面两层不许碰。"""
    path = os.path.join(paths.config_dir(), name)
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    if not doc:
        raise RuntimeError("%s（%s）是空的 —— 拒绝启动" % (path, what))
    return doc


def discipline_items():
    """六条纪律的文案。规则本身在执行手册里，这里只提供"给页面显示的那一份"。"""
    return _config_json("discipline.json", "纪律总表").get("items") or []


def ui_text():
    """展示词：action / position 的中文名。只翻字，不做判断。"""
    doc = _config_json("ui.json", "展示词")
    return {"decisionAction": doc.get("decisionAction") or {},
            "position": doc.get("position") or {}}



# ---------------------------------------------------------------------------
# 读
# ---------------------------------------------------------------------------

def read():
    """设置屏要的东西。一次出齐。**不 build、不读事实表。**"""
    return {
        "notify": _read_notify(),
        "opend": _read_opend(),
        "alerts": alert_service.status(),
    }


def _read_notify():
    """通知段状态。**只给"配没配"，不给 token 本身。**

    channelId 是频道号不是凭据，回显它才能确认发到的是不是那个频道；
    token 一旦显示就留在 DOM / 截图 / 浏览器历史里，所以只回一个布尔。
    """
    doc = envfile.read()
    channel = doc.get("DISCORD_CHANNEL_ID")
    return {
        "tokenConfigured": bool(doc.get("DISCORD_TOKEN")),
        "channelId": "" if channel is None else str(channel),
        "channelConfigured": bool(channel),
    }


# ---------------------------------------------------------------------------
# 写
# ---------------------------------------------------------------------------

def write(section, payload):
    """写一块。返回 `{"ok": True, "diff": [...]}`。校验不过抛 ValueError。"""
    if not isinstance(payload, dict):
        raise ValueError("请求体必须是对象")
    if section == "notify":
        return _write_notify(payload)
    if section == "opend":
        return _write_opend(payload)
    raise ValueError("没有这个 section：%r（可选 notify / opend）" % (section,))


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
    path = paths.opend_path()
    old = opend_config.read()
    doc = {"periods": ps, "lookback": old["lookback"]}
    if doc == old:
        return {"ok": True, "diff": []}
    atomic_json.write_json(path, doc)
    return {"ok": True, "diff": [{"field": k, "from": old[k], "to": doc[k]}
                                 for k in doc if old[k] != doc[k]]}


def _write_notify(payload):
    """改通知段。**token 只写不读**：写进去就再也不回显。"""
    doc = envfile.read()
    changes = {}
    diff = []

    token = payload.get("token")
    if token is not None:
        if not isinstance(token, str) or not token.strip():
            raise ValueError("token 必须是非空字符串")
        token = token.strip()
        if token != doc.get("DISCORD_TOKEN"):
            # diff 里也不回显 token —— 只说"改过了"。
            diff.append({"field": "token", "from": "***", "to": "***"})
        changes["DISCORD_TOKEN"] = token

    channel = payload.get("channelId")
    if channel is not None:
        if isinstance(channel, bool) or not isinstance(channel, (str, int)):
            raise ValueError("channelId 必须是字符串或整数")
        channel = str(channel).strip()
        if not channel:
            raise ValueError("channelId 不能为空")
        if channel != doc.get("DISCORD_CHANNEL_ID"):
            diff.append({"field": "channelId", "from": doc.get("DISCORD_CHANNEL_ID"),
                         "to": channel})
        changes["DISCORD_CHANNEL_ID"] = channel

    if not diff:
        return {"ok": True, "diff": []}
    envfile.update(changes)
    return {"ok": True, "diff": diff}


# ---------------------------------------------------------------------------
# 校验
# ---------------------------------------------------------------------------
