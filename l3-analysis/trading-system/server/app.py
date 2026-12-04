"""HTTP 服务：只路由，不判断。

不做什么（红线）：
- 不 import indicators / scan 自己算 —— 一律走 read_model
- GET 不落盘、不写事件（架构 4.1 总则 2）
- 不在服务里拼 scan + derive + decide —— 那就是第三条链路

启（页面是 L3，在 trading-system/server/）：
    python3 l3-analysis/trading-system/server/app.py          # 127.0.0.1:8765
    PORT=9000 python3 l3-analysis/trading-system/server/app.py

写事件隔离（验收必须能写）：
    TRADING_STATE_DIR=/tmp/trading-test python3 l3-analysis/trading-system/server/app.py
    这样 events.jsonl 落在临时目录，真账本保持 0 字节。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# 页面是 L3：它渲染 L3 的判定。L2 在 l2-processing/。
_L2 = os.path.abspath(os.path.join(HERE, "..", "..", "..", "l2-processing"))
sys.path.insert(0, HERE)                     # server（read_model / store）
sys.path.insert(0, os.path.dirname(HERE))    # trading-system（L3：decide/executor）
sys.path.insert(0, _L2)                      # L2 根（scan / paths / indicators）
sys.path.insert(0, os.path.join(_L2, "trading"))  # L2 交易线（events / writer / money / concepts）

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

import constants   # noqa: E402
import decide      # noqa: E402
import events      # noqa: E402
import executor    # noqa: E402
import paths       # noqa: E402
import read_model  # noqa: E402
import scan        # noqa: E402
import timeutil    # noqa: E402
import writer      # noqa: E402

WEB = os.path.join(HERE, "web")

app = FastAPI(title="蓝黄梯子 · 读模型", version="0.1")
app.mount("/static", StaticFiles(directory=WEB), name="static")


@app.get("/")
def index():
    """单页应用。路由靠 query（`/?symbol=US.QQQ`），可直接收藏/分享。"""
    return FileResponse(os.path.join(WEB, "index.html"))


def _err(status, code, message, detail=None):
    return JSONResponse(
        {"error": {"code": code, "message": message, "detail": detail or {}}},
        status_code=status)


def _display_path(path):
    """项目内给相对路径；项目外（隔离目录）给绝对路径。

    用 relpath 硬套会打成 ../../../../../tmp/xxx —— 那种路径没人看得懂，
    而它恰恰是"账本到底写到哪了"这个最需要一眼看清的信息。
    """
    rel = os.path.relpath(path, paths.ROOT)
    return path if rel.startswith("..") else rel


@app.get("/api/health")
def health():
    """服务自检：确认账本在哪、是不是隔离的、有多少行。

    P4-d 之前真账本必须 0 字节。这个端点就是用来一眼看出来的。
    """
    path = events.EVENTS_PATH
    size = os.path.getsize(path) if os.path.exists(path) else 0
    return {
        "ok": True,
        "today": timeutil.today(),
        "eventsPath": _display_path(path),
        "eventsBytes": size,
        "stateIsolated": bool(os.environ.get("TRADING_STATE_DIR")),
        "g3Passed": read_model.g3_passed(),
        # 下面三样都由后端下发，前端不再自己写一份。
        # 前端硬编码 = 改配置要改 .js 并重启，那就不叫"配置"了。
        # 周期表：名字 + **实际覆盖数**（L1 探测）。前端据此把没数据的档置灰，
        # 而不是渲染一个点进去空的按钮。
        "levels": read_model.levels_view(),
        "defaultLevel": decide.default_level(),
        # 六条纪律的文案（判定逻辑还没实现，见 HANDOFF A-3）
        "discipline": decide.discipline_items(),
        # 展示词：action / position 的中文名
        "ui": decide.ui_text(),
    }


@app.get("/api/daily")
def api_daily(date: str = None):
    payload = read_model.daily(date)
    if "error" in payload:
        e = payload["error"]
        return _err(404, e["code"], e["message"], e.get("detail"))
    return payload


@app.get("/api/stock/{symbol}")
def api_stock(symbol: str, levels: str = "daily"):
    """任意标的都能打开；某周期没数据就 bars=[] + reason，不画假图。"""
    level = (levels or "daily").split(",")[0].strip()
    try:
        return read_model.stock(symbol, level)
    except KeyError:
        return _err(404, "unknown_symbol", "该标的没有 K 线文件，不在标的池",
                    {"symbol": symbol, "level": level})
    except ValueError as exc:
        return _err(422, "schema_invalid", str(exc),
                    {"levels": list(read_model.scan.LEVELS)})


@app.get("/api/anomalies")
def api_anomalies():
    """P4-a 只显示不处理：每条都带 resolved=false，没有"只看未解决"这个开关。

    参数收了不实现，比没有参数更糟——调用方会以为自己筛过了。
    等 P4-c 做 resolve 再把 resolved 加回来。
    """
    return {"anomalies": read_model.anomalies()}


# ---------------------------------------------------------------------------
# 写入口（Plan6 P6-a）：只做路由和请求校验，判断一律在 decide
# ---------------------------------------------------------------------------

# 本阶段只收这两个动作。review 不做（只写不读，写进黑洞）。
WRITE_TYPES = ("open", "watch_remove")


@app.post("/api/events")
async def api_events(request: Request):
    """写一条事件。**这是页面唯一的写入口，判断权仍然在 decide。**

    请求体只收 {type, symbol, level}（watch_remove 另收 reason）：
      - 收 `action` 而不收 `type` → 422（两个名字都收，前端永远猜不对该传哪个）
      - 带 `price` → 422（价由后端按"最新已收盘 Bar"填，否则账本多一个想记多少记多少的入口）

    ⚠️ 本端点只在 127.0.0.1 上安全。绑 0.0.0.0 前先看 Plan6 §六。
    """
    try:
        body = await request.json()
    except Exception:
        return _err(422, "schema_invalid", "请求体不是合法 JSON")
    if not isinstance(body, dict):
        return _err(422, "schema_invalid", "请求体必须是 JSON 对象")

    # ---- 字段名与后门 ----
    if "action" in body:
        return _err(422, "schema_invalid",
                    "字段名是 type，不是 action（action 是 Decision 的判定结果）",
                    {"got": "action", "want": "type"})
    if "price" in body:
        return _err(422, "schema_invalid",
                    "价由后端按该级别最新已收盘 Bar 填，请求体不接受 price")

    t = body.get("type")
    symbol = body.get("symbol")
    level = body.get("level")

    if t not in WRITE_TYPES:
        return _err(422, "schema_invalid",
                    "本阶段只收 %s" % " / ".join(WRITE_TYPES), {"got": t})
    if not symbol or not level:
        return _err(422, "schema_invalid", "symbol 和 level 必填")
    if level not in scan.LEVELS:
        return _err(422, "schema_invalid", "未知级别 %r" % level,
                    {"levels": list(scan.LEVELS)})

    # ---- 一次 build：Decision 和观察池都从这里拿 ----
    b = executor.build(level)
    today = b["today"]

    # ---- 判断一律问 L3（Plan7 P7-e）----
    # app.py 不许自己找 Decision、自己查池、自己决定"能不能开"。
    # 它只做：校验请求字段 → 调 verdict → 按结果写事件或回 422。
    b = executor.build(level)
    today = b["today"]

    verdict = (decide.open_verdict(b, symbol, level) if t == "open"
               else decide.remove_verdict(b, symbol, level))

    if not verdict["ok"]:
        return _err(422, verdict["code"], verdict["message"],
                    verdict.get("detail") or {})

    if verdict.get("deduped"):
        old = verdict["event"]
        out = {"ok": True, "appended": 0, "deduped": True,
               "eventId": old.get("eventId", "")}
        if t == "open":
            out.update({"tradeId": old.get("tradeId"), "price": old.get("price"),
                        "signalAt": old.get("signalAt"), "lagMin": old.get("lagMin")})
        else:
            out["reason"] = old.get("reason", "")
        return out

    # 写事件只有 executor.open_event 一个组装点；人机逐字段相同
    if t == "open":
        d = verdict["decision"]
        ev = executor.open_event(b, d, source="user")
        r = writer.append(ev)
        return {
            "ok": True, "appended": r["appended"], "deduped": r["deduped"],
            "eventId": r["eventId"], "tradeId": r["tradeId"],
            "price": ev["price"], "qty": ev["qty"], "fee": ev["fee"],
            "signalAt": ev["signalAt"], "lagMin": ev["lagMin"],
            "asOf": ev["asOf"],
        }

    # watch_remove
    reason = (body.get("reason") or "").strip()
    if not reason:
        return _err(422, "schema_invalid",
                    "人工移出必须填原因：三个月后只能靠这句话回忆为什么放弃")
    r = writer.append({
        "date": today, "type": "watch_remove",
        "symbol": symbol, "level": level,
        "reason": reason, "source": "user",
    })
    return {"ok": True, "appended": r["appended"], "deduped": r["deduped"],
            "eventId": r["eventId"], "symbol": symbol, "level": level,
            "reason": reason}


def main():
    import uvicorn
    port = int(os.environ.get("PORT", "8765"))
    print("=" * 60)
    print("蓝黄梯子 · 读模型  http://127.0.0.1:%d" % port)
    print("  事件流  %s（%d 字节）"
          % (os.path.relpath(events.EVENTS_PATH, paths.ROOT),
             os.path.getsize(events.EVENTS_PATH)
             if os.path.exists(events.EVENTS_PATH) else 0))
    print("  隔离    %s"
          % ("TRADING_STATE_DIR=" + os.environ["TRADING_STATE_DIR"]
             if os.environ.get("TRADING_STATE_DIR") else "否（写真账本）"))
    print("=" * 60)
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
