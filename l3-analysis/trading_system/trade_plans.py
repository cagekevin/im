"""单票剧本注册表：L3 拥有完整剧本与股票级关注状态。"""
import datetime
import json
import math

import _boot_trading  # noqa: F401
import atomic_json
import filelock
import paths_l3 as paths
import timeutil
from trade_math import plan_rr

EXTRA_PERIODS = ("5m",)  # 仅计划票，非全清单默认周期。


def read():
    try:
        with open(paths.trade_plans_path(), encoding="utf-8") as f:
            doc = json.load(f)
    except FileNotFoundError:
        return {}
    if not isinstance(doc, dict):
        raise ValueError("交易计划配置必须是对象")
    return doc


def playbook_for(symbol):
    record = read().get(symbol)
    if not isinstance(record, dict) or not isinstance(record.get("playbook"), dict):
        raise ValueError("未登记该股票的剧本：%s" % symbol)
    return record["playbook"]


def enabled(ctx):
    return [s for s in ctx.watch_symbols if ctx.trade_plans.get(s, {}).get("enabled") is True
            and ctx.trade_plans[s].get("playbook")]


def _number(value, name, positive=True):
    if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value):
        raise ValueError(name + " 必须是有限数字")
    if (positive and value <= 0) or (not positive and value < 0):
        raise ValueError(name + " 数值无效")
    return value


ROLES = ("zone_low", "zone_high", "entry", "stop", "target", "level")
# 页面详情展示的作者原文（核心结论、多周期中枢、锚点、共识、价格行为、结构标签）；出图数组不在此列。
REPORT_KEYS = ("meta", "verdict", "skipZone", "levels", "dedup", "friction", "pa", "chart_levels")


def _level_price(scene, role):
    for level in scene.get("price_levels") or []:
        if role in (level.get("roles") or []):
            return level.get("price")
    return None


def _rr(scene, target_price, entry, buffer):
    stop = _level_price(scene, "stop")
    direction = scene["dir"]
    if not entry or not stop or direction == "watch" or buffer is None:
        return None
    result = plan_rr(entry, stop, target_price, direction=direction, stop_buffer=buffer)
    return result["rr"] if result else None


def _validate_levels(scene):
    """一个价位一条：价格唯一、roles 合法；观察区成对（同一 zone 有上下沿）。"""
    levels = scene.get("price_levels")
    if not isinstance(levels, list) or not levels:
        raise ValueError("场景缺少 price_levels")
    seen, unique, zones = set(), set(), {}
    for level in levels:
        if not isinstance(level, dict):
            raise ValueError("price_levels 项必须是对象")
        price = _number(level.get("price"), "价位")
        if price in seen:
            raise ValueError("同一场景内价位重复：%s" % price)
        seen.add(price)
        roles = level.get("roles")
        if not isinstance(roles, list) or not roles or any(r not in ROLES for r in roles):
            raise ValueError("价位 roles 无效")
        for role in roles:
            if role in ("entry", "stop") and role in unique:
                raise ValueError("场景只能有一个 %s 价位" % role)
            unique.add(role)
        if ("target" in roles or "level" in roles) and not (
                isinstance(level.get("label"), str) and level["label"].strip()):
            raise ValueError("目标或结构位缺少 label")
        if level.get("high") is not None and _number(level["high"], "目标上沿") < price:
            raise ValueError("目标区间高低颠倒")
        zone_roles = [r for r in roles if r in ("zone_low", "zone_high")]
        if zone_roles:
            zone = level.get("zone")
            if type(zone) is not int or zone < 0:
                raise ValueError("观察区价位缺少 zone 序号")
            zones.setdefault(zone, set()).update(zone_roles)
    for zone, got in zones.items():
        if got != {"zone_low", "zone_high"}:
            raise ValueError("观察区 %s 必须同时有上下沿" % zone)


def _validate(playbook):
    if not isinstance(playbook, dict):
        raise ValueError("playbook 必须是对象")
    as_of = playbook.get("asOf")
    if not timeutil.parse(as_of):
        try:
            if datetime.date.fromisoformat(as_of).isoformat() != as_of:
                raise ValueError
        except (TypeError, ValueError):
            raise ValueError("playbook.asOf 必须是有效日期或带时区时间") from None
    scenes = playbook.get("scenes")
    if not isinstance(scenes, list) or not 1 <= len(scenes) <= 4:
        raise ValueError("请发布 1-4 个场景")
    ranks = set()
    for scene in scenes:
        if not isinstance(scene, dict) or scene.get("dir") not in ("long", "short", "watch"):
            raise ValueError("场景方向无效")
        rank = scene.get("rank")
        if type(rank) is not int or rank not in (1, 2, 3, 4) or rank in ranks:
            raise ValueError("场景 rank 必须唯一且为 1-4")
        ranks.add(rank)
        if not isinstance(scene.get("title"), str) or not scene["title"].strip():
            raise ValueError("场景缺少 title")
        if not isinstance(scene.get("why"), str) or not scene["why"].strip():
            raise ValueError("场景缺少 why")
        _validate_levels(scene)
        if "stop_buffer" in scene:
            _number(scene["stop_buffer"], "止损缓冲", False)
    return {**playbook, "publishedAt": timeutil.now_iso(), "scenes": sorted(scenes, key=lambda s:s["rank"])}


