# PLAN-42 · OpenD 盘中实时 K 线与盘后 REST 边界

2026-12-31 ｜ 状态：**待确认，未动代码**

> 一句话：REST 盘后一键拉取负责正式 K 线和事实表；OpenD 盘中常驻订阅只把当天 K 线算成内存里的 Live Fact，供 K 线图和盘中告警显示；**不落盘、不进事实表、不参与缠论/筛选/RS/账本/回测**。删除 `useOpenD`，交易清单里的全部标的进入 OpenD。

---

## 0. 已定稿口径

- **生产节奏不变**：每天盘后 `futu-rest/kline.mjs` 拉 370 根正式 K 线 → `scan.fill()` 追加 facts → 其余时间页面只读 `ctx.facts()`。
- **历史 K 线额度（用户已确认）**：账户 **300** 个历史 K 线额度；富途规则为最近 7 天滚动、**同一只股票不同周期只占 1 个**。当前交易清单 186 只 → 全清单启动补齐最多占 **186** 个，剩余 114；这一额度用于 OpenD worker 启动时对清单每只票拉一次历史 K 线来补当天 bars，已获用户授权。
- **订阅额度是另一套**：实时订阅按“每只股票 × 每个 K 线类型”各占 1 个，当前 186 只 × 5 周期 = **930** 个（详见 §4），历史 300 额度不能抵扣订阅额度。
- **OpenD 只做盘中显示数据**：常驻订阅进程把推送的原始 bars 和启动时补的当天 bars 经 stdout JSON Lines 交给服务；L2 用同一套公式算出当天 Live Fact；L3 存在内存 `live_state` 里，由 `read_model.stock()` 叠加到 K 线图。
- **范围**：`config/watchlist.json` 里全部标的（当前去重 **186** 只）都进入 OpenD；不再由收藏条目的 `useOpenD` 决定范围。**删除 `useOpenD` 字段、`read_model.starred_opend()` 及相关写回/测试/文档。**
- **物理隔离**：OpenD 不写 `l1-base/data/kline/`，不写 `l2-compute/output/facts/`，不创建 `data/live/`，不调用 `l2_out.append_facts`。`l2-compute/output/facts/` 仍只由 REST 盘后链条写入。
- **本次不接 `common/snapshot_store.py`**：它在 PLAN-41 保持无业务调用方；本次 live 数据只在单进程内存里，不落盘、跨进程共享/重启保留/回放都不做。
- **页面**：K 线图和显示用指标叠加当天 live facts；缠论只在正式 facts 上算，算完再叠加 live 显示层。同 `asOf` 正式事实优先。
- **盘中告警**：继续用 `live_state`，作用域从“收藏且 `useOpenD`”改为“交易清单中当前有 live 数据的标的”。

---

## 1. 改造前现状（2026-12-31）

| 链路 | 现状 |
|---|---|
| REST 正式 K 线 / facts | `/api/fetch` → `_run_kline()` → `futu-rest/kline.mjs` 按周期抓 370 根写 `l1-base/data/kline/<period>/<symbol>.json`；扫描/补表走 `scan.fill()` 追加 `l2-compute/output/facts/`；`read_model.stock()` 只读 `ctx.facts()`。 |
| OpenD 报价 | 每 60 秒 `_opend_quotes_tick()` 启动 `adapter.py --mode quote`，全交易清单快照写 `quote_state`，仅页面价格显示用。 |
| OpenD K 线（旧） | 每 60 秒 `_opend_kline_tick()` 只对 `starred_opend()` 收藏票启动 `adapter.py --mode kline`；底层是 `request_history_kline` 历史 K 线轮询，不是实时订阅；内存合并 370 根后只算最后 1 个 Fact，写 `live_state[(sym, lv)] = {"raw", "fact", "fetched_at"}`；只有 `alert_service` 消费，个股 K 线图不读 `live_state`。 |
| `useOpenD` | `config/starred.json` 22 个对象全带 `useOpenD: true`；`read_model.starred_opend()` 过滤它；`app.py` 收藏写回会注入它；测试和 `agents/告警配置师.md` 仍按它描述范围。 |
| 订阅配置 | `config/opend.json` 不存在；`opend_config._default_periods()` 当前实际返回 `daily / 4h / 2h / 60m / 30m`（5 个，去掉 `weekly`）。 |

---

## 2. 归属与接口（三问）

### 2.1 第一问：归谁

| 职责 | 唯一 owner | 为什么是它 |
|---|---|---|
| OpenD 订阅、推送接收、stdout JSON Lines | `l1-base/futu-opend/adapter.py` | L1 外部数据源适配器；OpenD 连接/订阅/回调只在这里。不新建第二个 OpenD 进程或第二个 K 线适配器。 |
| 盘中 Live Fact 计算 | `l2-compute/scan.py` | `_prepare()` / `optional_metrics()` / `compute_fact()` 的唯一公式入口已在 scan.py；L3 不得重抄指标公式。 |
| 盘中内存快照 + live/正式合并判定 | `l3-analysis/trading_system/server/live_state.py` | 已有唯一内存 store；不新建第二个 live store，不落盘。`newer_facts(snap, symbol, level, official_last_asof)` 作为“live 只取正式之后、同 asOf 正式优先”的唯一判定，`read_model.stock` 与 `alert_service._window` 共用，不各写一份比较。 |
| 订阅哪些 (票, 周期) | `l3-analysis/trading_system/server/app.py` 的单一 `_opend_subscription_plan()` | 从 `watchlist.json`、`opend_config`、`starred_extra_periods` 生成一份 `[{"code","periods"}]`；取代现有 `_poll_periods()` 的并集算法。`adapter.py` 只消费这份清单，不再自己决定周期。 |
| 进程/流生命周期、轮询与告警调度 | `l3-analysis/trading_system/server/app.py` | 现有 `/api/opend` 开关、`_opend_start/_opend_stop/_opend_tick` 的 owner。 |
| K 线图显示叠加 + 正式 facts 缠论显示缓存 | `l3-analysis/trading_system/server/read_model.py` | `stock()` 是单标的序列的唯一读模型出口；只在这里叠加显示层，也只在这里缓存“正式 facts + 缠论配置”算出的显示用缠论结果（进程内缓存，不落盘）。 |
| 盘中告警窗口 | `l3-analysis/trading_system/alert_service.py` | `_window()` 继续读 `live_state`，改读新的 `facts` 列表。 |
| 交易清单 / 收藏 / OpenD 周期 | `config/watchlist.json`、`config/starred.json`、`server/opend_config.py` | 清单是交易范围的唯一来源；收藏只保留收藏和 `extraPeriods`；周期读 `opend_config`。 |

### 2.2 第二问：走哪条路 / 接口是否变化

