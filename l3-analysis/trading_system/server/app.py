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
import asyncio
import os
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))   # server/：web 静态资源在这
# 直接 `python app.py` 时 sys.path[0] 是 server/，找不到上一级的 _boot_trading。
# 只加这一行（父目录），加完立刻交给 _boot_trading——路径规则仍只有一处。
sys.path.insert(0, os.path.dirname(HERE))
import _boot_trading  # noqa: E402,F401  sys.path 只在这里设一次

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.exceptions import RequestValidationError  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

import atomic_json    # noqa: E402
import data_ctx    # noqa: E402
import events      # noqa: E402
import executor    # noqa: E402
import filelock    # noqa: E402
import paths_l3 as paths  # noqa: E402
import read_model  # noqa: E402
import settings    # noqa: E402
import store       # noqa: E402
import scan        # noqa: E402
import l2_in       # noqa: E402
import periods as periods_mod  # noqa: E402
import timeutil    # noqa: E402

WEB = os.path.join(HERE, "web")

# 默认抓哪些周期：**从周期表派生，不抄一份**。
# 抄一份的下场是：加了一个新周期，这里不会跟着变，那个周期就永远没人抓、
# 事实表里永远没有它的行，而系统不会报错。
# 六个周期一视同仁，不再排除 weekly——周线由 L1 用 ktype:3 直接抓，
# 排除它等于让 weekly 永远停在旧数据上，且删一次就再也回不来。
DEFAULT_FETCH = tuple(periods_mod.order(periods_mod.KNOWN))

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


@app.exception_handler(RequestValidationError)
async def _validation_error(request, exc):
    """FastAPI 参数校验错误 → 统一 error 契约（不让前端丢具体原因）。"""
    errors = [{"field": ".".join(str(x) for x in (e.get("loc") or ())),
               "msg": e.get("msg"), "type": e.get("type")}
              for e in exc.errors()]
    return _err(422, "bad_request", "请求参数不合法", {"errors": errors})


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
    return {
        "ok": True,
        "today": timeutil.today(),
        "eventsPath": _display_path(path),
        "eventsBytes": size,
        "stateIsolated": bool(os.environ.get("TRADING_STATE_DIR")),
    }


@app.get("/api/settings")
def api_settings():
    """设置屏：一次出齐（不 build、不读事实表）。"""
    return settings.read()


@app.post("/api/settings")
async def api_settings_write(request: Request):
    """写一块设置。一次提交一块，返回 diff。

    校验规则全在 `settings.write()` 里（**只有一份**），这里不判断参数合不合法，
    只把 `ValueError` 翻成 422 —— 供页面显示错误。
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
def api_log(name: str = "server", lines: int = 200):
    """看日志尾巴。**只读白名单里的日志文件。**

    日志记录历史运行情况。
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
def api_stock(symbol: str, levels: str = None, factsCard: bool = False,
              chanlun: bool = False, view: str = None):
    """Watchlist 内的标的可打开；多周期一次给全，共用 ctx。

    参数要么全用、要么报错：`levels=daily,30m,4h` 全拿；含未知周期 → 422，
    不再静默只取第一个（那会让调用方以为拿到了全部）。

    `factsCard=1` 只在点「复制缠论数据」时带：纯事实卡片要逐根回放 ~3~7 s，
    默认不算，避免拖慢每次打开个股页。
    `chanlun=1` 在显示缠论图层时计算结构；复制事实卡时也会计算结构。
    """
    raw = (levels or settings.default_level()).split(",")
    lv_list = [x.strip() for x in raw if x.strip()]
    ctx = data_ctx.RoundContext(with_quotes=True)
    known = read_model.known_levels(ctx, plans=view == "plans")
    if not lv_list:
        return _err(422, "bad_levels", "levels 至少给一个周期",
                    {"levels": known})
    bad = [x for x in lv_list if x not in known]
    if bad:
        return _err(422, "bad_levels", "未知周期：" + ", ".join(bad),
                    {"levels": known})
    try:
        return read_model.stock_page(symbol, lv_list, ctx=ctx,
                                     with_facts_card=bool(factsCard),
                                     with_chanlun=bool(chanlun), plans=view == "plans")
    except KeyError:
        return _err(404, "unknown_symbol", "该标的不在 Watchlist",
                    {"symbol": symbol})
    except ValueError as exc:
        return _err(422, "schema_invalid", str(exc),
                    {"levels": known})


