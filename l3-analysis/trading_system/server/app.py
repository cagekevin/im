"""HTTP 服务：只路由，不判断。

不做什么（红线）：
- 不 import indicators / scan 自己算 —— 一律走 read_model
- GET 不落盘、不写事件（架构 4.1 总则 2）
- 不在服务里拼 scan + derive + decide —— 那就是第三条链路

启（页面是 L3，在 trading_system/server/）：
    python3 l3-analysis/trading_system/server/app.py          # 127.0.0.1:8765
    PORT=9000 python3 l3-analysis/trading_system/server/app.py

写事件隔离（验收必须能写）：
    TRADING_STATE_DIR=/tmp/trading-test python3 l3-analysis/trading_system/server/app.py
    这样 events.jsonl 落在临时目录，真账本保持 0 字节。
"""
import os
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))   # server/：web 静态资源在这
# 直接 `python app.py` 时 sys.path[0] 是 server/，找不到上一级的 _boot_trading。
# 只加这一行（父目录），加完立刻交给 _boot_trading——路径规则仍只有一处。
sys.path.insert(0, os.path.dirname(HERE))
import _boot_trading  # noqa: E402,F401  sys.path 只在这里设一次

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

import alert_service  # noqa: E402
import atomic_json    # noqa: E402
import data_ctx    # noqa: E402
import decide      # noqa: E402
import events      # noqa: E402
import executor    # noqa: E402
import paths_l3 as paths  # noqa: E402
import read_model  # noqa: E402
import scheduler   # noqa: E402
import settings    # noqa: E402
import store       # noqa: E402
import scan        # noqa: E402
import l2_in       # noqa: E402
import periods as periods_mod  # noqa: E402
import snapshot_page  # noqa: E402
import timeutil    # noqa: E402
import writer      # noqa: E402

WEB = os.path.join(HERE, "web")

# 默认抓哪些周期：**从周期表派生，不抄一份**。
# 抄一份的下场是：加了一个新周期，这里不会跟着变，那个周期就永远没人抓、
# 事实表里永远没有它的行，而系统不会报错。
# 六个周期一视同仁，不再排除 weekly——周线由 L1 用 ktype:3 直接抓，
# 排除它等于让 weekly 永远停在旧数据上，且删一次就再也回不来。
DEFAULT_FETCH = tuple(scan.LEVELS)

app = FastAPI(title="蓝黄梯子 · 读模型", version="0.1")
app.mount("/static", StaticFiles(directory=WEB), name="static")


@app.middleware("http")
async def _no_cache_ui(request, call_next):
    """UI 壳（index.html）与 /static/ 资源每次都协商缓存。

    不加这一条时浏览器会按 Last-Modified 做启发式缓存：改了 JS/HTML 后刷新，
    可能出现新 app.js 配旧 chart.js / 旧 index.html 的混搭（指标注册表为空、
    图上什么都不画）。no-cache 允许缓存但每次回源校验 ETag，不会新旧混搭。
    """
    resp = await call_next(request)
    path = request.url.path
    if path == "/" or path.startswith("/static/"):
        resp.headers["Cache-Control"] = "no-cache"
    return resp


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
    rel = paths.rel(path)
    return path if rel.startswith("..") else rel


@app.get("/api/health")
def health():
    """服务自检：确认账本在哪、是不是隔离的、有多少行。

    P4-d 之前真账本必须 0 字节。这个端点就是用来一眼看出来的。
    """
    path = events.EVENTS_PATH
    size = os.path.getsize(path) if os.path.exists(path) else 0
    payload = read_model.health_payload()
    return {
        # 诊断字段只出现在 live，不写进可分享的快照。
        "ok": True,
        "today": timeutil.today(),
        "eventsPath": _display_path(path),
        "eventsBytes": size,
        "stateIsolated": bool(os.environ.get("TRADING_STATE_DIR")),
        # 前端公共字段只有 health_payload() 一处来源。
        **payload,
    }


@app.get("/api/scheduler")
def api_scheduler():
    """定时开关的当前状态（右上角播放/暂停读它）。

    为什么单独一个端点、不塞进 `/api/overview`：
    开关属于**全局运行时状态**，不属于某一天的视图；而且切换后要立刻回读，
    混进日视图会让"切开关"看起来像"换了一天"。
    """
    return scheduler.status()


@app.post("/api/scheduler")
async def api_scheduler_set(request: Request):
    """改定时开关。**只有人能改**，tick 只读。

    这是唯一一个不产生事件的写入口：它写的不是判断结果，是"要不要自动跑"。
    前端必须显式传 bool——`{"enabled": "false"}` 这种要拒绝，不许猜。
    """
    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict) or not isinstance(body.get("enabled"), bool):
        return _err(422, "bad_body", '需要 {"enabled": true} 或 {"enabled": false}')
    return scheduler.set_enabled(body["enabled"])


@app.get("/api/alerts")
def api_alerts():
    """告警总开关当前状态（页面读它）。和 /api/scheduler 同形状。"""
    return alert_service.status()


@app.post("/api/alerts")
async def api_alerts_set(request: Request):
    """切告警总开关。只接受 bool——"false" 字符串不许当成开。"""
    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict) or not isinstance(body.get("enabled"), bool):
        return _err(422, "bad_body", '需要 {"enabled": true} 或 {"enabled": false}')
    return alert_service.set_enabled(body["enabled"])


@app.get("/api/settings")
def api_settings():
    """设置屏：一次出齐（不 build、不读事实表）。"""
    return settings.read()


@app.post("/api/settings")
async def api_settings_write(request: Request):
    """写一块设置。一次提交一块，返回 diff。

    校验规则全在 `settings.write()` 里（**只有一份**），这里不判断参数合不合法，
    只把 `ValueError` 翻成 422 —— 和 `/api/scheduler` 的错误形状一致。
    """
    try:
        body = await request.json()
    except Exception:
        body = None
    if not isinstance(body, dict):
        return _err(400, "bad_json", "请求体必须是 JSON 对象")
    try:
        return settings.write(body.get("section"), body.get("payload") or {})
    except ValueError as exc:
        return _err(422, "bad_config", str(exc))