- **HTTP 接口不新增**：继续复用 `POST /api/fetch` 的 `source="opend"` 开关和 `GET /api/opend` 状态查询；不新增 live K 线 HTTP 接口，页面仍按现有 `/api/stock/{symbol}` 取数。
- **只有一个 OpenD K 线通道**：`adapter.py --mode kline` 改成常驻订阅进程；删除旧的“每 60 秒由 app 拉起、反复用 `request_history_kline` 抓全量历史”的轮询用法，不保留双实现。`request_history_kline` 本身只在 worker 启动时一次性调用，用来给每个 (票, 周期) 补当天已形成的 bars。
- **L2 新增一个纯计算入口**（接口数量 +1，理由如下）：
  - `scan.scan_one(symbol, level, bars=None)` 只算最后一根，不能产出当天多根 live facts；旧 `_opend_kline_tick` 用它只算一根，且把 `fact.asOf` 改成 `fetched_at`。
  - `scan.scan_history(symbol, level, bars=None)` 返回整段历史，且不负责把 `bar_io.load_bars()` 的正式收盘序列与当天 live bars 合并，也不区分盘中未收盘。
  - 因此新增 `scan.live_facts(symbol, level, live_raw_bars)`：内部复用同一 `_prepare` / `optional_metrics` / `compute_fact` 公式，只返回正式事实表之后新增的当天 live facts。它不是第二套公式，只是“正式历史 + 当天 live bars”的同公式入口。
- **内存 store 不新增第二个**：只扩展现有 `live_state` 的 entry 形态；`quote_state` 保持独立职责（价格快照）不动。`live_state` 是唯一**已发布** live 快照；worker 流读取线程的当天 raw 合并缓冲只是未发布的私有工作区，不构成第二个 store。
- **订阅计划只有一个来源**：现有 `app.py::_poll_periods()`（配置周期 ∪ 全部收藏 extraPeriods 的并集）删除；由单一 `_opend_subscription_plan()` 按 `watchlist` 每只票生成 `periods = opend_config 周期 ∪ 该票 starred extraPeriods`，写进传给 worker 的 list JSON：`{"symbols":[{"code":"US.X","periods":["daily",...]}]}`。`adapter.py` 的 `--mode kline` 不再接收 `--periods` 参数（删除），只从 list 每项的 `periods` 订阅；`--mode quote` 读同一 list 格式但忽略 `periods`。不在 app、adapter、`opend_config` 各算一遍周期并集。
- **live 与正式的合并规则只有一个 owner**：`live_state.newer_facts(snap, symbol, level, official_last_asof)` 统一实现“只留 `asOf > 正式最后一根` 的 live facts、同 `asOf` 正式优先”；`read_model.stock()` 与 `alert_service._window()` 都调用它，禁止任一方自己写 `>` 比较或拼接规则。
- **不复活已删的 live 注入通道**：`RoundContext` 不增加 live 快照，不恢复旧 `_inject_live` / `with_live`；live 只有 `read_model.stock()` 一个显示出口和 `alert_service._window()` 一个告警出口，两处都只从 `live_state.snapshot()` 取一次快照再交给 `newer_facts`。
- **不加新配置项、不加数据版本/租约/跨进程锁**：OpenD 只经内存传递，不需要 PLAN-40 那套代目录、清单、租约、按代缓存。
- **内部读接口 +1，不新增 HTTP 接口**：`store.facts_stamp(level, symbol)` 作为事实表文件 `(mtime_ns, size)` 指纹的唯一出口（文件不存在返回 `None`，其他读盘异常不吞）；`store.read_facts` 与 `read_model` 的缠论显示缓存共用它，不另造 `dataVersion`。缠论缓存只用进程内 `Lock`，不是跨进程租约锁。

### 2.3 第三问：什么形态（增删清单）

**`live_state` entry（加新删旧，不允许同时存在 `fact` 和 `facts`）**

改造后：

```python
live_state[(symbol, level)] = {
    "facts": [Fact, ...],   # 当天 live bars 经 scan.live_facts 算出的 Fact（字段同正式 Fact）
    "fetched_at": "ISO8601",
}
```

- 删除旧字段 `"raw"`：服务内部流读取线程自己维护未发布的 working raw map；`live_state` 是已发布快照，只给读方看 facts，保留完整 370 根 raw 没有第二个消费者。
- 删除旧字段 `"fact"`（单数）：由 `"facts"` 列表替代；`alert_service._window()` 改读 `entry["facts"][-1]`，不再从 raw 反推 live 时间。
- 读方：`read_model.stock()`（新增）与 `alert_service._window()`（改读）；允许的读方只有这两处。

**文件改动清单**

| 文件 | 删除 / 替换 | 新增 / 改成 |
|---|---|---|
| `l1-base/futu-opend/adapter.py` | 删除由 app 每 60 秒拉起抓取全量历史的运行方式；删除 `--periods` 参数与按它算周期的逻辑（周期来自 worker list 每项 `periods`，不再有 app/adapter 两套周期算法）；不再把全量 370 根都发给服务（只发美东当天 bars） | `--mode kline` 改为常驻订阅：`subscribe` + `CurKlineHandlerBase` + stdout JSON Lines；启动时一次性 `request_history_kline` 补当天已形成的 bars（同一只票多周期只占 1 个历史额度，见 §3.1/§4）；`_load_list()` 读取 list 每项可选的 `periods`；`--mode quote` 保持不动 |
| `l2-compute/scan.py` | 不新增第二套指标计算；`scan_history` 与 `live_facts` 共用内部计算循环 | 新增 `live_facts(symbol, level, live_raw_bars)`，返回 `(facts, gap)`；只算 `bar_io.load_bars()` 最后一根之后的 live bars |
| `l3-analysis/trading_system/server/live_state.py` | 不再写入 `raw` / `fact`；不放第二个合并实现 | entry 改为 `{"facts": [...], "fetched_at": ...}`；保留 `snapshot() / set_snapshot(next) / clear()` 整表换引用语义；新增唯一公共纯函数 `newer_facts(snap, symbol, level, official_last_asof)`（live 只取正式之后、同 asOf 正式优先） |
| `l3-analysis/trading_system/server/app.py` | 删除 `_opend_kline_tick()`、`_poll_periods()`、对 `starred_opend()` 的调用、收藏写回注入 `useOpenD`；删除旧逐 60 秒 K 线抓取 | 新增单一 `_opend_subscription_plan()` 生成 worker list（+ `periods`）；新增常驻订阅进程管理与**单一 live 工作线程**（负责 stdout 读取/合并/节流重算/发布，working map 只有它碰）；`_opend_tick` 60 秒只做报价快照 + 告警求值 + 跨日清理；`_opend_start` 等 worker `ready`（且 `pairs` 等于计划数）才启动完整 OpenD 状态；`_opend_stop` 与 worker 崩溃走同一清理路径（停 Timer、停进程、清 `live_state`/`quote_state`、running=false） |
| `l3-analysis/trading_system/server/read_model.py` | 删除 `starred_opend()` 及其 `useOpenD` 解析；删除 `stock()` 中过期的“末根实时价叠加”注释 | `stock()` 在正式 facts/缠论计算完成后调用 `live_state.newer_facts(...)` 得到 live 显示层；不自己写合并比较（见 §3.4）；新增进程内缠论显示缓存（key = symbol/level/`store.facts_stamp`/`chanlun_config` 内容，见 §3.4） |
| `l3-analysis/trading_system/server/store.py` | 不改变 `read_facts` 的缓存与报错语义 | 抽出 `facts_stamp(level, symbol)` 统一提供 `(mtime_ns, size)` 指纹（缺文件 `None`，其他 OSError 上抛），`read_facts` 与 `read_model` 共用，不复制指纹规则 |
| `l3-analysis/trading_system/server/alert_service.py` | `_window()` 不再读 `entry["raw"]`/`entry["fact"]`；不自己写合并比较 | `_window()` 调 `live_state.newer_facts(...)` 取 live 行（见 §3.5）；与正式同 `asOf` 时正式优先 |
| `l3-analysis/trading_system/config/starred.json` | 删除 22 个对象里的 `useOpenD` 字段 | 没有 `extraPeriods` 的条目收敛为纯字符串；有 `extraPeriods` 的保留 `{"code", "extraPeriods"}`；保留原有顺序和收藏 |
| `l3-analysis/trading_system/server/opend_config.py` | 不改读取契约；把过时 docstring（写成“6 个日内周期、去掉 daily/weekly”）改成实际默认：5 个周期 `daily/4h/2h/60m/30m`（含 daily、不含 weekly） | 默认周期仍 `daily/4h/2h/60m/30m`；`weekly` 不订阅 |
| `agents/告警配置师.md` | 删除“live 出口只求值 `useOpenD: true`”的描述 | 说明 live 出口 = 交易清单中当前有 live 快照的标的 |
| 测试 | 改 `test_opend_kline.py`、`test_alert_service.py` 中 `starred_opend`/`raw`/`fact` 用例；改 `test_display.py` 收藏写回断言 | 新增 `scan.live_facts`、`read_model.stock` 叠加、订阅批量/额度失败退出、`live_state` 快照原子性的契约测试（清单见 §7） |