def write(payload, watch_symbols):
    symbol = payload.get("symbol")
    action = payload.get("action")
    if action not in ("enable", "disable", "publish", "clear", "enable_all", "disable_all"):
        raise ValueError("需要 symbol 和 enable/disable/publish/clear（全选使用 enable_all/disable_all）")
    path = paths.trade_plans_path()
    if action in ("enable_all", "disable_all"):
        wanted = action == "enable_all"
        with filelock.exclusive(path + ".lock"):
            doc = read()
            diff = []
            for s, record in list(doc.items()):
                if not isinstance(record, dict) or not record.get("playbook"):
                    continue
                if wanted and s not in watch_symbols:
                    continue
                updated = {**record, "enabled": wanted}
                if updated != record:
                    doc[s] = updated
                    diff.append({"key": s, "from": record, "to": updated})
            if diff:
                atomic_json.write_json(path, doc, lock=False)
            return {"ok": True, "diff": diff}
    if not isinstance(symbol, str):
        raise ValueError("需要 symbol 和 enable/disable/publish/clear")
    if action in ("enable", "publish") and symbol not in watch_symbols:
        raise ValueError("标的不在 Watchlist")
    with filelock.exclusive(path + ".lock"):
        doc = read()
        old = doc.get(symbol)
        if action == "clear":
            new = None
        elif action == "publish":
            playbook = payload.get("playbook")
            if not isinstance(playbook, dict):
                raise ValueError("缺少 playbook")
            if playbook.get("symbol", symbol) != symbol:
                raise ValueError("剧本标的必须和注册股票一致")
            new = {"enabled": bool(old and old.get("enabled")),
                   "playbook": _validate({**playbook, "symbol": symbol})}
        elif not old or not old.get("playbook"):
            if action == "enable":
                raise ValueError("该股票尚未登记剧本，请先发布剧本")
            new = None
        else:
            new = {**old, "enabled": action == "enable"}
        if old != new:
            if new is None:
                doc.pop(symbol, None)
            else:
                doc[symbol] = new
            atomic_json.write_json(path, doc, lock=False)
        return {"ok": True, "diff": [] if old == new else [{"key": symbol, "from": old, "to": new}]}


def prune(watch_symbols):
    """Watchlist 不再包含的票从注册表删除；不保留可恢复的关注记录。"""
    path = paths.trade_plans_path()
    watch = set(watch_symbols)
    with filelock.exclusive(path + ".lock"):
        old = read()
        new = {s: v for s, v in old.items() if s in watch and v.get("playbook")}
        if new != old:
            atomic_json.write_json(path, new, lock=False)
        return sorted(set(old) - set(new))


def project(playbook, price):
    """固定原剧本条件，全部 R 用同一个 L2 公式现算（计划 / 名义 / 剩余）。"""
    if not playbook:
        return None
    scenes = []
    for scene in playbook["scenes"]:
        entry = _level_price(scene, "entry")
        buffer = scene.get("stop_buffer")
        cost = buffer if buffer is not None else 0
        levels = []
        for level in scene.get("price_levels", []):
            item = {**level}
            if "target" in level.get("roles", []):
                item["planR"] = _rr(scene, level["price"], entry, buffer)
                item["nominalR"] = _rr(scene, level["price"], entry, 0)
                item["remainingR"] = _rr(scene, level["price"], price, cost)
                if level.get("high") is not None:
                    item["planRHigh"] = _rr(scene, level["high"], entry, buffer)
                    item["nominalRHigh"] = _rr(scene, level["high"], entry, 0)
                    item["remainingRHigh"] = _rr(scene, level["high"], price, cost)
            levels.append(item)
        scenes.append({**scene, "price_levels": levels})
    # 作者原文里"为什么选这些价位"的文字与结构标签随 view=plans 下发；出图用的大数组不下发。
    out = {"asOf": playbook["asOf"], "scenes": scenes}
    for key in REPORT_KEYS:
        if playbook.get(key) is not None:
            out[key] = playbook[key]
    return out