@app.get("/api/overview")
def api_overview(view: str, scope: str = None, concept: str = None,
                 sub: str = None, sortBy: str = None, sortOrder: str = None):
    """四页按需读模型：一屏一个 view，一条请求一次 ctx。"""
    try:
        return read_model.terminal_page(view, scope, concept, sub,
                                        sort_by=sortBy, sort_order=sortOrder)
    except KeyError:
        return _err(404, "unknown_concept", "清单里没有这个概念（或该子类为空）",
                    {"concept": concept, "sub": sub})
    except ValueError as exc:
        return _err(422, "bad_view", str(exc))


@app.post("/api/stocks/list")
async def api_stocks_list(request: Request):
    """股票列表页唯一入口：合并基行 + 筛选器附加行，筛选/排序都归后端。"""
    try:
        body = await request.json()
    except Exception:
        body = {}
    try:
        return await asyncio.to_thread(
            read_model.stocks_list,
            level=body.get("level") or settings.default_level(),
            expression=body.get("expression"),
            sort_by=body.get("sortBy"),
            sort_order=body.get("sortOrder") or "desc",
            columns=body.get("columns"),
            scope=body.get("scope"),
            concept=body.get("concept"),
        )
    except KeyError:
        return _err(404, "unknown_concept", "清单里没有这个概念",
                    {"concept": body.get("concept")})
    except Exception as exc:                       # noqa: BLE001
        return _err(400, "stocks_list_failed", str(exc))


# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# 写入口（Plan6 P6-a）：只做路由和请求校验，判断一律在 decide
# ---------------------------------------------------------------------------

@app.post("/api/run")
async def api_run(request: Request):
    """**手动跑一轮账本**（前端「更新数据」按钮）。

    由用户按按钮触发，使用本地数据。

    为什么放在服务里而不是前端自己调：
    拉数据要凭据（REST 签名）、跑 L2 要几十秒、写事件要加锁。
    前端只能发一条命令，等结果。

    请求体（全部可选）：
        {"write": true, "level": "all"}
    返回：
        {"ok": true, "log": "...", "elapsed": 12.3, "write": true, "level": "all"}

    **幂等由 writer 保证**：同一个 CD 跑两次不会写两条 watch_add。
    所以按几次按钮都不会造出假交易。
    """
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
    try:
        r, log, elapsed = await asyncio.to_thread(_do)
    except filelock.LockBusy:
        return _err(409, "busy", "上一轮还在跑，稍后再试")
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
            p = j["progress"]
            if status == "done" and p.get("total", 0) > 0:
                p["done"] = p["total"]


def _watchlist_symbols():
    """交易清单里的全部成员（去重）。抓数据抓的就是这些。

    去重逻辑的 owner 是 `concepts.all_members()`，这里只拿结果。
    """
    return data_ctx.RoundContext().watch_symbols