> 历史计划 `PLAN-10/13/20` 只作为历史记录，不反向改旧文；本计划替代其中 `useOpenD` 范围和 `_opend_kline_tick` 的现行设计。`common/snapshot_store.py` 不变、不接调用方。

---

## 3. 目标数据流

```
REST 盘后（不变）
  futu-rest/kline.mjs → l1-base/data/kline/<period>/<symbol>.json（370 根正式）
  → scan.fill() → l2-compute/output/facts/<level>/<symbol>.jsonl
  → ctx.facts() → read_model.stock() 的基础序列 / 缠论 / 扫描 / 告警正式行

OpenD 盘中（新增）
  常驻 adapter.py --mode kline
    → stdout JSON Lines（当天 live bars，不落盘）
    → server 流读取线程：working raw map（当天每 (票,周期)）
    → scan.live_facts(symbol, level, live_raw_bars)   [L2 同公式，正式 K 线文件作 370 根预热种子]
    → live_state.set_snapshot({"facts": [...], ...})  [L3 内存，整表换引用]
    → read_model.stock() 叠加 bars/显示指标（缠论仍只用正式 facts）
    → alert_service._window() 盘中预览告警
```

### 3.1 L1：`adapter.py --mode kline` 常驻订阅

**订阅范围**：交易清单全部标的；每只票的周期 = `opend_config.read()["periods"]`（默认 `daily,4h,2h,60m,30m`）∪ 该票在 `starred.json` 里的 `extraPeriods`。没有 `extraPeriods` 时就是 5 个周期。当前清单 186 只、`extraPeriods` 当前为空 → **186 × 5 = 930 个 (symbol, period) 订阅**。这份范围由 app 的单一 `_opend_subscription_plan()` 生成 list JSON 传给 worker；worker **只**从 list 每项的 `periods` 取周期，`adapter.py` 没有 `--periods` 参数，也不读 `opend_config`/`starred.json`。清单、周期配置、`extraPeriods` 只在启动时读一次，运行中变更需重开 OpenD（见 §6）。

**启动顺序**：

1. 连接 OpenD、检查登录；`query_subscription(is_all_conn=True)` 读取 `used/remain` 等字段。
2. **额度门槛**：`required = 所有清单标的的 (symbol, period) 总数`。若 `remain < required`，向 stdout 输出 `{"type":"error","message":"subscription_quota_insufficient required=930 remain=..."}` 后以非 0 退出；**不允许静默只订阅子集**。若额度不足，需要用户明确选择减少 `opend_config` 周期档位或提升富途订阅额度后再试。
3. 按周期分组订阅：每个周期单独调 `subscribe(code_list, [对应 SubType], subscribe_push=True, extended_time=False, session=Session.NONE)`；SDK docstring 规定单次调用 `len(code_list) * 订阅的K线类型的数量 <= 100`，所以每批 `code_list` 最多 `100 // len(subtype_list)` 只（按周期单 subtype 时每批 ≤100 只）。批次可分批调用，不是账户额度上限；账户总额度仍以第 2 步为准。
4. **全成或失败**：任何一批 `subscribe` 返回非 `RET_OK`，worker 退订本 worker 已订阅的 (code, subtype) 批次（不调用会波及其他连接的 `unsubscribe_all`），输出 `error` 并退出；不得带着部分订阅进入 ready。
5. 全部订阅成功后输出 `{"type":"ready","pairs": N}`；随后 worker 主线程对每个 `(symbol, period)` 调一次 `request_history_kline(code, start=_start_date(period), end=today, ktype=对应K线, autype=AuType.QFQ, max_count=1000, session=Session.NONE)`（沿用现有 `_start_date()` 的起点公式），取返回最后 370 根，**只把美东当天日期的 bars 作为 `bars` 记录输出**；历史 370 根不发给服务（预热种子仍由 L2 从正式 K 线文件读取）。
   - 历史 K 线额度：7 天滚动，**同一只股票多个周期只占 1 个额度**；当前 186 只清单最多占 186 个（用户已确认账户额度 300）。启动时调用 `get_history_kl_quota(get_detail=False)` 记录接口返回的 `used/remain` 实际值（SDK 返回 `(ret, (used, remain, detail_list))`）；**不按 `remain < 186` 直接拒跑**（同一只票近 7 天内已查过不重复扣，余额不等于还需扣的新票数）。若某次 `request_history_kline` 返回额度错误，输出该对的 `gap` 并停止后续历史补齐（已补齐的保留），不静默漏票、不编造历史；订阅推送路径继续。
   - 某个 `(symbol, period)` 历史补齐失败时输出 `{"type":"gap",...}` 并继续处理其他对；之后该对的订阅推送仍可经 L2 用正式 K 线种子 + 推来的 live bars 计算，**缺的当天更早 bars 不补、不编造**。
   - 订阅推送在历史补齐期间由回调线程放入队列；主线程在每个历史请求之间先 drain 推送队列输出，避免被 930 个历史请求堵死；同一 `time_key` 以最新推送为准。历史补齐复用主线程调 SDK，不另开线程并发调同一个 `OpenQuoteContext`。