@app.get("/api/log")
def api_log(name: str = "tick", lines: int = 200):
    """看日志尾巴。**只读白名单里的两个文件。**

    为什么要有它：定时"跑没跑"在页面上和"没信号"长得一样。
    日志里每次真的跑一轮都有一行（带时刻），点一下就能对上。
    这也替代了"再存一份上次运行结果"——同一件事不存两份。
    """
    try:
        path = paths.log_path(name)
    except ValueError as exc:
        return _err(404, "unknown_log", str(exc))

    if not os.path.exists(path):
        return {"name": name, "missing": True, "lines": []}

    n = max(1, min(int(lines or 200), 2000))
    # 文件可能很大（server.log 会滚动累积），从尾巴倒着读到够 n 行为止。
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            block = 8192
            data = b""
            while size > 0 and data.count(b"\n") <= n:
                step = min(block, size)
                size -= step
                f.seek(size)
                data = f.read(step) + data
    except OSError as exc:
        return _err(500, "log_unreadable", str(exc))

    text = data.decode("utf-8", "replace").splitlines()
    return {"name": name, "missing": False, "path": _display_path(path),
            "lines": text[-n:]}


@app.get("/api/stock/{symbol}")
def api_stock(symbol: str, levels: str = "daily", factsCard: bool = False):
    """任意标的都能打开；多周期一次给全（共用 ctx），不再按周期拆分请求。

    参数要么全用、要么报错：`levels=daily,30m,4h` 全拿；含未知周期 → 422，
    不再静默只取第一个（那会让调用方以为拿到了全部）。

    `factsCard=1` 只在点「复制缠论数据」时带：纯事实卡片要逐根回放 ~3~7 s，
    默认不算，避免拖慢每次打开个股页。
    """
    raw = (levels or "daily").split(",")
    lv_list = [x.strip() for x in raw if x.strip()]
    if not lv_list:
        return _err(422, "bad_levels", "levels 至少给一个周期",
                    {"levels": list(read_model.scan.LEVELS)})
    bad = [x for x in lv_list if x not in read_model.scan.LEVELS]
    if bad:
        return _err(422, "bad_levels", "未知周期：" + ", ".join(bad),
                    {"levels": list(read_model.scan.LEVELS)})
    try:
        return read_model.stock_page(symbol, lv_list,
                                     with_facts_card=bool(factsCard))
    except KeyError:
        return _err(404, "unknown_symbol", "该标的没有 K 线文件，不在标的池",
                    {"symbol": symbol})
    except ValueError as exc:
        return _err(422, "schema_invalid", str(exc),
                    {"levels": list(read_model.scan.LEVELS)})


@app.get("/api/overview")
def api_overview(date: str = None, concept: str = None, sub: str = None,
                 anomalies: bool = False):
    """**一屏一次请求**：观察台 + 某个概念详情，共用一轮 build。

    前端概念页原来发两个请求（`Promise.all`），服务端就把同一轮算了两遍。
    这里一次出两块——"一次页面加载只 build 一次"靠**接口形状**保证，不靠缓存。
    """
    try:
        return read_model.overview(date, concept, sub, anomalies)
    except KeyError:
        return _err(404, "unknown_concept", "清单里没有这个概念（或该子类为空）",
                    {"concept": concept, "sub": sub})


@app.get("/api/scanner")
def api_scanner_get(preset: str = None, sortBy: str = None, sortOrder: str = "desc",
                    level: str = "daily"):
    """筛选器 GET：预设快速查询（一屏一 ctx）。自定义条件走 POST。level=本地列周期。"""
    try:
        ctx = data_ctx.RoundContext()
        return read_model.scanner_payload(ctx, preset_id=preset,
                                          sort_by=sortBy, sort_order=sortOrder,
                                          level=level)
    except Exception as exc:                       # noqa: BLE001
        return _err(400, "scanner_failed", str(exc))


@app.post("/api/scanner")
async def api_scanner_post(request: Request):
    """筛选器 POST：预设 + 用户自定义表达式（required/groups）。

    body: {"presetId": "vcp"|null, "expression": {...},
           "filters": {...}, "groups": [...], "groupJoin": "any"|"all",
           "sortBy": ..., "sortOrder": ...}
    expression 是前端 canonical expression（对方 shape），给了就整份替换
    presetId/filters/groups 的筛选语义；filters/groups 为旧入口兼容。
    """
    try:
        body = await request.json()
    except Exception:
        body = {}
    try:
        ctx = data_ctx.RoundContext()
        return read_model.scanner_payload(
            ctx,
            preset_id=body.get("presetId"),
            expression=body.get("expression"),
            filters=body.get("filters"),
            groups=body.get("groups"),
            group_join=body.get("groupJoin") or "any",
            sort_by=body.get("sortBy"),
            sort_order=body.get("sortOrder") or "desc",
            level=body.get("level") or "daily",
        )
    except Exception as exc:                       # noqa: BLE001
        return _err(400, "scanner_failed", str(exc))


@app.get("/api/sidebar-list")
def api_sidebar_list(screen: str = "", period: str = "all"):
    """详情页左侧可筛列表：一级缠论胶囊 + 二级周期（all=任一周期命中）。

    判据归 chanlun_screen.hit_levels，列表投影归 read_model.brief()，一屏一 ctx。
    """
    try:
        ctx = data_ctx.RoundContext()
        return read_model.sidebar_list(ctx, screen=screen, period=period)
    except Exception as exc:                       # noqa: BLE001
        return _err(400, "sidebar_list_failed", str(exc))


# ---------------------------------------------------------------------------
# 静态快照：单文件 HTML，收盘后生成，手机断网也能开（PRD 3.5）
# ---------------------------------------------------------------------------

@app.post("/api/snapshot")
async def api_snapshot(request: Request):
    """生成某天的静态快照页。默认今天；历史日已存在就跳过（不覆盖）。

    请求体（可选）：{"date": "2026-12-05"}
    返回：{ok, date, path, url, kb, skipped, reason}
    """
    try:
        body = await request.json()
    except Exception:
        body = {}
    date = (body.get("date") or "").strip() or None
    info = snapshot_page.generate(date)
    target = info["date"]
    return {
        "ok": not info["skipped"],
        "date": target,
        "path": paths.rel(info["path"]) if info["path"] else None,
        "url": "/snapshots/" + target + ".html" if info["path"] else None,
        "kb": info["kb"],
        "skipped": info["skipped"],
        "reason": info["reason"],
    }


@app.get("/snapshots/index.html")
def snapshot_index_page():
    """快照索引页：一行一天，扫一眼看趋势。"""
    return FileResponse(paths.snapshot_index())