def _rest_extra_periods():
    """Same formal REST sync, with plan-only extra 5m baseline; never all Watchlist."""
    ctx = data_ctx.RoundContext()
    extra = {s: set(ps) for s, ps in read_model.starred_extra_periods(ctx).items()
             if s in ctx.watch_symbols}
    for s in trade_plans.enabled(ctx):
        extra.setdefault(s, set()).update(trade_plans.EXTRA_PERIODS)
    return extra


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

    watch = _watchlist_symbols()
    syms = list(symbols) if symbols is not None else watch
    unknown = set(syms) - set(watch)
    if unknown:
        _job_done(jid, "failed", "不在 Watchlist：" + ", ".join(sorted(unknown)))
        return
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
    extra = _rest_extra_periods()
    # 只把**不在默认集里**的周期当追加。用户在 extraPeriods 里写了默认周期
    # （如 ["30m"]）是冗余，不能因此把 30m 变成"只抓收藏的票"。
    default_periods = set(periods_mod.KNOWN)
    lists = {}
    for p in periods:
        if p not in default_periods:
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
            if not n:
                continue
            if n != len(syms):
                _job_log(jid, "   （%d 只为该周期的指定成员）" % n)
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
            #
            # round_lock 只是任务闸（避免和 /api/run 同时补表/扫描），不承担数据
            # 正确性：事实表是平铺单文件原子替换，无代发布/CAS。
            with filelock.exclusive(paths.round_lock(), blocking=False):
                import data_ctx
                _job_log(jid, "=== 补事实表（%d 只） ===" % len(syms))
                executor.fill_facts(data_ctx.RoundContext(), symbols=syms)
            _job_log(jid, "=== RS 投影（--rebuild） ===")
            rs_hist = os.path.join(l2_in.adapter_dir("stock-screener"), "download_rs_history.py")
            proc = subprocess.Popen(
                [sys.executable, rs_hist, "--rebuild", "--symbols", ",".join(data_ctx.RoundContext().watch_symbols)], cwd=root,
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
    rs_hist = os.path.join(l2_in.adapter_dir("stock-screener"), "download_rs_history.py")

    def run(cmd):
        """跑一段子进程：stdout → _job_log；返回退出码。"""
        proc = subprocess.Popen(
            cmd, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", bufsize=1)
        for line in proc.stdout:
            line = line.rstrip()
            if line:
                _job_log(jid, line)
        proc.wait()
        return proc.returncode

    try:
        steps = [
            ("大盘健康/宽度", [sys.executable, adapter]),
            ("RS 原始下载", [sys.executable, rs_hist, "--days", "5"]),
            ("RS 投影", [sys.executable, rs_hist, "--rebuild", "--symbols", ",".join(symbols)]),
        ]
        total_steps = len(steps)
        for index, (label, cmd) in enumerate(steps):
            with _JOB_LOCK:
                if jid in _RUN_JOBS:
                    _RUN_JOBS[jid]["progress"] = {"done": index, "total": total_steps}
            _job_log(jid, "=== %s ===" % label)
            rc = run(cmd)
            if rc != 0:
                _job_done(jid, "failed", "%s 退出码 %d" % (label, rc))
                return
            with _JOB_LOCK:
                if jid in _RUN_JOBS:
                    _RUN_JOBS[jid]["progress"] = {"done": index + 1, "total": total_steps}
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
import queue as _queue  # noqa: E402
import time as _time  # noqa: E402
import trade_plans  # noqa: E402

import live_state  # noqa: E402  K 线临时事实内存 store
import quote_state  # noqa: E402  全标的实时快照 store（页面显示用，PLAN-20）

_opend_timer = None
_opend_lock = threading.Lock()
_opend_worker_lock = threading.Lock()  # a restarted generation waits for old SDK worker cleanup
OPEND_INTERVAL = 60  # 秒，写死（用户口径：不做多档频率）


def _opend_subscription_plan(ctx=None):
    """仅订阅剧本注册表中已开启盘中关注的股票。"""
    ctx = ctx or data_ctx.RoundContext()
    extra = read_model.starred_extra_periods(ctx)
    return {(s, lv) for s in trade_plans.enabled(ctx)
            for lv in [*periods_mod.KNOWN, *trade_plans.EXTRA_PERIODS, "quote", *extra.get(s, [])]}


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


def _opend_quotes_tick(gen=None):
    """全标的快照一轮。失败只记日志；拉到才换，一只都没解析出来就保留上一轮。"""
    try:
        syms = _watchlist_symbols()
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
                with _opend_lock:
                    if gen is None or gen == _opend_gen:
                        quote_state.merge(nxt, symbols=set(syms))
        finally:
            try:
                import shutil
                shutil.rmtree(tmpdir, ignore_errors=True)
            except OSError:
                pass
    except Exception as e:
        _log_opend("快照轮询异常: %s" % e)


def _opend_tick(gen=None):
    """每 60s 广覆盖报价；计划 K 线由常驻 worker 更新。"""
    if not _market_closed_reason():
        _opend_quotes_tick(gen)


def _read_opend_events(proc, events):
    try:
        for line in proc.stdout:
            try:
                events.put(_json.loads(line))
            except ValueError:
                _log_opend("无效 worker 记录: " + line[:200])
    finally:
        events.put({"type": "eof"})


def _opend_worker_session(gen):
    script = os.path.join(l2_in.adapter_dir("futu-opend"), "adapter.py")
    cmd = ["uv", "run", "--with", "futu-api", "python", script, "--mode", "kline"]
    proc = _subprocess.Popen(cmd, stdin=_subprocess.PIPE, stdout=_subprocess.PIPE,
                             text=True, bufsize=1,
                             cwd=os.path.dirname(os.path.dirname(os.path.dirname(HERE))))
    events = _queue.Queue()
    threading.Thread(target=_read_opend_events, args=(proc, events), daemon=True).start()
    desired = set()
    raw, entries, dirty, statuses, received = {}, {}, set(), {}, {}
    last_plan, last_compute = 0, 0
    sent = None
    try:
        while gen == _opend_gen:
            now = _time.monotonic()
            if now - last_plan >= 5:
                desired = _opend_subscription_plan()
                if desired != sent:
                    proc.stdin.write(_json.dumps({"pairs": sorted(desired)}) + "\n")
                    proc.stdin.flush()
                    sent = desired.copy()
                    raw = {p: v for p, v in raw.items() if p in desired}
                    entries = {p: v for p, v in entries.items() if p in desired}
                    statuses = {p: v for p, v in statuses.items() if p in desired}
                    received = {p: v for p, v in received.items() if p in desired}
                    dirty.intersection_update(desired)
                last_plan = now
            try:
                event = events.get(timeout=0.1)
            except _queue.Empty:
                event = None
            if event:
                kind = event.get("type")
                pair = (event.get("symbol"), event.get("period"))
                if kind == "eof":
                    raise RuntimeError("实时订阅进程退出")
                if kind in ("seed", "bars") and pair in desired:
                    working = raw.setdefault(pair, {})
                    for b in event.get("bars", []):
                        key = b.get("time_key")
                        if key is not None and (kind != "seed" or key not in working):
                            working[key] = b
                    raw[pair] = {k: working[k] for k in sorted(working)[-370:]}
                    received[pair] = event.get("fetched_at")
                    dirty.add(pair)
                elif event.get("source") == "futu_push" and (event.get("symbol"), "quote") in desired:
                    with _opend_lock:
                        if gen == _opend_gen:
                            quote_state.merge({event["symbol"]: event})
                elif kind == "status" and pair in desired:
                    statuses[pair] = {"state": event.get("state"), "reason": event.get("reason")}
                elif kind == "capacity":
                    _log_opend("订阅占用 %s，可用 %s" % (event.get("used"), event.get("remain")))
            if now - last_compute >= 3:
                # Coalesce continuous updates, publish one immutable generation per batch.
                for pair in dirty:
                    sym, lv = pair
                    try:
                        facts, gap = scan.live_facts(sym, lv, list(raw[pair].values()))
                        if facts:
                            entries[pair] = {"facts": facts, "fetched_at": received.get(pair),
                                             "barsCount": len(raw[pair]),
                                             "coverage": gap}
                        else:
                            entries.pop(pair, None)
                            statuses[pair] = {"state": "error", "reason": gap}
                    except Exception as exc:
                        entries.pop(pair, None)
                        statuses[pair] = {"state": "error", "reason": str(exc)}
                dirty.clear()
                snapshot = {p: {**entries.get(p, {}), **statuses.get(p, {"state": "pending"})}
                            for p in desired if p[1] != "quote"}
                # Stop/restart invalidates this worker before it may publish again.
                with _opend_lock:
                    if gen == _opend_gen:
                        live_state.set_snapshot(snapshot)
                last_compute = now
    finally:
        try:
            proc.stdin.write('{"stop":true}\n')
            proc.stdin.flush()
            proc.wait(timeout=10)
        except (OSError, _subprocess.TimeoutExpired):
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except _subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        finally:
            proc.stdin.close()
            proc.stdout.close()


def _opend_worker_loop(gen):
    with _opend_worker_lock:
        while gen == _opend_gen:
            reason = "实时订阅连接已结束"
            try:
                _opend_worker_session(gen)
            except Exception as exc:
                reason = str(exc)
                _log_opend("实时订阅异常: %s" % reason)
            try:
                pairs = _opend_subscription_plan()
            except Exception:
                pairs = set()
            with _opend_lock:
                if gen != _opend_gen:
                    return
                live_state.set_snapshot({p: {"state": "error", "reason": reason}
                                         for p in pairs if p[1] != "quote"})
                quote_state.clear()
            for _ in range(10):
                if gen != _opend_gen:
                    return
                _time.sleep(1)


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
    threading.Thread(target=_opend_worker_loop, args=(gen,), daemon=True).start()
    # Start request returns without waiting for broad quote I/O.
    threading.Thread(target=_opend_tick, args=(gen,), daemon=True).start()


def _opend_loop(gen):
    global _opend_timer
    with _opend_lock:
        if gen != _opend_gen or _opend_timer is None:
            return   # 已被 stop 或重启，旧回调作废
    _opend_tick(gen)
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

    # 收藏追加的周期（如 15m）不在 periods_mod.order(periods_mod.KNOWN) 里——那是 L2 认识的**默认**周期。
    # 追加周期由 L1 的 periods.mjs 声明能抓，所以合法性要两边都认。
    extra_periods = {p for ps in _rest_extra_periods().values() for p in ps}
    known = set(periods_mod.order(periods_mod.KNOWN)) | extra_periods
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
    symbols = _watchlist_symbols()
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

    动的是 `config/watchlist.json`（概念清单）；移出整条清单走
    `{"action": "remove", "symbol": "US.RCAT"}`。

    请求体：
        {"action": "add",    "concept": "无人机", "symbol": "US.RCAT", "sub": ""}
        {"action": "remove", "concept": "无人机", "symbol": "US.RCAT", "sub": "子类"}  # 只移除该子类
        {"action": "remove", "concept": "无人机", "symbol": "US.RCAT"}  # 概念内跨子类
        {"action": "remove", "symbol": "US.RCAT"}  # 整条 Watchlist（跨概念）
        {"action": "addconcept", "concept": "新概念"}

    `remove` 时 `sub` 缺省或为空串都表示不限定子类；非空才限定该子类。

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
    sub = str(body.get("sub") or "").strip()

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

    # 未指定子类（缺省或空串）时移除该概念下的全部成员记录，未指定概念时移除整条代码。
    # 跨概念移除一次写入。平仓由扫描统一处理。
    if action == "remove" and not sub:
        if not symbol:
            return _err(422, "no_symbol", "symbol 不能为空")
        if concept and concept not in concepts:
            return _err(404, "unknown_concept", "清单里没有这个概念：%s" % concept)
        removed = False
        for name, entry in concepts.items():
            if concept and name != concept:
                continue
            subs = entry.get("subs") or {}
            for key, members in list(subs.items()):
                if symbol in members:
                    removed = True
                    remaining = [member for member in members if member != symbol]
                    if remaining:
                        subs[key] = remaining
                    else:
                        del subs[key]
        if not removed:
            return _err(404, "not_member", "%s 不在指定清单里" % symbol)
        _save_watchlist(path, doc)
        return {"ok": True, "action": action, "concept": concept, "symbol": symbol}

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
    import concepts as membership
    before = set(membership.all_members(path=path))
    after = set(membership.all_members(raw={k: v for k, v in doc.items() if not k.startswith("_")}))
    # 移出一处概念但仍在其他概念时保留；整票移出后删除，不能靠重新添加恢复旧剧本。
    atomic_json.write_json(path, doc)
    trade_plans.prune(before & after)


def _warm_facts_cache():
    """后台预热事实表缓存：把 6 周期 × 全部标的解析进 store，避免首个请求撞冷启动。

    读盘收在 owner `store.warm_cache()` 里，路由层只起线程调用，不绕过 ctx；
    daemon 线程不阻塞启动与退出。事实表为空 / 部分缺失照实跳过，不填假数据。
    """
    try:
        store.warm_cache(periods_mod.order(periods_mod.KNOWN))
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
    # 手工编辑 Watchlist 后启动服务，也清掉已经不在清单的注册记录。
    trade_plans.prune(data_ctx.RoundContext().watch_symbols)
    threading.Thread(target=_warm_facts_cache, daemon=True,
                     name="warm-facts").start()
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