6. 历史补齐不阻塞 `ready`；服务收到 `ready` 即认为订阅成功、开始消费实时推送。

**推送接收**：

- 继承 `futu.quote.quote_response_handler.CurKlineHandlerBase`，覆盖 `on_recv_rsp(self, rsp_pb)`：调用 `super().on_recv_rsp(rsp_pb)` 得到 `(ret, DataFrame)`；回调在 SDK 独立线程，**不在回调线程 print/写 stdout**，只把消息放入 `queue.Queue`。
- DataFrame 列为 `code,name,time_key,open,close,high,low,volume,turnover,k_type,last_close,pe_ratio,turnover_rate`（SDK 文档）；复用现有 `_bars()` 把 `time_key` 转 UTC 毫秒、NaN 按缺失字段处理，保持与 REST 富 JSON 同形。
- 主线程从队列取消息，按 JSON Lines 输出；日志只走 stderr，不污染 stdout。输出记录：

```json
{"type":"ready","pairs":930}
{"type":"bars","symbol":"US.AAPL","period":"30m","fetched_at":"2026-12-31T15:30:02+00:00","source":"futu_opend","bars":[{"time_key":1767196800000,"open":...,"high":...,"low":...,"close":...,"volume":...}]}
{"type":"gap","symbol":"US.XXX","period":"30m","reason":"history_backfill_failed: ..."}
{"type":"error","message":"subscription_quota_insufficient required=930 remain=300"}
```

- 推送的 bars 可以是同一根未收盘 Bar 的多次更新（同 `time_key`）；服务按 `time_key` 覆盖合并，同一根只保留最新一次。
- worker 只负责连接/订阅/收数据/转 JSON；不写磁盘、不读正式 K 线、不算指标、不判断买卖。
- 停止：worker 收到停止信号后在 `finally` 里 `unsubscribe()` 本 worker 已订阅的 (code, subtype)，再 `ctx.close()`；不静默留着自己的订阅占用账户额度。

### 3.2 L2：`scan.live_facts(symbol, level, live_raw_bars)`

**签名与返回**：`live_facts(symbol, level, live_raw_bars) -> (facts, gap)`。`facts` 是仅包含“正式事实表之后、当天 live bars”的 `l2_out.Fact` 列表；`gap` 非空表示算不出，调用方不得发布半套/编造值。

**算法（不新增公式）**：

1. `base, gap = bar_io.load_bars(symbol, level)`：正式 K 线种子走既有 L2 读入口（`load_bars` 仍按既有规则丢掉未收盘正式 Bar）；`gap` 非空直接返回 `([], gap)`。正式 K 线不存在/为空 → 这只票不能算 live，返回 gap，不拿 live 冒充完整历史。
2. `live = bar_io.normalize_bars(live_raw_bars, level)`：复用 `bar_as_of()` 的同一时间口径（日线/周线 16:00 ET 修正、分钟级直接用 `time_key`），不另写时间转换。
3. 以 `ts` 去重排序：只保留 `ts > base[-1]["ts"]` 的 live bars；`ts <=` 正式最后一根的（包括同 `asOf`）一律丢弃——**正式优先**。
4. `full = base + live_new`；沿用 `_prepare(full)` 一次算梯子和 CD、`optional_metrics(level, full, on)` 一次算整列；只对 `live_new` 所在下标调用 `compute_fact(..., i=i, metrics_row=metric_rows[i])`，返回这些 Fact。`scan_history` 与 `live_facts` 共用同一内部下标循环，避免两份 Fact 构造逻辑。
5. `Fact.asOf = bar_as_of(bar, level)`（即这根 Bar 的标准时间，不再像旧 `_opend_kline_tick` 那样改成 `fetched_at`）；`observedAt` 由 `compute_fact` 的现有逻辑填写。字段集合与正式 Fact 完全一致，不新增 live 专用字段。
6. `scan.live_facts` 不写任何文件、不调用 `l2_out.append_facts`、不产出 signals 写盘；这只算显示/告警预览用事实。

**时间边界**：

- 分钟/小时周期：当前未收盘的那根 bar 的 `asOf` 就是该 bar 的时间标记（与正式表收盘后入库时同口径），所以页面显示实时变化，盘后 REST 写入同 `asOf` 后按“正式优先”自然去重。
- 日线：`bar_as_of` 会把当天日线的时间修正到 16:00 ET；盘中显示的当天日线 `asOf` 与盘后正式日线一致，不会出现“18:00 盘中日线”与“16:00 正式日线”两条。
- 正式 bar 已覆盖的时间（`ts <= 正式最后一根`）不再产出 live fact。

### 3.3 L3：`app.py` 进程管理 + `live_state`

**`live_state` 唯一快照 store**：

```python
entry = {"facts": [...], "fetched_at": "ISO8601"}
live_state.snapshot()               # 读方拿整份 dict 引用；不在读方持锁
live_state.set_snapshot(next_store) # 发布方算完一批后整表换引用
live_state.clear()
```

- 读方（`read_model.stock` / `alert_service._window`）每次请求只调用一次 `live_state.snapshot()`，读到同一个 dict 的一代内容；不逐条读全局 dict。
- **线程与所有权（不留锁/不留第二份工作状态）**：每个 OpenD 会话只有两条辅助线程：
  1. **reader 线程**：只读 worker stdout，把行解析成事件放进 `queue.Queue`；不碰任何 live 数据、不计算、不写 `live_state`；worker stderr 另设一条只记日志的线程（防止管道阻塞）。
  2. **live 线程（唯一 owner）**：唯一持有未发布的 working map `raw[(symbol, level)] = {time_key: bar}`（只存当天 OpenD 推来的 rich bars）与 `dirty` 集合；只从 `queue` 消费事件，没有任何其他线程碰它，所以不需要额外的锁。
  - 复核：`live_state` 是唯一**已发布** store；working map 是 live 线程内部的合并缓冲，不向任何读方暴露，也不落盘。
- 每批重算流程：live 线程收到 `bars` 事件 → 合并 working raw → 加入 dirty；把同一 `(symbol, level)` 的连续推送合并，**每个对最多每秒重算一次**；对每个 dirty 对调用 `scan.live_facts(symbol, level, sorted(raw.values()))`。
  - `facts` 非空：生成 entry `{"facts": facts, "fetched_at": fetched_at}` 放入 working next store；
  - `facts` 为空或 `gap` 非空：该 (symbol, level) 从 next store 移除（不发布半套），并记录 gap 原因到服务日志（不进 live_state，不写盘）；
  - 整批处理完成后一次 `live_state.set_snapshot(next_store)` 发布；读方不会看到更新到一半的 dict。
