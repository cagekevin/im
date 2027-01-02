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


def _items(obj, key):
    values = obj.get(key, [])
    if not isinstance(values, list) or any(not isinstance(x, dict) for x in values):
        raise ValueError(key + " 必须是对象数组")
    return values


def _rr(scene, target_price, entry, buffer):
    stop = (scene.get("stop") or {}).get("price")
    direction = scene["dir"]
    if not entry or not stop or direction == "watch" or buffer is None:
        return None
    result = plan_rr(entry, stop, target_price, direction=direction, stop_buffer=buffer)
    return result["rr"] if result else None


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
        for zone in _items(scene, "observation"):
            low = _number(zone.get("low"), "观察区 low")
            high = _number(zone.get("high"), "观察区 high")
            if high < low:
                raise ValueError("观察区高低颠倒")
        if scene.get("entry") is not None:
            _number(scene["entry"], "参考入场")
        if scene.get("stop") is not None:
            if not isinstance(scene["stop"], dict):
                raise ValueError("stop 必须为对象")
            _number(scene["stop"].get("price"), "失效位")
        if "stop_buffer" in scene:
            _number(scene["stop_buffer"], "止损缓冲", False)
        for line in [*_items(scene, "targets"), *_items(scene, "chart_levels")]:
            price = _number(line.get("price"), "目标/结构线")
            if line.get("high") is not None and _number(line["high"], "目标上沿") < price:
                raise ValueError("目标区间高低颠倒")
            if not isinstance(line.get("label"), str) or not line["label"].strip():
                raise ValueError("价格线缺少 label")
        # 原计划固定值在发布时生成；盘中只代入实时价格算剩余 R。
        for target in scene.get("targets", []):
            target["planR"] = _rr(scene, target["price"], scene.get("entry"), scene.get("stop_buffer"))
            target["nominalR"] = _rr(scene, target["price"], scene.get("entry"), 0)
            if target.get("high") is not None:
                target["planRHigh"] = _rr(scene, target["high"], scene.get("entry"), scene.get("stop_buffer"))
                target["nominalRHigh"] = _rr(scene, target["high"], scene.get("entry"), 0)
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
            if not isinstance(playbook, dict) or playbook.get("symbol", symbol) != symbol:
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
    """固定原剧本条件，只有当前价格代入同一 L2 R 公式。"""
    if not playbook:
        return None
    scenes = []
    for scene in playbook["scenes"]:
        targets = []
        buffer = scene.get("stop_buffer")
        for target in scene.get("targets", []):
            cost = buffer if buffer is not None else 0
            projected = {**target, "remainingR": _rr(scene, target["price"], price, cost)}
            if target.get("high") is not None:
                projected["remainingRHigh"] = _rr(scene, target["high"], price, cost)
            targets.append(projected)
        scenes.append({**scene, "targets": targets})
    # 原报告元数据仅供作者和离线出图；图表 view 不传整份历史仪表盘。
    return {"asOf": playbook["asOf"], "scenes": scenes}