@app.get("/snapshots/{date}.html")
def snapshot_html(date: str):
    """某天的单文件快照。只接受 YYYY-MM-DD，防目录穿越。"""
    if len(date) != 10 or date[4] != "-" or date[7] != "-":
        return _err(422, "bad_date", "日期格式应为 YYYY-MM-DD")
    path = paths.snapshot_page(date)
    if not os.path.exists(path):
        return _err(404, "not_found", "该日期还没有快照")
    return FileResponse(path)


# ---------------------------------------------------------------------------
# 写入口（Plan6 P6-a）：只做路由和请求校验，判断一律在 decide
# ---------------------------------------------------------------------------

# 本阶段只收这两个动作。review 不做（只写不读，写进黑洞）。
WRITE_TYPES = ("open", "watch_remove")


@app.post("/api/run")
async def api_run(request: Request):
    """**手动跑一轮账本**（前端「更新数据」按钮）。

    这就是定时任务要干的事，只是由人按按钮触发。

    为什么放在服务里而不是前端自己调：
    拉数据要凭据（REST 签名）、跑 L2 要几十秒、写事件要加锁。
    前端只能发一条命令，等结果。

    请求体：
        {"write": true, "levels": ["daily","30m","weekly"]}   # 可选
    返回：
        {"ok": true, "log": "...", "written": {...}, "elapsed": 12.3}

    **幂等由 writer 保证**：同一个 CD 跑两次不会写两条 watch_add。
    所以按几次按钮都不会造出假交易。
    """
    import asyncio
    import io
    import contextlib
    import time

    try:
        body = await request.json()
    except Exception:
        body = {}
    write = bool(body.get("write", True))
    level = body.get("level") or "all"

    def _do():
        buf = io.StringIO()
        t0 = time.time()
        with contextlib.redirect_stdout(buf):
            # 「执行扫描」= 补表 + 判定 + 写账本，**不抓数**。
            # 抓数是「同步行情」按钮的事（/api/fetch）。两件事混在一起，
            # 一次点击就要等 84 只 × 6 周期的网络请求。
            #
            # run(write=True) 返回 commit 的写入统计（dict），dry-run 返回退出码；
            # 两种约定归一：只有 1（没有可判定的标的）算失败。
            rc = executor.run(level, write=write)
            r = {"ok": rc != 1}
        return r, buf.getvalue(), round(time.time() - t0, 1)

    # executor.run 是同步的（读文件 + 算 + 写），丢到线程里，
    # 否则会卡住整个事件循环，页面其他请求全部排队。
    r, log, elapsed = await asyncio.to_thread(_do)
    # 事实表的解析缓存要清掉（判断结果不缓存——每个请求现算一轮，
    # 所以"页面还是旧的"这件事从结构上不会发生）。
    store.clear_cache()

    return {"ok": r.get("ok", True), "log": log, "elapsed": elapsed,
            "write": write, "level": level}


# ---------------------------------------------------------------------------
# 抓数据（kline.mjs）—— 后台任务 + 轮询
#
# 为什么必须做成后台任务（2026-12-05）：
# 84 只 × 6 个周期 = 504 次请求，每次间隔 700ms，**十几分钟**。
# 同步等待会让 HTTP 超时、浏览器断开、页面卡死。
# 而关掉页面任务就没了——所以任务状态必须存在**服务端**，不存前端。
#
# 为什么前端不能自己抓：
# REST 要 Ed25519 签名，私钥在仓库根 .env 指定的 PEM（已 gitignore），放前端等于公开。
# ---------------------------------------------------------------------------

_RUN_JOBS = {}       # {jobId: {"status": ..., "log": [...], "started": ts}}
_JOB_LOCK = threading.Lock()


def _new_job(kind):
    import time as _t
    jid = "%s-%d" % (kind, int(_t.time() * 1000))
    with _JOB_LOCK:
        # 只留最近 20 个任务，避免内存无限涨
        if len(_RUN_JOBS) > 20:
            for k in sorted(_RUN_JOBS, key=lambda x: _RUN_JOBS[x]["started"])[:10]:
                _RUN_JOBS.pop(k, None)
        _RUN_JOBS[jid] = {"status": "running", "log": [], "started": _t.time(),
                          "kind": kind, "progress": {"done": 0, "total": 0}}
    return jid


def _job_log(jid, line):
    with _JOB_LOCK:
        j = _RUN_JOBS.get(jid)
        if j is not None:
            j["log"].append(line)
            if len(j["log"]) > 400:
                del j["log"][:200]


def _job_done(jid, status, summary=""):
    import time as _t
    with _JOB_LOCK:
        j = _RUN_JOBS.get(jid)
        if j is not None:
            j["status"] = status
            j["summary"] = summary
            j["elapsed"] = round(_t.time() - j["started"], 1)


def _watchlist_symbols():
    """交易清单里的全部成员（去重）。抓数据抓的就是这些。

    去重逻辑的 owner 是 `concepts.all_members()`，这里只拿结果。
    """
    return data_ctx.RoundContext().watch_symbols