- **生命周期（开关是单一整体状态，不出现“K 线死了但报价计时器还在跑”的半开状态）**：
  - `/api/fetch` `source=opend, action=start`：先用 `_opend_subscription_plan()` 生成 list → 启动常驻 worker 和 reader 线程 → 等待 worker 的 `ready` 或 `error`（启动握手，带超时）。`error`/超时/**`ready.pairs` 与计划对数不一致** → 杀掉 worker、清空 live/quote 状态、不启动任何 Timer、返回现有错误响应；只有 `ready` 且数量一致后才启动 60 秒 `_opend_tick` Timer 并 `running=true`。
  - worker 异常退出 / stdout EOF：reader 发现后通知 app，**走与 `opend action=stop` 完全相同的清理函数**：停 worker、取消 `_opend_tick` Timer、清空 `live_state` 与 `quote_state`、`running=false`、日志记录退出原因；**不自动重启、不自动补历史**，由用户再次开关触发。
  - `action=stop` 或服务退出：调用同一清理函数（停 Timer、停 worker、清空 `live_state` 和 `quote_state`）；不留下 stale live/quote。
  - 跨日清理：`_opend_tick` 每 60 秒在最前面（早于市场开闭判断）清理 entry 最新 fact 的 `asOf` 美东日期早于当前美东日期的项；盘后同日不主动清，等 REST 拉取后正式同 `asOf` 优先，或用户停止 OpenD 清空。
- **旧路径删除**：`_opend_kline_tick()` 整段删除；`_poll_periods()` 删除（由 `_opend_subscription_plan()` 替代）；`_opend_tick()` 不再触发 K 线抓取；`_opend_start/_opend_stop` 不再只为 Timer 服务，同时管理常驻 K 线 worker、reader/live 线程与计时器。
- **现有 60 秒轮询保留**：`_opend_quotes_tick()`（`quote_state` 报价）与告警求值继续走 `_opend_tick` 的 60 秒 Timer；它**不抓 K 线、不写 `live_state`**。告警求值作用域 = `_watchlist_symbols()` 中当前 `live_state.snapshot()` 有 entry 的标的（正常订阅全成时就是全清单；缺 live 的票不推，避免拿昨天正式事实冒充盘中信号）。告警求值失败只记日志，不影响 live 显示（与现有告警路径一致）。`quote_state` 只做实时价格快照、`live_state` 只做 K 线 Fact，两者职责不同但共享同一个 OpenD 开关生命周期，不合并、不互相读取。
- **错误不吞**：流读取、worker 启动、订阅错误、额度不足、扫描算不出（gap）都要显式记录/走现有错误响应；不沿用 `_opend_kline_tick` 的 `except Exception: pass/print` 兜底。L2 gap 属于“算不出”，保留 gap 原因，不填 0、不编 Fact。

### 3.4 L3：`read_model.stock()` 显示叠加

`stock()` 的基础数据仍是 `ctx.facts()`，只改显示出口：

1. 取 `facts = ctx.facts(level, symbol)`；若为空，走现有 `not_ingested` 返回，**不拿 live 替代正式序列**（live 只是叠加层，且 live 计算本身依赖正式 K 线种子）。
2. 用现有 `facts` 构造基础 bars；**先**用基础 bars 取得缠论结果——缠论结构只用正式收盘事实，不因 live bars 重算。结果走进程内显示缓存，不每次请求重算：
   - key = `(symbol, level, store.facts_stamp(level, symbol), config_key)`；`config_key` 由 `ctx.chanlun_config` 规范化序列化（`sort_keys`）得到，配置内容变化自动换 key。
   - 命中直接复用 `(struct, zs_detail)`；未命中才调 `chanlun.compute_with_zs(bars, ctx.chanlun_config)` 并把成功结果写入有界 LRU（最多 2000 条，线程安全，计算在锁外）。异常仍按现有 `{"error": ...}` 返回，不缓存错误。
   - 只有正式 facts 文件指纹或缠论配置变化才失效；`live_state` 更新、OpenD 开关、请求次数都不改变 key，也不清缓存。缓存不落盘；读方不得原地修改缓存值。
   - 该缓存只覆盖显示结构 `chanlun.compute_with_zs`；“复制缠论数据”的 `facts_card` 逐根回放（约 3–7 秒）仍是点按钮时才执行，不挂到自动刷新上。
3. 同一次调用取一次 `snap = live_state.snapshot()`；调用 `live_f = live_state.newer_facts(snap, symbol, level, facts[-1]["asOf"])`（**不在这里手写 `>` 比较**；该函数是“live 只取正式之后、同 asOf 正式优先”的唯一实现）：
   - 有 `live_f` 时，`display_facts = facts + sorted(live_f, key=asOf)`；没有则 `display_facts = facts`。
4. `bars` 由 `display_facts` 生成（原有 `ts/o/h/l/c` 投影同形状）；`ladder` 的 `blueUpper/blueLower/yellowUpper/yellowLower/cdBuy/cdSell` 也由 `display_facts` 生成（否则数组长度和 bars 对不上；live fact 是同 schema Fact，不需要前端新指标模块）。
5. 时间字段：
   - `asOf` / `lastBarAt` 取 `display_facts[-1]["asOf"]`（有 live 时就是最新 live bar 时间，页面时间戳与最后蜡烛一致）；
   - `lagging` / `dailyAsOf` 仍按正式 `facts[-1]["asOf"]` 调现有 `_lag_vs_daily(...)` 计算（数据完整性口径不被 live 改变）；
   - `source` 仍指向正式事实表文件；不新增 live 字段/版本字段/第二个接口。
6. 没有 `live_state` entry、OpenD 未开、worker 断开、或 live 算不出（gap）：显示完全回到正式 `facts` 原样，不显示假 bar。
7. 前端不加新接口：现有 `app.js` 在 OpenD running 时每 60 秒 `refreshPage()`，个股页刷新获取新的 `/api/stock` 序列即可重绘图表。**本轮不改前端刷新频率**（仍 60 秒；若以后要缩短刷新间隔另开计划，不混进这次）。

### 3.5 `alert_service`

- `_window()`：`rows = ctx.facts(level, sym)` 不变；取一次 `live_state.snapshot()`，调用 `live_f = live_state.newer_facts(snap, sym, level, rows[-1]["asOf"] if rows else None)`（**与 `read_model.stock` 共用同一实现，不自己写 `>` 比较**）；`live_f` 非空时取最后一条 `row = l2_out.row_of(live_f[-1])` 并入（与正式同 `asOf` 的丢弃由 `newer_facts` 统一保证），`live_ts = row["asOf"]`；否则不并入、`live_ts = None`。删除旧 `entry["raw"]` 排序取最新和手工改 `row["asOf"]` 的逻辑。
- 调用方 `app.py` 的 live 告警作用域改为 `[s for s in _watchlist_symbols() if (s, lv) in live_state.snapshot()]` 的去重票列表（全清单进入 OpenD 后正常就是全清单；缺 live 的票不推假盘中信号）。求值节奏保持每 60 秒一次，不因每根推送频繁求值。
- `alert_service` 其余规则、推送文案、去重机制不变。

### 3.6 REST 盘后流程（不变）

- `futu-rest/kline.mjs` 仍按现有抓取规则写 370 根正式 K 线；`scan.fill()` 仍只追加正式 facts；`scan.fill()` 不读 `live_state`，不合并 live，不写 `data/live`。
- 盘后 REST 写入同 `asOf` 的正式 bar 后，`read_model.stock()` 的正式优先规则使 live 不再参与该 `asOf`；扫描器、选股、缠论、RS、账本、回测只走 `ctx.facts()`，完全看不到 `live_state`。
- OpenD 与 REST 不争文件：一个只在内存，一个只写正式磁盘文件。

---

## 4. 额度与开工前置（必须实测）

两种额度是独立的，不能互相抵扣：

| 额度 | 规则 | 本次需要 | 用户已确认 |
|---|---|---|---|
| 历史 K 线额度 | 最近 7 天滚动；每请求 1 只股票占 1 个；**同一只股票不同周期只占 1 个** | 启动时历史补齐覆盖 186 只唯一标的 → 最多占 **186**，余 114 | **300**，已授权全清单启动补齐 |
| 订阅额度 | `subscribe` 按每只股票 × 每个订阅类型各占 1 个；K 线周期类型分别计数 | 186 只 × 默认 5 周期（`daily,4h,2h,60m,30m`） = **930**；当前 `extraPeriods` 全空 | 尚未实测，见下 |

1. **订阅数实测口径**：当前 `config/watchlist.json` 去重后 **186** 只；`opend_config` 默认周期 **5** 个；当前 `starred.json` 的 `extraPeriods` 全为空 → 需要 **930** 个订阅。任何新增清单成员/周期/extraPeriods 都会增加需求数，worker 启动时按真实清单现算，不写死 930。
2. **SDK 限制**：`OpenQuoteContext.subscribe(...)` docstring 注明 `len(code_list) * 订阅的K线类型的数量 <= 100`，这是单次调用分批上限；账户总额度看 `query_subscription(is_all_conn=True)` 的返回字段（`total_used/own_used/remain/...`）与富途权限档位（100/300/1000/2000 档，见 `docs/archive/富途API文档/权限与额度.md`）。两者不要混用。**历史额度 300 不代表订阅额度 300；若订阅剩余 < 930，按 §0 口径不得静默只订阅部分标的，需用户决定减少 `opend_config` 周期档位或提升订阅额度。**
3. **历史 K 线额度（已确认，不再作为阻塞问题）**：用户口径 300，7 天滚动，同股票多周期只占 1；当前清单 186 只 ≤ 300，启动时为清单每只票每周期各拉一次历史、只输出美东当天 bars。启动时记录 `get_history_kl_quota` 返回的 `used/remain`；不按 `remain < 186` 硬拒跑（同票 7 天内不重复扣，`remain` 不等于还需扣的新票数）；若 `request_history_kline` 返回额度错误则按 §3.1 输出 gap、停止后续历史补齐并继续订阅推送，不静默漏票、不编造。
4. **开工前必须先做（不改代码、不先订阅全量）**：
   - OpenD 已启动并登录；
   - 调用 `query_subscription(is_all_conn=True)` 记录 `remain` 是否 ≥ 930；不足则先停下来向用户报告缺口，让用户决定减少周期档位或提升订阅额度；
   - 调用 `get_history_kl_quota(get_detail=False)` 记录历史 K 线余额，确认可按 186 只清单补齐；
   - 实测 1 只票 × 5 个周期订阅：确认 `subscribe` 返回 `RET_OK`、回调 `CurKlineHandlerBase.on_recv_rsp` 的 DataFrame 列名、`time_key` 时区与 `bars.bar_as_of()` 的口径（特别是 `4h` 的 `K_240M` 和 `daily` 的 16:00 ET 修正）；
   - 实测一次 `request_history_kline`（1 只票 × 5 周期）：确认返回 370 根内包含当天已形成 bars、`time_key` 口径一致、同一只票 5 个周期只扣 1 个历史额度；确认历史补齐期间订阅推送不丢。
5. **`config/opend.json` 不存在时的默认值**：`opend_config.read()` 当前返回 5 个默认周期；不新增默认周期，不改写 `opend_config` 读取容错。

---

## 5. 明确删除 / 不做的内容

- 删除 `useOpenD`：`config/starred.json` 所有 `useOpenD` 字段、`read_model.starred_opend()`、`app.py` 收藏写回注入、`agents/告警配置师.md` 旧描述、相关测试断言（`test_display.py`、`test_alert_service.py`、`test_opend_kline.py`）。
- 删除 `_opend_kline_tick()` 及其每 60 秒重新抓全量历史的轮询方式；`request_history_kline` 只保留为 worker 启动时的一次性当天补齐（同股票多周期占 1 历史额度），不再保留“每 60 秒全量历史 K 线”双通道。
- 删除 `app.py::_poll_periods()` 及 adapter `--periods` 的旧周期并集算法；周期只由 `_opend_subscription_plan()` 一处产出。删除/不复活 PLAN-11 的 `RoundContext` live 注入（`_inject_live`/`with_live`）；live 合并判定只允许 `live_state.newer_facts()` 一份实现，`read_model.stock` 与 `alert_service._window` 不得各自写比较。
- 删除 `live_state` old shape 的 `raw` / `fact` 及旧 alert 读取逻辑；不创建第二个 live store；worker 内部 working map 只是未发布缓冲，不是第二个 store。
- 不接 `common/snapshot_store.py`；不创建 `data/live/`；不写 `l1-base/data/kline/` 或 `l2-compute/output/facts/`；不新增 HTTP K 线接口；不新造 dataVersion/代目录/内容指纹格式/租约/跨进程锁（缠论显示缓存只复用 `store` 现有 `(mtime_ns, size)` 文件指纹与进程内锁，见 §3.4）。
- 缠论显示缓存只做进程内跨请求缓存：不落盘、不跨进程共享、不因 `live_state` 更新失效。
- 不做跨进程共享、重启保留、回放、自动重连/自动补历史；不做 `weekly` 盘中订阅（默认周期不含 weekly）；不改前端 60 秒刷新频率；不改扫描器/选股/缠论快照/RS/账本/回测读取正式 facts 的路径。
- 不把 live facts 写进 `l2_out`；不产生 `append_facts` 调用；不对 `scan.fill()` 做任何 live 相关分支。

---

## 6. 本轮承诺边界与已知限制

- **承诺**：盘中 OpenD 推送经 L2 同公式生成当天 live facts，内存保存，页面在正式 K 线图上显示当天实时 bars/显示指标；OpenD 关闭/失败/无数据时自动回到正式图；REST 盘后正式 facts 不受影响且同 `asOf` 正式优先；`useOpenD` 彻底删除，清单全量进入 OpenD。
- **已知限制（如实写，不包装）**：
  - 服务/OpenD 重启后 live 需重新订阅恢复；恢复前页面回退正式图（不落盘所以没有持久 live）。
  - 盘中 live 数据**只用于显示和盘中告警预览**，不进任何判定、账本、回测、选股、缠论、RS；它不是可复现的历史数据。
  - 缠论显示缓存只在服务进程内：服务重启后首次打开某票某周期会现算一次；盘中刷新命中缓存（正式 facts 与配置未变），OpenD 启停与 live 更新不影响缓存；“复制缠论数据”的 `facts_card` 逐根回放仍需 3–7 秒，仅按钮请求触发。
  - 页面自动刷新仍为现有 60 秒一次（OpenD running 且页面可见时）；后端 live 按推送更新、计算节流至多每秒一次，但前端不会每秒重绘。
  - 历史正式 K 线缺失/不足的票 `scan.live_facts` 报 gap，不显示 live；新增清单成员未抓正式数据时 page 仍按现有规则无数据。
  - 盘中未收盘 Bar 的 live Fact 可能随每次推送变化，收盘后才由 REST 正式 Bar 定稿；同一 `asOf` 的官方事实一旦出现，live 不再显示。
  - 订阅额度不足、OpenD 未登录、worker 失败：显式报错、不显示 live、不静默降级为部分订阅；worker 失败/停止会同时停报价 Timer 并清空 `live_state` 与 `quote_state`（没有“K 线死了但报价还活着”的半开状态）。
  - 清单、`opend_config` 周期、`starred.json` 的 `extraPeriods` 在 OpenD 启动时读取一次生成订阅计划；运行中修改这些配置不会热更新订阅，需要关闭再打开 OpenD（UI 现有开关）才生效。报价 Timer 的 `_watchlist_symbols()` 仍按现有 60 秒读当前清单，因此清单变化对报价即时、对 K 线 live 订阅等重开——这是一条已知边界，不另建热更新机制。

---

## 7. 验证与验收（确认并实现后执行）

**契约测试**：

1. `scan.live_facts`：正式 K 线 370 根 + 当天 live bars（含未收盘更新）合并；对已收盘 live bar 的结果与同数据 `scan_history` 对应 Fact 逐字段一致；同 `asOf` 正式优先；无正式文件/空文件 gap 不编造；不产生任何文件。
2. `live_state`：`set_snapshot(next)` 后读方拿到整份新快照；未发布 working map 不出现在读方；`clear()` 后读方为空；`newer_facts(snap, symbol, level, official_last_asof)` 是唯一合并判定（同 asOf 正式优先、只取正式之后）。
3. `read_model.stock`：无 live 时输出与原正式结果等价；有 live 时仅末尾追加 live bars/显示指标，缠论结果与只用正式 facts 时完全一致；live 与正式同 `asOf` 不覆盖；OpenD 关闭/算不出回退正式；`source`/`lagging`/`dailyAsOf` 口径符合 §3.4；确认只调用 `live_state.newer_facts`，未复制比较逻辑。缠论显示缓存：同一正式 facts+配置连续两次 `stock(with_chanlun=True)` 只调用一次 `chanlun.compute_with_zs` 且返回等价；只改 `live_state` 快照不增加调用、不改变缠论结果；正式 facts 追加（`facts_stamp` 变化）或缠论配置变化后才重新计算；不同 symbol/level 分 key；异常不入缓存；不产生任何文件写入。
4. `alert_service._window`：调用 `live_state.newer_facts`（并验证与 `read_model.stock` 对同一快照返回相同 live 判定）；同 `asOf` 正式优先；无 live 不改变原有正式求值。
5. `adapter.py` 订阅契约（mock SDK，无真实 OpenD 依赖）：list 每项 `periods` 为唯一周期来源，`--periods` 已删除；按周期分批 ≤100；订阅额度不足输出 error 并非 0 退出；任意批次失败退订已订阅项且不输出 ready；输出 ready 后只对每个 (symbol, period) 调用一次 `request_history_kline`，历史记录只输出美东当天 bars；单个历史补齐失败输出 gap 不中断其他对；历史额度错误明确 gap/error 不静默跳过；回调只入队、主线程输出 JSON Lines；无文件写入。
6. 收藏配置：`starred.json` 不含 `useOpenD`；收藏写回不注入 `useOpenD`；`extraPeriods` 原样保留；`read_model.starred_opend`、`app._poll_periods`、adapter `--periods` 与旧测试断言不再存在（grep 级验收）。
7. 生命周期契约：worker 崩溃/EOF 与 `stop` 走同一清理路径（Timer 取消、`live_state` 与 `quote_state` 清空、running=false）；启动失败不留下半开 Timer；`ready.pairs` 与 `_opend_subscription_plan()` 对数不一致时不进入 running。
8. 全量既有测试继续通过；更新受影响的 `test_opend_kline.py` / `test_alert_service.py` / `test_display.py`。

**手动验收（需用户本机 OpenD 已开时）**：

1. 开 OpenD：状态 ready，全清单结果订阅数与 `query_subscription` 对得上；任一失败可见明确错误，不 partial。
2. 盘中某只票的 30m/60m 图：蜡烛图随着当天推送在 60 秒刷新/手动刷新后出现当天 bars，且时间戳、最高最低价与 OpenD/报价一致；缠论结构与只读正式图时一致（不含 live 重算）；刷新后无 live 的票仍保持正式图。
3. 关闭 OpenD：页面立即回退正式图，无残留当天 live bars；`/api/opend` running=false。
4. 盘后做一次 REST 一键拉取 + 扫描：facts 只追加正式行；之前 live 的同 `asOf` 被正式替代；扫描器/选股结果不受 live 影响。
5. 检查磁盘：无 `data/live`，`l1-base/data/kline/` 与 `l2-compute/output/facts/` 的文件数/内容变化只来自 REST 盘后流程；`common/snapshot_store.py` 无调用方变化。

---

## 8. 实施顺序（用户确认本计划后再动代码）

1. 完成 §4 前置实测（订阅剩余额度是否 ≥930、历史余额 300 对 186 只的实际扣减、回调字段、历史返回当天 bars 与时间口径）；如果实测与假设不符，先更新本计划再写代码。
2. L2：新增 `scan.live_facts`（复用 `_prepare` / `optional_metrics` / `compute_fact`），补契约测试。
3. L1：`adapter.py --mode kline` 改常驻订阅 + 订阅额度门槛 + 启动一次性历史补当天 bars + stdout JSON Lines + 退订清理；删除每 60 秒历史轮询用法；补 mock 测试。
4. L3：`live_state` entry 改 `facts` 列表并新增唯一 `newer_facts()`；`app.py` 新增单一 `_opend_subscription_plan()`、常驻 worker 管理、reader/live 线程、节流计算、启动握手、停/崩溃统一清理、跨日清理；删除 `_opend_kline_tick`、`_poll_periods`。
5. L3：`store.facts_stamp()` 统一事实表指纹；`read_model.stock()` 叠加显示层（调 `newer_facts`）并加正式 facts 缠论显示缓存（key 用正式 facts 指纹 + 配置，live 更新不失效）；`alert_service` 改读 `facts`（调 `newer_facts`）并调整 live 告警 scope；测试。
6. 删除 `useOpenD` 配置/代码/文档残留，更新 `starred.json` 与相关测试；跑全量测试与手动验收。
7. 回归确认：REST 盘后、扫描、缠论、选股、RS、账本、回测均未接触 `live_state`，`snapshot_store` 仍无调用方。

---

## 9. 需要你确认的只有两件

1. 是否按本计划执行（包括：**全清单 186 只进入 OpenD**、删除 `useOpenD`、盘中 live 只存内存且在页面 K 线上叠加、前端仍保持现有 60 秒刷新、启动时用 300 历史额度中的最多 186 个补当天 bars）。
2. 本机 OpenD 登录后的实际**订阅** `remain` 是否 ≥ 930（`query_subscription()`）；订阅额度是另一套、与历史 300 不互相抵扣；不足时请拍板是提升订阅额度还是减少 `opend_config` 周期（不自动静默缩范围）。

---

## 10. 防分叉自审（2026-12-31 补，针对“三个月后的程序员”）

自审发现的会造成两套实现/两套状态的写法，已全部在 §2–§7 收口：

| 分叉风险 | 为什么会被骂 | 收口 |
|---|---|---|
| `read_model.stock` 和 `alert_service._window` 各写一遍“live 只取正式之后、同 asOf 正式优先” | 三个月后两处判断条件漂移，页面与告警看到不同的 live | 唯一纯函数 `live_state.newer_facts(snap, symbol, level, official_last_asof)`，两处都只调它 |
| 旧 `app._poll_periods()`（配置周期 ∪ 全部 extraPeriods 并集）+ 新的按票周期 + adapter `--periods` 三处算周期 | 改一个周期/extraPeriods 要在三处对齐，必漏一处 | 单一 `app._opend_subscription_plan()` 生成 list 每项 `periods`；删除 `_poll_periods()` 与 adapter `--periods`；adapter 只消费 list |
| worker 内部 raw map 与 `live_state` 都被当成 live 数据源 | 读方可能找到 raw 自己拼，或出现两份 live 状态 | `live_state` 是唯一已发布 store；working map 只归单条 live 线程、未发布、无读方，不需要锁 |
| worker 崩溃只清 `live_state`，不取消报价 Timer/不清 `quote_state` | 页面 running 状态、报价、K 线三套状态各说各话 | OpenD 开关是单一整体状态：worker 崩溃/EOF 与 `stop` 走同一清理函数，停 Timer、清 `live_state` 与 `quote_state`、running=false；启动 `ready.pairs` 必须等于计划对数 |
| 重新引入旧的 `RoundContext` live 注入 / `with_live` / `_inject_live` | 又出现一条绕过 `read_model.stock` 的 live 读取通道 | `RoundContext` 不取 live；live 只有 `read_model.stock` 显示出口和 `alert_service._window` 告警出口，都读 `live_state.snapshot()` 后交给 `newer_facts` |
| `scan.live_facts` 另抄一遍指标/梯子/CD | 公式两份，盘后正式 Fact 与 live Fact 慢慢不一致 | `live_facts` 只共用 `scan.py` 的 `_prepare` / `optional_metrics` / `compute_fact` 和与 `scan_history` 共用的下标循环；测试断言与 `scan_history` 对应 Fact 逐字段一致；禁止直接调 `indicators.ladder`/`cd_signals` |
| 缠论显示缓存把 `live_state` 更新当失效条件，或在别处再缓存一份缠论 | 盘中每 60 秒重算同一份正式缠论，或出现两份缓存各自失效 | 唯一缓存归 `read_model.py`，key 只含 `(symbol, level, 正式 facts 指纹, chanlun_config 内容)`；live 更新/OpenD 开关不进 key、不清缓存；`facts_card` 复用同一显示缠论结果，不另建缓存 |
| 用 facts 根数或末根 `asOf` 充当缓存版本，或让调用方各自 `stat` 文件 | 同长度/同末根被修订时缓存不失效，或指纹规则出现多份 | 文件指纹只由 `store.facts_stamp()` 产出（复用 `(mtime_ns, size)`），`read_facts` 与缠论缓存共用；不新造 dataVersion |
| 两处 `asOf` 比较看似重复：L2 对正式 K 线最后一根、L3 对正式 facts 最后一行 | 被误以为同一规则两份实现 | **对象不同、各有唯一 owner**：L2 边界防“正式已收盘 K 线还重复算 live”（读 `bar_io.load_bars`）；L3 边界防“正式 facts 已入库但 live 快照未重算时覆盖正式”（读 `ctx.facts`）。两者都不是另一个的副本，分别由 `scan.live_facts` 与 `live_state.newer_facts` 单点实现，不扩散到调用方 |
| 配置/清单/extraPeriods 在旧 60 秒 tick 每轮重读，新 worker 只在启动读一次 | 行为变化未写明，三个月后有人以为改配置立即生效 | §6 明确写成边界：订阅范围在启动时快照一次，修改清单/周期/extraPeriods 需重开 OpenD；报价 Timer 仍按现有每轮读清单 |
| `get_history_kl_quota` 用 `remain < 186` 硬拒跑 | 同票 7 天内已查过不重复扣，`remain` 少但需要的新票可能仍够，误伤正常启动 | 只记录 `used/remain`；不按余额硬拒；额度错误按 gap 显式上报并停止后续历史补齐，不静默漏票 |

**剩余不是分叉、必须保留的两组独立概念**（写清理由，避免后人误合并）：

- `quote_state`（全标的实时价格快照，`get_market_snapshot` 60 秒轮询）与 `live_state`（按 (票, 周期) 的 K 线 Fact）是不同实体、不同消费者、不同更新方式；共享 OpenD 开关生命周期，但不合并、不互读。
- REST 正式 K 线/facts 与 OpenD 当天 live bars 是两种数据：前者是唯一事实源（落盘、可扫描、可回测），后者是只读内存的显示叠加层；两者只在 `read_model.stock()` 的显示层按 `newer_facts` 合并，其他任何模块不得读 `live_state`。