def _run_kline(periods, jid, symbols=None, make_ready=False):
    """真的去跑 kline.mjs。跑在后台线程里，日志写进 job。

    `symbols` 可选：给了就只抓这几只（加成员后的自动抓数走这条），
    不给就抓交易清单全部成员。两种都是"抓清单成员"，L1 仍然只认清单文件。

    `make_ready`（「补拉异常数据」专用）：抓完 K 线后把这批票该有的下游
    一次补齐——单票补事实表 + RS 投影，让个股页/复制缠论数据立刻有完整数据。
    """
    import json as _json
    import subprocess
    import tempfile

    syms = list(symbols) if symbols else _watchlist_symbols()
    if not syms:
        _job_done(jid, "failed", "交易清单是空的，没有可抓的标的")
        return

    # 每个周期一份清单。
    #
    # **默认周期抓全部成员；追加周期只抓声明了它的收藏票。**
    # 这是"大多数按默认秩序，少数按我的秩序"的落点：
    # 15m 只给收藏的票，不给全清单——否则加一个短周期就是全市场翻倍请求。
    #
    # **"谁该抓哪个周期"在这里一次算完**，L1 收到什么抓什么、不做判断。
    extra = read_model.starred_extra_periods()
    # 只把**不在默认集里**的周期当追加。用户在 extraPeriods 里写了默认周期
    # （如 ["30m"]）是冗余，不能因此把 30m 变成"只抓收藏的票"。
    extra_periods = {p for ps in extra.values() for p in ps if p not in scan.LEVELS}
    lists = {}
    for p in periods:
        if p in extra_periods:
            # 追加周期：只抓收藏里声明了它的票，且必须在交易清单内
            codes = [c for c in syms if p in extra.get(c, ())]
        else:
            # 默认周期：全部成员
            codes = list(syms)
        lists[p] = codes

    # 清单文件：从交易清单现生成，**不落库**（它是 L3 意图的一次性投影）。
    # 用临时文件，跑完就删——留一份静态清单在仓库里必然和 watchlist.json 分叉。
    tmpdir = tempfile.mkdtemp(prefix="kline-list-")
    list_paths = {}
    for p, codes in lists.items():
        path = os.path.join(tmpdir, "list-%s.json" % p)
        with open(path, "w", encoding="utf-8") as f:
            _json.dump({"symbols": [{"code": s} for s in codes]}, f)
        list_paths[p] = path

    # 路径从 L1 的 owner 取（`l2_in.adapter_dir` → `l1_out.adapter_dir`），
    # 不在这里拼 'l1-base/futu-rest'——那是 L1 的目录结构，L3 不该知道。
    import l2_in
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
    script = os.path.join(l2_in.adapter_dir("futu-rest"), "kline.mjs")

    with _JOB_LOCK:
        if jid in _RUN_JOBS:
            _RUN_JOBS[jid]["progress"]["total"] = sum(len(c) for c in lists.values())

    try:
        for period in periods:
            _job_log(jid, "=== %s ===" % period)
            n = len(lists[period])
            if n != len(syms):
                _job_log(jid, "   （%d 只，其中 %d 只是收藏追加的）"
                         % (n, n - len(syms)))
            # 所有周期同一个命令行：不给任何周期单独设定。
            # 窗口参数（--years/--months）不在这里分叉——L1 的 periods.mjs
            # 已经按周期声明了自己的窗口，L3 再按周期名挑一次，就成了两处判断。
            cmd = ["node", script, "--list", list_paths[period], "--period", period]
            proc = subprocess.Popen(
                cmd, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", bufsize=1)
            for line in proc.stdout:
                line = line.rstrip()
                if not line:
                    continue
                _job_log(jid, line)
                # 进度：从 "[ 12/86]" 里抠
                if line.startswith("[") and "/" in line[:12]:
                    try:
                        done = int(line[1:line.index("/")].strip())
                        with _JOB_LOCK:
                            if jid in _RUN_JOBS:
                                # 每个周期的标的数可能不同（收藏追加），
                                # 用前面各周期的实际数量累加，不用 index×总数。
                                base = sum(len(lists[x]) for x in periods[:periods.index(period)])
                                _RUN_JOBS[jid]["progress"]["done"] = base + done
                    except (ValueError, IndexError):
                        pass
            proc.wait()
            if proc.returncode != 0:
                _job_log(jid, "!! %s 失败，退出码 %d" % (period, proc.returncode))
        # 抓完 K 线就清掉事实表的解析缓存，下一次读一定重新解析。
        store.clear_cache()
        if make_ready:
            # 一只新票该有的下游一次补齐：只补这批票的事实表 + 按当前清单重投影 RS。
            # 事实表支持单票（executor.fill_facts 的 symbols）；RS 投影走唯一入口
            # download_rs_history.py --rebuild（零流量、按清单全量，不按票拆）。
            import data_ctx
            _job_log(jid, "=== 补事实表（%d 只） ===" % len(syms))
            executor.fill_facts(data_ctx.RoundContext(), symbols=syms)
            _job_log(jid, "=== RS 投影（--rebuild） ===")
            rs_hist = os.path.join(root, "agents", "scripts", "download_rs_history.py")
            proc = subprocess.Popen(
                [sys.executable, rs_hist, "--rebuild"], cwd=root,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", bufsize=1)
            for line in proc.stdout:
                line = line.rstrip()
                if line:
                    _job_log(jid, line)
            proc.wait()
            if proc.returncode != 0:
                _job_log(jid, "!! RS 投影失败，退出码 %d" % proc.returncode)
            store.clear_cache()
        _job_done(jid, "done", "抓完了 %d 个周期 × %d 只（收藏追加 %d 只次）%s"
                  % (len(periods), len(syms),
                     sum(len(c) for c in lists.values()) - len(syms) * len(periods),
                     "，并补齐事实表与 RS 投影" if make_ready else ""))
    except Exception as exc:                      # noqa: BLE001
        _job_log(jid, "!! 异常：%s" % exc)
        _job_done(jid, "failed", str(exc))
    finally:
        try:
            import shutil
            shutil.rmtree(tmpdir, ignore_errors=True)
        except OSError:
            pass


def _external_symbols():
    """外部数据的抓取范围 = 清单 ∪ 持仓（与扫描范围同义）。

    持仓票即使被移出清单，详情页也要有 RS 圆圈，所以不能只抓清单。
    """
    ctx = data_ctx.RoundContext()
    syms = list(ctx.watch_symbols)
    seen = set(syms)
    for p in ctx.state["positions"]:
        s = p.get("symbol")
        if s and s not in seen:
            seen.add(s)
            syms.append(s)
    return syms


def _run_external(jid, symbols):
    """后台跑三类外部数据：大盘健康/宽度 + RS 原始 + RS 投影。

    **独立 job，不碰 tick 锁。** 外部依赖 5–15 秒；挂在 tick 锁里会让页面按钮
    在这段时间全返回 busy。失败不碰账本、不影响下一次点击，只把异常写进任务日志。
    三段串行、已成功的产物保留：一段失败即停（后续段依赖前段的产物），
    不回滚已成功的段，与 adapter 两产物独立同性质。
    """
    import subprocess

    root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
    adapter = os.path.join(l2_in.adapter_dir("stock-screener"), "adapter.py")
    rs_hist = os.path.join(root, "agents", "scripts", "download_rs_history.py")

    def run(cmd, progress_total=None):
        """跑一段子进程：stdout → _job_log；返回退出码。

        进度只有两种形态：adapter 的 "[ x/y]"（chunk），RS 的 "[rs-history]/[rebuild]"
        按文件计数。两种输出形态不同，不强行套同一个解析（那是调用方重复实现）。
        """
        proc = subprocess.Popen(
            cmd, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", bufsize=1)
        done = 0
        for line in proc.stdout:
            line = line.rstrip()
            if not line:
                continue
            _job_log(jid, line)
            if line.startswith("[") and "/" in line[:12]:        # adapter chunk 进度
                try:
                    d = int(line[1:line.index("/")].strip())
                    tail = line[line.index("/") + 1:]
                    t = int(tail[:tail.index("]")].strip())
                    with _JOB_LOCK:
                        if jid in _RUN_JOBS:
                            _RUN_JOBS[jid]["progress"] = {"done": d, "total": t}
                except (ValueError, IndexError):
                    pass
            elif progress_total and (line.startswith("[rs-history] ")
                                     or line.startswith("[rebuild] ")):
                done += 1
                with _JOB_LOCK:
                    if jid in _RUN_JOBS:
                        _RUN_JOBS[jid]["progress"] = {"done": done,
                                                       "total": progress_total}
        proc.wait()
        return proc.returncode

    try:
        steps = [
            ("大盘健康/宽度", [sys.executable, adapter, "--symbols", ",".join(symbols)], None),
            ("RS 原始下载", [sys.executable, rs_hist, "--days", "5"], 5),
            ("RS 投影", [sys.executable, rs_hist, "--rebuild"], None),
        ]
        for label, cmd, total in steps:
            _job_log(jid, "=== %s ===" % label)
            rc = run(cmd, total)
            if rc != 0:
                _job_done(jid, "failed", "%s 退出码 %d" % (label, rc))
                return
        _job_done(jid, "done", "已同步大盘健康/宽度 + RS（近 5 个交易日）")
    except Exception as exc:                      # noqa: BLE001
        _job_log(jid, "!! 异常：%s" % exc)
        _job_done(jid, "failed", str(exc))


# ---------------------------------------------------------------------------
# OpenD 盘中 live：纯内存，不落盘。判定/账本不碰（build 后再注入 ctx）。
# ---------------------------------------------------------------------------
import json as _json  # noqa: E402
import subprocess as _subprocess  # noqa: E402
import tempfile as _tempfile  # noqa: E402
import dataclasses as _dc  # noqa: E402

import live_state  # noqa: E402  K 线 LiveFact 内存 store（PLAN-13 告警用，本 Plan 不写）
import quote_state  # noqa: E402  全标的实时快照 store（页面显示用，PLAN-20）

_opend_timer = None
_opend_lock = threading.Lock()
OPEND_INTERVAL = 60  # 秒，写死（用户口径：不做多档频率）


def _poll_periods():
    """轮询周期 = 设置页 ∪ 收藏票 extraPeriods（唯一入口，收口项 6）。"""
    import opend_config
    return list(dict.fromkeys(
        opend_config.read()["periods"]
        + [p for ps in read_model.starred_extra_periods().values() for p in ps]))


def _to_internal_bars(live_bars, level):
    """adapter 的 L1 富 JSON bars → L2 内部形状（有 ts），复用 bar_as_of，不做第二套转换。"""
    import bars as bars_mod
    out = []
    for b in live_bars:
        ts = bars_mod.bar_as_of(b, level)
        if ts is None:
            continue
        out.append({"ts": ts, "open": b.get("open"), "high": b.get("high"),
                    "low": b.get("low"), "close": b.get("close")})
    return out


def _market_closed_reason():
    """盘外返回原因，盘内返回 None。周末 + 美东时段外。now_iso() 是美东时刻。"""
    import datetime as _dt
    if _dt.datetime.now(timeutil.et_tz()).weekday() >= 5:
        return "weekend"
    now_hm = timeutil.now_iso()[11:16]
    open_hm = "%02d:%02d" % (periods_mod.US_EQUITY_OPEN_MIN // 60,
                             periods_mod.US_EQUITY_OPEN_MIN % 60)
    close_hm = "%02d:%02d" % (periods_mod.US_EQUITY_CLOSE_MIN // 60,
                              periods_mod.US_EQUITY_CLOSE_MIN % 60)
    if now_hm < open_hm or now_hm > close_hm:
        return "off_hours"
    return None


def _opend_symbols():
    """快照标的 = 清单 ∪ 持仓。**一个 ctx 同时取两样**（别用 _watchlist_symbols，
    它内部会再 new 一个 ctx，等于一轮读两遍）。"""
    ctx = data_ctx.RoundContext()
    syms = list(ctx.watch_symbols)
    for p in ctx.state["positions"]:
        if p["symbol"] not in syms:
            syms.append(p["symbol"])
    return syms


def _opend_quotes_tick():
    """全标的快照一轮。失败只记日志；拉到才换，一只都没解析出来就保留上一轮。"""
    try:
        syms = _opend_symbols()
        if not syms:
            return
        tmpdir = _tempfile.mkdtemp(prefix="opend-quote-")
        try:
            lpath = os.path.join(tmpdir, "list.json")
            with open(lpath, "w", encoding="utf-8") as f:
                _json.dump({"symbols": [{"code": c} for c in syms]}, f)
            script = os.path.join(l2_in.adapter_dir("futu-opend"), "adapter.py")
            cmd = ["uv", "run", "--with", "futu-api", "python", script,
                   "--mode", "quote", "--list", lpath]
            proc = _subprocess.run(cmd, capture_output=True, text=True,
                                   cwd=os.path.dirname(os.path.dirname(os.path.dirname(HERE))),
                                   timeout=120)
            if proc.returncode != 0:
                _log_opend("快照 adapter 失败: " + proc.stderr[-300:])
                return
            nxt = {}
            for line in proc.stdout.splitlines():
                if not line.strip():
                    continue
                try:
                    rec = _json.loads(line)
                except ValueError:
                    continue
                sym = rec.get("symbol")
                if sym not in syms or rec.get("price") is None:
                    continue
                nxt[sym] = rec
            if nxt:
                quote_state.set_snapshot(nxt)
        finally:
            try:
                import shutil
                shutil.rmtree(tmpdir, ignore_errors=True)
            except OSError:
                pass
    except Exception as e:
        _log_opend("快照轮询异常: %s" % e)


def _opend_tick():
    """一轮：快照 + K 线。K 线结果写进 live_state，供 PLAN-13 告警求值。"""
    if _market_closed_reason():
        return
    _opend_quotes_tick()
    _opend_kline_tick()


def _opend_kline_tick():
    """（PLAN-13 用）一轮：抓所有 (票,周期) K 线，算 LiveFact 进 live_state。
    本 Plan 不调用——页面已改吃快照，live_state 没有消费者。"""
    try:
        codes = read_model.starred_opend()
        periods = _poll_periods()

        # **先按当前收藏/周期裁剪 live，再判盘外**。
        # 取消收藏就得让那票的盘中价立刻消失，不管现在是不是盘中——
        # 否则盘后/周末取消收藏，旧 live 会残留到下一个交易日开盘。
        nxt = {(sym, lv): v for (sym, lv), v in live_state.snapshot().items()
               if sym in codes and lv in periods}
        live_state.set_snapshot(nxt)
        if not codes or not periods:
            return

        # 盘外不抓新数据：与外壳共用同一闸门，不在两处各写一套钟点判断。
        if _market_closed_reason():
            return

        tmpdir = _tempfile.mkdtemp(prefix="opend-list-")
        try:
            lpath = os.path.join(tmpdir, "list.json")
            with open(lpath, "w", encoding="utf-8") as f:
                _json.dump({"symbols": [{"code": c} for c in codes]}, f)
            script = os.path.join(l2_in.adapter_dir("futu-opend"), "adapter.py")
            cmd = ["uv", "run", "--with", "futu-api", "python", script,
                   "--list", lpath, "--periods", ",".join(periods)]
            proc = _subprocess.run(cmd, capture_output=True, text=True,
                                   cwd=os.path.dirname(os.path.dirname(os.path.dirname(HERE))),
                                   timeout=120)
            if proc.returncode != 0:
                _log_opend("adapter 失败: " + proc.stderr[-300:])
                return

            # `nxt` 已在闸门之前按当前收藏/周期裁剪过，这里直接往里写新数据。
            for line in proc.stdout.splitlines():
                if not line.strip():
                    continue
                try:
                    rec = _json.loads(line)
                except ValueError:
                    continue
                sym, lv = rec.get("symbol"), rec.get("period")
                if sym not in codes or lv not in periods:
                    continue
                cur = dict(nxt.get((sym, lv), {}))
                raw_bars = dict(cur.get("raw") or {})
                # merge：按 time_key 去重，同 key 覆盖
                for b in rec.get("bars") or []:
                    if b.get("time_key") is not None:
                        raw_bars[b["time_key"]] = b
                bars_l1 = sorted(raw_bars.values(), key=lambda x: x["time_key"])[-370:]
                internal = _to_internal_bars(bars_l1, lv)
                if not internal:
                    continue
                fact, _signals, gap = scan.scan_one(sym, lv, bars=internal)
                if gap or fact is None:
                    continue
                fact = _dc.replace(fact, asOf=rec.get("fetched_at") or fact.asOf)
                nxt[(sym, lv)] = {"raw": raw_bars, "fact": fact,
                                  "fetched_at": rec.get("fetched_at")}
            live_state.set_snapshot(nxt)

            # 告警（PLAN-13）：live 写完就求值，作用域 = 有 live 的收藏票。
            # 数据驱动，没有自己的 timer。独立 try——告警失败不影响盘中轮询。
            try:
                alert_service.evaluate(data_ctx.RoundContext(), codes)
            except Exception as exc:  # noqa: BLE001
                _log_opend("告警求值异常: %s" % exc)
        finally:
            try:
                import shutil
                shutil.rmtree(tmpdir, ignore_errors=True)
            except OSError:
                pass
    except Exception as e:
        _log_opend("轮询异常: %s" % e)


def _log_opend(msg):
    print("[OpenD盘中] " + str(msg), file=sys.stderr)


_opend_gen = 0   # generation：stop / 重新 start 都递增，旧 Timer 回调失效


def _opend_start():
    global _opend_timer, _opend_gen
    with _opend_lock:
        if _opend_timer is not None:
            return
        _opend_gen += 1
        gen = _opend_gen
        _opend_timer = threading.Timer(OPEND_INTERVAL, _opend_loop, args=(gen,))
        _opend_timer.daemon = True
        _opend_timer.start()
    _opend_tick()   # 首轮立即跑，在锁外（tick 可能耗时几秒）


def _opend_loop(gen):
    global _opend_timer
    with _opend_lock:
        if gen != _opend_gen or _opend_timer is None:
            return   # 已被 stop 或重启，旧回调作废
    _opend_tick()
    with _opend_lock:
        if gen != _opend_gen or _opend_timer is None:
            return
        _opend_timer = threading.Timer(OPEND_INTERVAL, _opend_loop, args=(gen,))
        _opend_timer.daemon = True
        _opend_timer.start()


def _opend_stop():
    global _opend_timer, _opend_gen
    with _opend_lock:
        _opend_gen += 1
        if _opend_timer is not None:
            _opend_timer.cancel()
            _opend_timer = None
    live_state.clear()
    quote_state.clear()


def _opend_status():
    with _opend_lock:
        return _opend_timer is not None


@app.post("/api/fetch")
async def api_fetch(request: Request):
    """**抓 K 线数据**（前端「抓数据」按钮）。立即返回 jobId，进度靠轮询。

    请求体（全部可选）：
        {"periods": ["weekly","daily","4h","2h","60m","30m"],
         "symbols": ["US.NVDA"], "make_ready": true}

    `make_ready`（「补拉异常数据」用）：抓完 K 线后把这批票的事实表与 RS 投影
    也补齐，让个股页/复制缠论数据立刻有完整数据。普通同步行情不带。

    抓谁：默认**交易清单里的全部成员**，不是富途自选的 434 只。
    给了 `symbols` 就只抓指定的几只——加成员后自动抓数用这条。
    清单是意图，抓数是执行意图——抓一堆不交易的票只是浪费额度和磁盘。

    **不给周期单独设参数**：窗口、根数都由 L1 的 periods.mjs 声明，
    这里只传周期名，六个周期走同一条命令。
    """
    try:
        body = await request.json()
    except Exception:
        body = {}

    # OpenD 盘中：开关语义，不是一次性 job（Plan 第三步）
    if body.get("source") == "opend":
        action = body.get("action")
        if action == "start":
            _opend_start()
        elif action == "stop":
            _opend_stop()
        else:
            return _err(422, "bad_action", "action 必须是 start / stop")
        return {"ok": True, "source": "opend",
                "running": _opend_status()}

    # 收藏追加的周期（如 15m）不在 scan.LEVELS 里——那是 L2 认识的**默认**周期。
    # 追加周期由 L1 的 periods.mjs 声明能抓，所以合法性要两边都认。
    extra_periods = {p for ps in read_model.starred_extra_periods().values() for p in ps}
    known = set(scan.LEVELS) | extra_periods
    periods = body.get("periods") or (list(DEFAULT_FETCH) + sorted(extra_periods))
    periods = [p for p in periods if p in known]
    if not periods:
        return _err(422, "no_periods", "没有合法的周期",
                    {"levels": sorted(known)})

    # symbols 可选：必须是清单成员（意图），不接受凭空指定的代码。
    raw_symbols = body.get("symbols")
    if raw_symbols is not None:
        if not isinstance(raw_symbols, list) or not raw_symbols:
            return _err(422, "bad_symbols", "symbols 必须是非空数组")
        symbols = [str(x).strip().upper() for x in raw_symbols]
        watch = set(_watchlist_symbols())
        unknown = [s for s in symbols if s not in watch]
        if unknown:
            return _err(422, "unknown_symbol",
                        "不在交易清单里：" + ", ".join(unknown))
    else:
        symbols = None

    jid = _new_job("fetch")
    make_ready = bool(body.get("make_ready"))
    threading.Thread(target=_run_kline, args=(periods, jid, symbols, make_ready),
                     daemon=True).start()
    return {"ok": True, "jobId": jid, "periods": periods,
            "symbols": len(symbols if symbols is not None else _watchlist_symbols())}


@app.post("/api/external")
async def api_external():
    """**同步外部数据**（大盘健康 + 全市场 RS）。立即返回 jobId，进度靠轮询。

    与「同步行情」同一套 job 模具，但**独立线程、不拿 tick 锁**：
    外部依赖 5–15 秒，不能拖住页面按钮。
    每次点击都真抓真写；不比水位、不判断"是否最新"。
    """
    symbols = _external_symbols()
    jid = _new_job("external")
    threading.Thread(target=_run_external, args=(jid, symbols),
                     daemon=True).start()
    return {"ok": True, "jobId": jid, "symbols": len(symbols)}


@app.get("/api/opend")
def api_opend_status():
    """OpenD 轮询当前状态。前端初始化时查，避免按钮文字与服务实际状态脱节。"""
    return {"ok": True, "running": _opend_status()}


@app.get("/api/job/{job_id}")
def api_job(job_id: str):
    """查后台任务进度。前端每 1-2 秒轮询一次。"""
    with _JOB_LOCK:
        j = _RUN_JOBS.get(job_id)
        if j is None:
            return _err(404, "unknown_job", "没有这个任务（可能服务重启过）")
        return {
            "jobId": job_id, "kind": j["kind"], "status": j["status"],
            "elapsed": j.get("elapsed"),
            "summary": j.get("summary"),
            "progress": dict(j["progress"]),
            # 只回最后 40 行，整段日志没必要传
            "log": j["log"][-40:],
        }


@app.post("/api/concepts")
async def api_concepts(request: Request):
    """**改概念清单**：把一只票加进/移出某个概念。

    动的是 `config/watchlist.json`（概念清单），与观察池无关——
    观察池的移出走 `/api/events` 的 `watch_remove`。

    请求体：
        {"action": "add",    "concept": "无人机", "symbol": "US.RCAT", "sub": ""}
        {"action": "remove", "concept": "无人机", "symbol": "US.RCAT", "sub": ""}
        {"action": "addconcept", "concept": "新概念"}

    为什么这个接口能写文件而其他 GET 不能：
    清单是**人的意图**，改它本来就是人的动作。GET 仍然只读。

    写之前先校验，**不猜、不兜底**：
      - 概念必须存在（addconcept 除外）

    **不要求已有 K 线**（2026-12-09）：清单是人的意图，加成员是纯配置改动。
    没数据页面照实显示"无数据"，不填 0、不造假；抓数是之后的另一件事
    （前端加完成员会自动触发 REST 抓数）。原来这里用 `has_kline` 拒做，
    等于让用户先有数据才能加清单——无源之水，违反 AGENTS.md 第六条。
    """
    import json as _json

    try:
        body = await request.json()
    except Exception:
        return _err(400, "bad_json", "请求体不是 JSON")
    action = body.get("action")
    concept = (body.get("concept") or "").strip()
    symbol = (body.get("symbol") or "").strip().upper()
    sub = body.get("sub") or ""

    path = paths.watchlist_path()
    with open(path, encoding="utf-8") as f:
        doc = _json.load(f)

    concepts = {k: v for k, v in doc.items() if not k.startswith("_")}

    if action == "addconcept":
        if not concept:
            return _err(422, "no_name", "概念名不能为空")
        if concept in concepts:
            return _err(409, "exists", "概念已存在：%s" % concept)
        doc[concept] = {"subs": {sub: []}}
        _save_watchlist(path, doc)
        return {"ok": True, "concept": concept}

    if action not in ("add", "remove"):
        return _err(422, "bad_action", "action 只能是 add / remove / addconcept")

    if concept not in concepts:
        return _err(404, "unknown_concept", "清单里没有这个概念：%s" % concept)
    if not symbol:
        return _err(422, "no_symbol", "symbol 不能为空")

    subs = doc[concept].setdefault("subs", {})
    members = subs.setdefault(sub, [])

    if action == "add":
        if symbol in members:
            return {"ok": True, "deduped": True, "concept": concept, "symbol": symbol}
        members.append(symbol)
    else:
        if symbol not in members:
            return _err(404, "not_member", "%s 不在 %s 里" % (symbol, concept))
        members.remove(symbol)

    # 子类空了就删掉，不留空数组（空数组会让"成员数"算成 0 但概念还在）
    if not members:
        del subs[sub]
    _save_watchlist(path, doc)
    return {"ok": True, "action": action, "concept": concept,
            "symbol": symbol, "members": len(members)}


def _save_watchlist(path, doc):
    """原子写。**实现只有一份**（`atomic_json`），别处不许再写 tmp + replace。

    这里原来自己写了一份 tmp + replace，**缺锁也缺 fsync** —— 页面连点两下
    会互相覆盖，掉电可能留下半个文件。现在归一到同一份实现。
    """
    atomic_json.write_json(path, doc)


@app.get("/api/starred")
def api_get_starred():
    """只读星标清单。**写仍只有 POST 一条路**，这里只回答"哪些已收藏"。

    解析只有一份，在 `read_model.starred_symbols()`——读模型排序和收藏区
    用的是同一份，不在这里再 open 一遍。
    """
    return {"starredSymbols": read_model.starred_symbols()}


@app.post("/api/starred")
async def api_starred(request: Request):
    """切星标。**只影响页面排序，不进判定、不产生事件。**

    请求体：{"symbol": "US.NVDA", "starred": true/false}
    `starred` 必须是 bool——不猜字符串。按 symbol 存（去重后一只票一个星）。
    """
    try:
        body = await request.json()
    except Exception:
        return _err(400, "bad_json", "请求体不是 JSON")
    symbol = str(body.get("symbol") or "").strip().upper()
    starred = body.get("starred")
    if not symbol:
        return _err(422, "no_symbol", "symbol 不能为空")
    if not isinstance(starred, bool):
        return _err(422, "bad_starred", "starred 必须是 true/false")

    # **读原始文档再改，不能用 starred_symbols() 写回**：
    # 那会把 `{"code":..., "extraPeriods":[...]}` 压成纯字符串，追加周期就丢了。
    doc = read_model.starred_doc()
    have = symbol in read_model.starred_symbols()
    if starred and not have:
        # `useOpenD` 是 PLAN-13 的盘中 K 线抓取范围（`starred_opend()` 读它）；
        # PLAN-20 当前不消费它，但保留写入——不然告警接回时不知道抓哪些票。
        doc.append({"code": symbol, "useOpenD": True})
    elif not starred and have:
        # 删掉这个 code 的全部条目（字符串或对象都要删，可能不止一条）
        doc = [it for it in doc if read_model.starred_code(it) != symbol]
    # 老的字符串条目一并升级成对象，避免"有的收藏能盘中、有的不能"。
    # 已有对象条目原样保留（extraPeriods / 用户手动设的 useOpenD 都不动）。
    doc = [{"code": it, "useOpenD": True} if isinstance(it, str) else it
           for it in doc]
    _save_watchlist(paths.starred_path(), doc)
    # 返回改动本身 + 全量星标顺序：前端据此局部重排卡片，不再整屏重取。
    # 星标只影响页面排序，不进判定——顺序是这次写操作的直接结果，不是新真相。
    return {"ok": True, "symbol": symbol, "starred": starred,
            "starredSymbols": read_model.starred_symbols()}


@app.post("/api/hidden")
async def api_hidden(request: Request):
    """信号池显隐。**只影响显示，不进判定、不产生事件。**

    请求体：{"eventIds": ["evt-...", ...], "hidden": true/false}
    按 eventId（这次入池信号的身份）存，不按 symbol：下一次 CD 是新事件、
    新编号，自动回到信号池。二选一弹窗（全部周期 / 当前周期）由前端把要
    藏的编号一次交齐。

    `eventIds` 必须是非空字符串数组，`hidden` 必须是 bool——不猜。

    为什么不走 `/api/events` 的 `watch_remove`：那是账本操作，会终结入池
    生命周期、影响开仓；这里只是藏显示。完整理由见 `read_model.hidden_ids()`。
    """
    try:
        body = await request.json()
    except Exception:
        return _err(400, "bad_json", "请求体不是 JSON")
    event_ids = body.get("eventIds")
    hidden = body.get("hidden")
    if (not isinstance(event_ids, list) or not event_ids
            or any(not isinstance(x, str) or not x.strip() for x in event_ids)):
        return _err(422, "bad_event_ids", "eventIds 必须是非空编号数组")
    if not isinstance(hidden, bool):
        return _err(422, "bad_hidden", "hidden 必须是 true/false")

    ids = read_model.hidden_ids()
    if hidden:
        ids.update(x.strip() for x in event_ids)
    else:
        ids.difference_update(x.strip() for x in event_ids)
    _save_watchlist(paths.hidden_path(), sorted(ids))
    return {"ok": True, "hidden": hidden, "eventIds": sorted(set(x.strip() for x in event_ids)),
            "hiddenEventIds": sorted(ids)}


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

    # ---- 判断一律问 L3（Plan7 P7-e）----
    # app.py 不许自己找 Decision、自己查池、自己决定"能不能开"。
    # 它只做：校验请求字段 → 调 verdict → 按结果写事件或回 422。
    #
    # 一次 ctx 一次 build：Decision、观察池、事件流都从同一轮里拿。
    # 原来这里 build 了两遍（复制粘贴留下的），且 verdict 各自再读一遍事件流。
    ctx = data_ctx.RoundContext()
    b = executor.build(level, ctx=ctx)
    today = b["today"]

    verdict = (decide.open_verdict(b, symbol, level, ctx.events) if t == "open"
               else decide.remove_verdict(b, symbol, level, ctx.events))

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


def _warm_facts_cache():
    """后台预热事实表缓存：把 6 周期 × 全部标的解析进 store，避免首个请求撞冷启动。

    读盘收在 owner `store.warm_cache()` 里，路由层只起线程调用，不绕过 ctx；
    daemon 线程不阻塞启动与退出。事实表为空 / 部分缺失照实跳过，不填假数据。
    """
    try:
        store.warm_cache(scan.LEVELS)
    except Exception as exc:                       # noqa: BLE001
        print("[warm] 事实表预热中断：%s: %s" % (type(exc).__name__, exc),
              file=sys.stderr)


def main():
    import uvicorn
    port = int(os.environ.get("PORT", "8765"))
    print("=" * 60)
    print("蓝黄梯子 · 读模型  http://127.0.0.1:%d" % port)
    print("  事件流  %s（%d 字节）"
          % (paths.rel(events.EVENTS_PATH),
             os.path.getsize(events.EVENTS_PATH)
             if os.path.exists(events.EVENTS_PATH) else 0))
    print("  隔离    %s"
          % ("TRADING_STATE_DIR=" + os.environ["TRADING_STATE_DIR"]
             if os.environ.get("TRADING_STATE_DIR") else "否（写真账本）"))
    print("=" * 60)
    threading.Thread(target=_warm_facts_cache, daemon=True,
                     name="warm-facts").start()
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
