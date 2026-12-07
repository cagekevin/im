# 计划：OpenD 未收盘接入

> 2026-12-07 立。接 `PLAN-周期与标的属性` 之后。
> 用户口径（2026-12-07 定）：
> - 默认所有票走 REST 收盘事实；**收藏的票配 OpenD 例外**，只追加不替换。
> - 未收盘 bar 参考已定好的周期 / 标题 / 属性架构规矩（周期名、`label`、`intraday` 都由名字推导）。
> - 频率 **1 分钟**一次；点按钮即表示用户已开 OpenD，**不做未连接检测 / 降级提示**。
> - OpenD 例外是 `starred.json` 里的**持久规则**，不是按钮现场选票。
> - 显示极简：**live 有值用 live，没有用 REST**。收盘后两边值本来一样，不做标记、不做收敛机制。
> - **live 是纯盘中临时数据，只放内存、不落盘**。重启即空，页面退回 REST 收盘事实。
>
> **四步走：① 改造旧 futu-opend 输出契约 → ② starred 例外 → ③ 1 分钟轮询 + 按钮 → ④ 前端显示。**

## 实施记录（2026-12-07）

**已落地**。实现与 Plan 的差异：

1. **live store 从 app.py 挪到独立模块 `server/live_state.py`** —— app.py 持有生命周期、
   read_model 也要读，放 app.py 会造成循环 import。owner 仍是 app.py 的轮询线程写。
2. **全局注入改成 `ctx.live_overlay` 开关**（而非 build 后一次性覆盖）——
   `RoundContext` 默认开、`build()` 内部临时关（判定/账本纯 REST）、build 后自动恢复。
   这样 `stock()`/`stock_facts()`/`recent_dates()` 等**所有**读模型入口天然全局生效，
   不漏入口；`fact_index` 仍需 `_inject_live()` 手动覆盖（它是 executor 从 REST facts 构造的独立结构）。
3. **增量路径最终改回全历史**（见 §9.3-7）：历史额度一次性成本、订阅额度持续占用；
   实测 3 票×6 周期并发 0.47 秒。`--lookback` 只作 merge 范围参数。

**改动文件**：`adapter.py`（重写）、`scan.py`（加 `bars=None`）、`data_ctx.py`（overlay）、
`read_model.py`（`starred_opend` + `_inject_live`）、`app.py`（轮询 + 开关接口）、
`live_state.py`/`opend_config.py`（新增）、`paths_l3.py`/`settings.py`（路径 + section）、
`web/app.js`（OpenD 按钮 + 设置页）。

**验证结果**：
- L2 测试 190 全过（改前改后都是 190 OK）。
- adapter 实测：3 收藏票 × 6 周期全部 370 根，stdout JSON 干净。
- overlay 单元验证：`byLevel["30m"].close` 从 REST 421.63 → live 999.99、asOf=13:47、
  CD 从无到 buy、spark 末根=999.99；底层缓存仍 421.63。
- 服务端到端：`/api/fetch source=opend` start/stop 正常；盘前 `_opend_tick` 正确跳过。
- 账本隔离：`/api/run` 前后 facts 文件 sha1 一致，events 行数不变。
- 历史额度：实测前 2 已用/298 剩余；3 收藏票全量抓取不重复扣。

---

## 零、判据：真相 vs 秩序

| 问题 | 是真相吗 | 结论 |
|---|---|---|
| 周期分钟数 / 交易时段 / ktype 枚举 | 是 | 全局唯一，OpenD 不许自带第二套 |
| 默认哪些票走 REST | 否，秩序 | 全部，基线不动 |
| 哪些票走 OpenD | 否，秩序 | 只收藏的票追加，只追加不替换 |
| 未收盘 bar 进不进 Facts | 是（账本相关） | **不进**。Facts / 判定 / 账本那根筋始终只有 REST |

**设计结论：同形、内存、不落盘。**
- **同形**：adapter 输出跟 kline 富 JSON 同构的 `bars` 数组，读取端不用写第二套字段映射。
- **内存**：轮询结果放 `app.py` 进程内存，重启即空——live 本来就是盘中临时数据，
  上次没收盘就关掉的快照已经过期，留着反而会显示旧值。
- **不落盘**：`l1_out.live_*`、`l2_in.live_doc()`、`data/live/` 全不要，少一整层。

---

## 一、第一步：改造 futu-opend 输出契约

### 1.1 为什么先改造，不是加按钮

`l1-base/futu-opend/` 是 2026-11 做的，跟现在架构已经脱节：

| 维度 | 旧 futu-opend | 现在架构 |
|---|---|---|
| 输出形态 | 8 字段 JSONL **长表**（`field` 列 + 5 个 `null` 缺口），打到 stdout | kline 富 JSON：`bars` 数组，`time_key`/`date`/OHLC/volume |
| 标的来源 | 自己读 `config.json` 的 11 个标的（**L1 自己挑票**） | 调用方传 `--list`；L3 拼清单，L1 不知道有收藏这回事 |
| 周期 | 快照没有周期概念 | 周期驱动，`FUTU_KTYPE` 枚举 + `PERIODS` 由名字推导 |
| 路径 | `futu_common.py` 自己算 ROOT / appdata | 不落盘了，适配器只管抓+输出，不拼产物路径 |
| 环境 | README 写 Windows venv `d:\.dsh\im\.venv` | 本机 Mac |

原样接上来 = **第二套数据格式 + 第二套标的来源** = 分叉。

### 1.2 三问

- **归谁**：`l1-base/futu-opend/adapter.py`（改造主体，只做抓数+输出 JSON 到 stdout）。
  **SDK 走 futu skill**：用 `uv run --with futu-api` 临时环境（已实测 10.12.7208 可用），不往全局/项目装依赖；
  skill 的 `scripts/quote/get_kline.py` 是实测过的取数路径。
- **走哪条路**：L1 内部适配器通道，脚本入口收 `--list <file>` / `--periods <逗号分隔>`（**全文统一 `--periods`，无 `--period` 单数形态**），
  跟 `kline.mjs` 同形；**接口数量不变**，不新增 HTTP 接口。
- **什么形态**：删长表/`field`/`null` 缺口 → 出 bar 富 JSON；删 `config.json` 自带标的 → 调用方传清单；
  周期由 `FUTU_KTYPE` 校验，label/intraday 由名字推导。

| 文件 | 改什么 | 理由 |
|---|---|---|
| `l1-base/futu-opend/adapter.py` | 改造主体：抓数 → JSON 到 stdout | 抓数转换是 L1 适配器的事；不落盘所以不碰路径 |
| `l1-base/futu-opend/snapshot.py` | 降级为人看工具，不当数据通道 | 表格输出程序消费不了 |
| `server/app.py` | 起子进程读 stdout → 解析 JSON → 放内存 + merge | 内存 owner 是 app.py（轮询进程） |
| `l2-compute/periods.py` / `l2_in.py` | **不改**（第二轮已砍掉原计划的 `trading_window()` 转发） | L3 的 sys.path 本就含 L2，`import scan` 已是现有模式；常量直接 import，不多造一层 |
| `l2-compute/scan.py` | **改** `scan_one(symbol, level, observed_at=None, bars=None)`：末尾加可选 `bars`，传了就用、不传才 `load_bars()` | 用户 2026-12-07 定：**不新建第二个函数**——那是分叉。只有 4 个调用方（3 测试 + 内部 1 处），位置参数在末尾，加参安全 |
| `l2-compute/indicators.py` | **不改** | 公式 owner 不动 |

### 1.3 输出形态

**删**：`FIELDS` 8 字段长表、`field` 列、`MISSING_FIELDS` 的 `null` 缺口；`config.json` 自带标的；
从 `get_market_snapshot` 取数（没有 OHLC，出不了 bar）。

**接口**：脚本收 `--list <file>` + `--periods <逗号分隔的多周期>`，**一轮一个进程、一次连接抓完所有周期**。
stdout 每行一个 JSON（跟单周期输出同构，每行自带 `period` 字段标明属于哪个周期）。

**改**：数据源换 `request_history_kline`（按周期），**每个 (票, 周期) 独立判断：没有就抓完整，有才增量**：

- **首次**（内存里没有这个 `(symbol, period)`）：抓完整序列，跟 REST 同一窗口（370 根上限，抓多少算多少）。
  **这是初始化 bars 序列，不是初始化 370 个 Fact**——抓完只算最后一根 LiveFact（见 §4.2）。
  370 根的作用：给 EMA(89) 预热（89 根之后才收敛）+ 作为后续补洞的基线。
  只有一根的话前面的 K 线全看不到，梯子/CD 没法看。
  **新增的周期（5m/15m）跟默认 6 个一视同仁**，首次都抓完整，没有"6 个周期特殊对待"。
- **之后每轮**：同样走 `request_history_kline` 请求足量（370 上限）→ app.py 端 merge 进内存：
  按 `time_key` 去重，同 key 覆盖、新 key 追加、排序。前面的 bar 不动。
  **同样只算最后一根 LiveFact**——首次和增量计算量一样，都是几毫秒。

**为什么每轮全量而不是只取 N 根**（2026-12-07 改回）：历史额度是"30 天内同票不重复扣、
同票不同周期只占 1 个"的一次性成本——多请求几根不额外扣。实测 3 票×6 周期全量 18 请求
并发 8 路 **0.47 秒**，一分钟一轮毫无压力。每轮全量彻底消除"中断丢 bar"的风险，
不需要 N 补洞。`--lookback` 保留给 merge 范围用（默认 10），但 SDK 侧统一全量。

merge 放 `app.py`（内存 owner），adapter 只负责输出这一轮拿到的数据。

> **决策门（第一步动手第一件事）**：先实测 `request_history_kline` 能否返回 OHLC 齐全的**完整 bar 序列**（接近 370 根）。
> - 能 → 按本 Plan 往下做。
> - 只能拿到零星几根或没有 OHLC → **停在这里，不带假设往下写**。用 `get_market_snapshot` 的现价去拼 bar = L2 在 L1 重算指标，违反分层；这条退路不许走。
> 拿不到就是数据缺口，如实报，不编 bar。

**输出 JSON**（adapter → stdout，app.py 读回）：

```json
{
  "symbol": "US.AAPL",
  "period": "30m",
  "fetched_at": "2026-12-07T...",
  "source": "futu_opend",
  "bars": [
    { "time_key": ..., "date": ..., "open": ..., "high": ..., "low": ..., "close": ..., "volume": ..., "turnover": ... },
    ...
  ]
}
```

- JSON 里每行带 `period`，值来自 `--periods` 里的一个，合法性由 `FUTU_KTYPE` 校验（跟 `kline.mjs` 同一份枚举）。
- `label` / `intraday` 由周期名推导，不手写第二套名字。
- `bars` 字段名与 kline 富 JSON 同名同型 → 读取端复用；窗口也跟 REST 一样（370 根上限）。
- 快照没给的字段**不写**，缺就缺；不填 0 / 不填 mock；只抓数转换，不做判断。
- **不加任何状态标记**（`closed` / `unclosed` 之类都不加）——显示端只按"有没有 live 数据"选。

### 1.4 判据

| # | 判据 | 怎么验 |
|---|---|---|
| 1 | `--list` + `--periods 30m,60m` 输出的 JSON 能逐行 `json.load` 读回，`bars` 字段名与 kline 富 JSON 一致 | 跑一次看输出 |
| 2 | adapter 只往 stdout 写 JSON，**不写任何文件**；`data/kline/` 和磁盘都不变 | 跑前后看磁盘 |
| 3 | 周期来自 `FUTU_KTYPE` 校验：枚举里的（5m/15m/1m…）能抓，不在的（`45m`）报错 | 传合法+非法周期 |
| 4 | 标的来自 `--list`，脚本自身不读 `config.json` 决定抓谁 | 删 config 标的仍能按 list 抓 |
| 5 | 输出里没有 null 假字段、没有状态标记 | 看输出 |
| 6 | 首次 `bars` 是完整序列（接近 370 根）；**输出里没有 `count` 字段** | 数根数、看字段 |
| 7 | 增量轮：最新根的字段更新，更早的 bar 逐根不变，同 `time_key` 不重复 | 两轮输出对比 |
| 8 | **补洞能力**：人为跳过几轮（模拟中断），下一轮全量请求能把中间缺的 bar 补回来，序列无空洞 | 中断几轮后看 time_key 连续性 |

---

## 二、第二步：starred 例外规则

### 2.1 三问

- **归谁**：`l3-analysis/trading_system/config/starred.json`（配置）+ `server/read_model.py`（新增 `starred_opend()`）。
- **走哪条路**：配置是 L3 的意图，由 `read_model` 统一读——跟 `starred_symbols()` / `starred_extra_periods()` **同一模具**，不新开读取入口。
- **什么形态**：对象条目加 `useOpenD: true`；字符串条目=纯收藏不动。**只追加不替换**。

```json
[
  "US.ISRG",
  { "code": "US.LITE", "extraPeriods": ["15m"], "useOpenD": true }
]
```

### 2.2 规矩

- 没标 `useOpenD` 的票 = 全 REST，行为完全不变。
- 例外**只挂收藏**：没收藏的票不许开 OpenD（收藏是"我要盯它"的信号）。
- **只追加不替换**：REST 收盘基线永远在；`useOpenD` 是"多看一层盘中"，不是"改用 OpenD 出 Fact"。
- **不要求 REST 先有**（用户 2026-12-07 定）：前端完全配置驱动，有什么数据显示什么数据。
  收藏票还没有 REST 事实也能开 `useOpenD`——OpenD 抓到就显示 live，判定那栏按 B 方案显示"无判定"、按钮不可用。
  不为了显示去造空 Fact，也不因为"没有 REST 基线"拒绝用户配置。"基线"只约束判定/账本（恒认 REST），不约束显示。
- 上次踩过的坑必须守住：`POST /api/starred` 写回要走 `starred_doc()` 原文，
  **不能**用 `starred_symbols()` 写回（会把对象压成字符串，丢掉 `useOpenD` 和 `extraPeriods`）。

### 2.3 判据

| # | 判据 | 怎么验 |
|---|---|---|
| 1 | `starred_opend()` 返回标了 `useOpenD` 的 code 列表 | 写一条读一次 |
| 2 | 纯字符串收藏条目不进这个列表 | 混写测试 |
| 3 | `POST /api/starred` 增删收藏后，`useOpenD` / `extraPeriods` 不丢 | 加收藏后读回 JSON |
| 4 | 没标例外的票，行为与改动前完全一致 | 对照 |

---

## 三、第三步：1 分钟轮询 + 按钮

### 3.1 三问

- **归谁**：`server/app.py`（起子进程 + 定时器 + 内存 store）+ `server/web/app.js`（按钮，在 `fetchBar()` 旁加一条）。
- **走哪条路**：复用现有 `/api/fetch` 通道加参数 `source=opend`，**不新开接口**（新开就是分叉）。
  REST 分支行为原样不动；OpenD 分支是"开关"语义——开 → 常驻 1 分钟一轮，关 → 停。
- **什么形态**：按钮文案"OpenD 盘中：开/关"；请求体 `{"source":"opend","action":"start"|"stop"}`；
  返回 `{ok, running}`（无 jobId，因为不是一次性任务）。

**设置页要改的东西**（放 `/api/settings` 的 `opend` section，跟 `schedule` 并列，不新开接口）：

| 项 | 默认值 | 为什么进设置 |
|---|---|---|
| 参与轮询的周期 | REST 默认的 6 个日内周期 | 用户可加减：只盯 5m/30m 可以，加 15m/5m 也可以。`FUTU_KTYPE` 校验，在枚举里就不用改代码 |
| 增量回看根数 N | 10，软上限 60 | SDK 每轮全量（历史额度不重复扣）；N 只决定 app.py merge 时覆盖末尾几根。保留此参数供调 merge 范围 |

**轮询间隔不进设置**：写死 60 秒一行常量。§七 已定"不做多档频率"，把间隔塞进设置页就是
"为可配而可配"——真要改，改代码一行，比重建一个 section 便宜。

**轮询周期集合的唯一定式**（不留两个来源打架）：

```
轮询周期 = 设置页勾选的周期 ∪ 所有 useOpenD 收藏票的 extraPeriods
```

- 默认值 = REST 默认那 6 个日内周期（`KNOWN` 的日内部分；daily/weekly 不进轮询）。
- **收藏票的 `extraPeriods` 自动并入**，不用在设置页重复勾——收藏票写了 `extraPeriods:["15m"]`
  却没在设置页勾 15m，也必须抓到，不能静默漏掉。
- 两个来源都在 `FUTU_KTYPE` 里校验，不在枚举的（45m）报错。
- 370 根上限、尽力而为、抓多少算多少，不拦不补。

**这里不能再写"`KNOWN` 里的日内周期全集"**——`KNOWN` 只有 weekly/daily/4h/2h/60m/30m，
没有 15m/5m/1m，而 `FUTU_KTYPE` 有、`extraPeriods` 也会用。按 `KNOWN` 取会让 15m 永远抓不到且不报错。

**不进设置页**：哪些票走 OpenD（`starred.json`，收藏即入口）；盘外不跑（`US_EQUITY_*` 真相层推导）；
host/port/单实例锁（运行时）；未连接检测/超时重试/多档频率（用户明确不做）；抓几根 bar（固定 370 上限）。

### 3.2 轮询行为

```
点「开」
   ↓
进程内定时器，每 60 秒一轮
   ↓
每轮现读 starred_opend() + 设置页周期 + extraPeriods  ← 配置改了下一轮生效
   ↓
清理内存 store：把不在当前 (票,周期) 集合里的键删掉  ← 取消收藏/改周期后不留旧数据
   ↓
【一轮一个进程、一次连接】起一次 adapter.py：
   adapter.py --list <tmp> --periods 30m,60m,4h,2h,15m   （逗号分隔，一次连 OpenD 抓完所有周期）
   adapter 内部 for period: request_history_kline(...) → 每行一个 JSON 打到 stdout
   ↓
app.py 读 stdout 逐行解析 → merge 进内存 store
   （每轮都请求 370 根上限，按 time_key 去重 merge；历史额度同票不重复扣）
   ↓
【轮询线程】用完整序列调 L2 公式算 LiveFact（梯子/CD/位置），只取最后一根 → 存内存
   ↓
点「关」或进程退出 → 内存清空，回到纯 REST
```

**为什么一轮一个进程，不是每周期一个**：6 个周期 = 每分钟 6 个 Python 进程，每个都 import futu SDK、
连 OpenD、握手、退出——反复建连接可能撞 OpenD 连接数限制，而且每分钟 6 次握手纯属浪费。
一次连接抓完所有周期，代价只是 adapter 内部多几个 API 调用。

- **不做 OpenD 未连接检测 / 降级提示**：用户点按钮即表示已开 OpenD。这是自己造的坏情况，不挡。
- **盘外不跑**：时段从 `US_EQUITY_OPEN_MIN` / `US_EQUITY_CLOSE_MIN` 推导，不硬编码时刻。
  常量归 `l2-compute/periods.py`，**L3 直接 import 即可**——已核实 L3 的 sys.path 含 L2、
  `read_model.py`/`app.py` 本来就 `import scan`，直接 import 常量是现有模式，不多造转发层。
- **1 分钟是用户定的**，不拍脑袋调快；不做 15 秒档。
- 单实例：已有 `flock` 锁管 app，轮询随 app 生命周期，不另造锁。

### 3.3 性能（必须算，不然内存态会出事）

| 关注点 | 量级 | 做法 |
|---|---|---|
| **内存占用** | 只抓 `useOpenD` 的收藏票。20 只 × 6 周期 × 370 根 ≈ 4.4 万根，紧凑结构 15-20MB | 可控；极端全收藏 166 只约 200MB，也能扛 |
| **抓数请求量** | 每轮 票×周期 个 API 调用，每个 max_count=1000（上限，实际返回由 start 窗口决定） | **一轮一个进程、一次连接**，线程池并发 8 路；**实测 3 票×6 周期=18 请求，0.47 秒**（最慢 0.28 秒）。历史额度同票不重复扣，全量不额外花钱 |
| **200 根 vs 370 根**（2026-12-07 实测） | 3 票 30m：200→0.609s/172KB，370→0.451s/241KB，1000→0.437s/241KB；daily：200→0.487s/172KB，370→0.511s/317KB，1000→0.924s/814KB | **取 200 不会更快**——耗时波动来自网络抖动，真正成本是请求次数（每个接口一次往返），不是根数。且窗口太小会让 EMA(89) 预热不足。当前 `max_count=1000` 是上限、实际返回由统一 start 公式控制在 280-370 根，刚好够、不多传 |
| **前端传输（真瓶颈）** | 4.4 万根 JSON 好几 MB，塞进 `/api/overview` 浏览器解析会卡 | **overview 只带算好的 LiveFact**（Fact 形状，一根的投影），完整 bars 留内存 |
| **增量 merge** | `num=1→N` 是唯一实质变化：每轮每 (票,周期) merge N 根 | 内存用 `dict[time_key]`，N 次赋值 O(N)（N≤60），同 key 覆盖、新 key 追加；**不用 list 线性查** |
| **LiveFact 计算（新增）** | 每轮每 (票,周期) 用完整序列算一次梯子/CD | 在**轮询线程**算，不在 HTTP 请求里算；20 只 × 6 周期 = 120 次/分钟 ≈ 每秒 2 次，每次几毫秒 |
| **请求内读取** | `/api/overview` 读多次会重复序列化 | 一个请求一个 `ctx`，live 数据请求内复用，不重复读、不重复序列化 |

`num=1 → N` 只改变 merge 这一项：从 O(1) 变 O(N)，N≤60，可忽略。其余不变。

**内存结构**：`dict[(symbol, period)] = {"bars": {time_key: bar}, "liveFact": ..., "fetched_at": ...}`。
`bars` 用 time_key 做键（不是 list），所以 merge 是 N 次 dict 赋值、补洞天然去重、取最新一根 O(1)。
轮询线程写、HTTP 线程读——写时换整个 `(symbol,period)` 的 reference，读无锁；**不引入缓存层**。

### 3.4 判据

| # | 判据 | 怎么验 |
|---|---|---|
| 1 | start 返回 `running:true`，stop 后 `false` | 调两次 |
| 2 | 开状态下 60 秒内内存 store 的 `fetched_at` 更新 | 看日志/接口 |
| 3 | 只抓 `starred_opend()` 里的票 | 对照配置 |
| 4 | REST 的 `/api/fetch` 行为完全不变 | 原按钮跑一次 |
| 5 | 关掉后不再更新；**进程重启后内存为空，页面退回纯 REST** | 重启看页面 |
| 6 | 盘外时段（周末/盘后）不起子进程 | 看日志 |
| 7 | 设置页改周期后，下一轮按新集合跑；间隔写死 60 秒，不在设置页 | 改完等一轮看日志 |
| 8 | 加枚举内周期能抓，加枚举外的被拒 | 改周期看日志 |
| 9 | 磁盘上不产生任何 live 文件；facts 字节不变 | 跑前后查磁盘 |
| 10 | **点「关」后页面立即退回纯 REST**——不是留着最后的盘中值 | 关按钮看页面 |
| 11 | **取消收藏 / 移出周期集合后，下一轮该 (票,周期) 从内存删掉**，页面不再显示旧盘中价 | 取消收藏等一轮看页面 |
| 12 | 一轮只起 **1 个** adapter 进程（不是每周期一个），抓完所有周期 | 数进程数 |
| 13 | 收藏票 `extraPeriods` 里的周期（如 15m）即使设置页没勾，也照抓 | 配置 15m 看日志 |

---

## 四、第四步：前端显示

### 4.1 三问

- **归谁**：`app.py`（内存 store，轮询线程写 + 覆盖 `fact_index`）+ `read_model.py`（`known_levels()` 从配置取）
  + `web/app.js`（显示）。
- **走哪条路**：一屏读模型 `/api/overview` 一次出齐；**不新增接口**；L3 不重算指标，只按状态选值展示。

**★ 接入点（最终版，2026-12-07）：build 后注入 `ctx._facts` 缓存，全局生效。**

```
页面请求造 ctx → ctx.build()  ← 此刻 _facts 是纯 REST，判定/账本照常算（B 方案）
   ↓
build 完成后：把 live fact 注入 ctx._facts[(sym,level)] 的最终行（只改内存行，不写盘）
   ↓
之后所有 ctx.facts() 调用自动拿到 live：
   fact_index（→ quote 的 close/蓝梯/位置/asOf）、cd（ctx.window）、
   spark（_card_by_level）、详情页 stock()/stock_facts()、日期轴、lag —— 全部跟着动
```

**账本那根筋不碰**：判定在 build 时已算完（纯 REST），注入发生在 build 之后；
`store.write_facts` / 账本写入走的是 build 产物，不是注入后的缓存。

**收口项 3 更新**：不新增 `row.live`、不局部覆盖 `fact_index`——payload 形状完全不变，
改的是 ctx 缓存本身。这是"除账本外全部全局"的唯一实现，没有第二套。
- **什么形态**：同名周期下，**live 有值就用 live，没有就用 REST**。live 是**跟 `Fact` 同形的 `LiveFact`**：
  梯子、CD、位置、距离都跟着盘中价动。否则 OpenD 等于白接，页面只是多了个跳动的数字。

**★ 显示归显示，下单只认已收盘事实（B 方案，必须写清，否则实施的人一定做错）**：

`quote()` 出的卡片里，"位置"和"判定"是同一张卡的两个字段。如果位置取 live、判定取 REST，
就会出现"站上蓝梯 + 应平仓"这种自相矛盾的卡，而且随盘中价来回跳。定死：

| 字段 | 来源 |
|---|---|
| 梯子 / CD / 位置 / 距离 / `asOf` | **live**（有 live 时）——整卡自洽地显示盘中最新 |
| `decisionAction` / `canOpen`（判定与按钮可用性） | **恒取 REST facts**，不取 LiveFact |

- REST 有该周期事实 → 判定照常显示，按钮可用。
- REST 没有该周期事实 → 判定显示"无判定"、`canOpen=false`，**按钮不可用**（没有收盘事实支撑就不许开仓）。
- 这样卡片内部一致、误操作被挡住；代价就一行：`canOpen` 从 REST 取，不用 LiveFact 的。

### 4.2 规矩

**LiveFact 怎么来（关键，不能省）**：

- **调 `scan.scan_one(symbol, level, observed_at, bars=bars)`**（收口项 8 已改为"加参数、不新建"）：
  给 `scan_one` 末尾加可选 `bars`——传了就用传入的 bars、不传才 `bar_io.load_bars()`。
  **只有一套实现、一个 owner**，公式还是 `ladder`/`cd_signals`/`compute_fact` 那一处。
  已核实 4 个调用方（3 测试 + `scan.py:422`）都用位置参数且只传前 3 个，加在末尾安全。
- **在轮询线程里算**：每轮 merge 完 bars 就调 `scan_one(..., bars=bars)`，结果存进内存。
  EMA 要历史收敛所以喂完整序列，但只产最后一根——不逐根算。
- **算得快**：`ladder` 是 4 个 O(n) 的 EMA（n=370 ≈ 1500 次）；`cd_signals` 的 `_hhv`/`_llv` 是 O(n·N)，
  主要成本也就几万次操作，每次**几毫秒**。120 次/分钟 ≈ 每秒 2 次，后台线程毫无压力，不会等几十秒。
- **算一次读很多次**：1 分钟算一次，页面请求几十次都只读内存结果；HTTP 线程不算指标。
- **不进 Facts / 账本**：`scan_one(..., bars=bars)` 返回的 fact 只放内存，**不调 `store.write_facts`**；判定仍只读 Facts。
- **`asOf` 的定义与实现**：live 卡的 `asOf` = **最后抓到那刻的 `fetched_at`**（这价几点几分抓的），
  **不是** bar 的 `time_key`。核实过 `Fact.asOf = last["ts"]`、`observed_at` 不进 Fact.asOf，
  所以 `scan_one(..., bars=bars)` 的 `observed_at=None` 即可；覆盖 `fact_index` 时用
  `dataclasses.replace(fact, asOf=fetched_at)` 显式改（Fact 是 dataclass，不原地改）。

**其余规矩**：

- **`known_levels()` = 配置里定义的周期**，不是"事实表里有什么"。配置 = 设置页周期 ∪ 收藏票 `extraPeriods`。
  **前端完全配置驱动、有什么数据显示什么数据**：遍历配置里的 (票, 周期)——
  有 live 用 live、没 live 用 REST、两者都没有就显示"无数据"（照实显示，不填 0、不造假）。
  **不要求 REST 先有**：用户勾了 5m 但 REST 还没抓 5m，OpenD 抓到就能显示，判定那栏按 B 方案显示"无判定"、
  按钮不可用。"恒认 REST"只约束判定/账本，不约束显示。
- 内存 store 在 `app.py`，`read_model` 从注入的对象取，**不 open 磁盘、不另开缓存**。
- 前端收到的是 **Fact 形状的投影**（梯子/CD/位置都在里面），不是完整 bars——传输不膨胀。
- **生命周期四档，都没缓存**：
  - 一直在开 → 盘中值持续更新；收盘后价格定格，OpenD 最后一轮和 REST 是同一个数。
  - 点「关」→ **立即清空整个内存 store**，页面退回纯 REST（不是"停止更新但留着旧值"）。
  - 取消收藏 / 改周期集合 → **每轮先清掉不在当前集合里的键**，不留那天的盘中价。
  - 进程重启 → 内存天然为空。
- 这四条都只做"删掉内存条目"，**不做 `fetched_at` 比较、不做收敛机制**——数据只要不属于当前会话就删，
  简单且不会有残留。用户提的"一条 if 不是机制"就是这个意思，内存态下更直接：不属当前集合即删。
- **传输给 LiveFact，不给 bars**：`/api/overview` 的 payload 里 live 部分放算好的 LiveFact（Fact 形状，
  梯子/CD/位置都在里面），完整序列不塞进响应。
- **"无数据"投影**（第二轮补定）：`quote()` 返回 None 时不丢弃，在 `read_model` 补一行
  `{symbol, level, noData: true}`；前端按 `noData` 渲染"无数据"。`quote()` 仍零改动。
- **判定日期**：直接取 `d.date`（`Decision.date`，decide.py:47），无判定时不标日期。

### 4.3 判据

| # | 判据 | 怎么验 |
|---|---|---|
| 1 | 没有 live 数据时，页面与改动前逐字段一致 | 对照 |
| 2 | 有 live 数据时，对应周期显示 **LiveFact 的梯子/CD/位置**（跟着盘中价动），不是只有现价数字 | 造一条 live 看页面 |
| 3 | 跑一次 `/api/run` 前后 facts 文件字节不变（live 不污染事实表） | 对文件做校验 |
| 4 | `/api/overview` 的 live 部分只有一根，不是完整序列 | 看响应体积 |
| 5 | 一个请求里内存只读一次（同 `ctx` 复用） | 看调用路径 |
| 6 | **B 方案**：有 live 时卡片的梯子/CD/位置/asOf 取 live，但 `decisionAction`/`canOpen` 恒取 REST——不出现"站上蓝梯+应平仓"的矛盾卡 | 造一条"位置=站上、REST 判定=平仓"的 live 看页面 |
| 7 | REST 没有该周期事实时：live 照显示，判定="无判定"、`canOpen=false`、按钮不可用 | 只造 live 不造 REST 看页面 |
| 8 | live 卡的 `asOf` 显示的是 `fetched_at`（抓取时刻），不是 bar 的 `time_key` | 看卡片时间戳 |
| 9 | 配置里定义了但 REST/live 都没数据的 (票,周期) → 页面显示"无数据"，不填 0、不跳过配置 | 勾一个从没抓过的周期看页面 |

---

## 五、完整闭环

```
【秩序层】starred.json {code, extraPeriods, useOpenD} + 设置页 {周期, N}
        ↓ read_model.starred_opend() / 设置读取              （第二步 + 第三步）
用户点「OpenD 盘中：开」→ POST /api/fetch source=opend      （第三步）
        ↓ 每 60 秒，盘内才跑；先清掉不在当前集合里的内存键（防旧值冻结）
        ↓ 周期集合 = 设置页勾选 ∪ 收藏票 extraPeriods（唯一来源，不留空）
一轮一进程：adapter.py --list --periods 30m,60m,...,15m → stdout 每行一个 JSON
        ↓ 每轮都请求 370 根上限（历史额度同票不重复扣），按 time_key 去重 merge
app.py 内存 store  dict[(sym, period)] = {bars, liveFact, fetched_at} （不落盘、无标记）
        ↓ 轮询线程调 scan_one(..., bars=bars) 算 LiveFact，只取最后一根
        ↓ 关按钮 / 取消收藏 / 重启 → 对应内存键即删，页面退回 REST
        ↓ 组装 payload 前用 LiveFact 覆盖 b["fact_index"]      （第四步）
        ↓ quote()/brief()/_watchlist() 全自动读新 index；action/canOpen 从 dec 取（恒 REST）
前端（配置驱动）：有 live 用 LiveFact 显示，没 live 用 REST，都没有显示"无数据"
        ↓ 但 decisionAction/canOpen 恒取 REST（B 方案：显示归显示，下单认已收盘事实）

──────────────────── 另一根筋，始终不碰 ────────────────────
REST 收盘 K 线 → data/kline/ → L2 Facts → L3 判定 → 账本
（LiveFact 只共用字段定义与 L2 公式，不进 Facts、不进账本）
```

---

## 六、端到端总判据

1. **决策门先过**：`request_history_kline` 确实返回 OHLC 齐全的完整序列（接近 370 根）；拿不到就停在第一步。
2. 收藏票标 `useOpenD`（**不要求已有 REST 事实**）→ 开按钮 → 每轮都抓完整序列（370 上限）merge → 页面显示 live；新增周期同样抓完整。
3. 未标记的票全程无 live 数据，页面与现在一致。
4. 任何时刻 facts / 账本不被 OpenD 数据改写（跑 `/api/run` 前后 facts 字节一致）。
5. 关按钮 / 取消收藏 / 移出周期 → **对应内存键立即删**，页面退回纯 REST；重启内存天然为空。没有"停了但留着旧盘中价"的状态。
6. `/api/overview` 的 live 部分是 Fact 形状的 LiveFact（梯子/CD/位置齐全），不是完整 bars，响应体积不膨胀。
7. LiveFact 的梯子/CD 与"用同一份 bars 走 `scan_one(..., bars=bars)`"结果一致——只有 `scan_one` 一个入口、一套公式。
8. 卡片不出现"站上蓝梯 + 应平仓"：显示字段取 live、判定字段恒取 REST（B 方案）；REST 缺事实时按钮不可用。
9. `asOf` 显示 `fetched_at`（抓取时刻），不是 bar 开始时刻。
10. 前端完全配置驱动：有数据显示数据、没数据显示"无数据"，不要求 REST 先抓。
11. 全链路没有第二套周期名、第二套标的清单；L3 不碰 L1、不读磁盘 live。

---

## 七、明确不做

| 不做 | 为什么 |
|---|---|
| 让 OpenD 写 `data/kline/` | 那是 REST 收盘事实的 store，写进去 = 事实表污染 |
| 让 live 数据进 Facts / 判定 / 账本 | 未收盘不是 Fact，账本不能记真相不支持的决定 |
| live 落盘 | 盘中临时数据，重启即空符合预期；落盘反而会显示过时的旧快照 |
| 做 OpenD 未连接检测 / 降级提示 | 点按钮即表示已开；自己造的坏情况，不挡 |
| 加 `closed` / `unclosed` 标记、取新比较、收敛逻辑 | 收盘后两边值本来一样，多余复杂度 |
| 在 `config.json` 维护第二份标的清单 | 标的来源只有一份：`starred.json` 传下来的 `--list` |
| 在 L2 / L3 引入 futu SDK 依赖 | 分层边界；L3 只起子进程，不 import SDK |
| 手写周期 label / intraday | 由名字推导，跟 `PLAN-周期与标的属性` 一致 |
| 频率做成 15 秒 / 多档 | 用户定 1 分钟，不多造档位 |

---

## 八、给下个 AI 的导览：分叉这么多，怎么不踩坑

这份 Plan 引入了几个"同形不同源"的东西（Fact/LiveFact、磁盘/内存、REST/OpenD）。
**靠注释防不住**——注释会腐烂、散落、没人读。靠这三层：

### 8.1 名字和类型让分叉显形

| 做法 | 防的坑 |
|---|---|
| LiveFact **就是 `l2_out.Fact`**，不造新类型（收口项 2） | `fact_index` 里装的是 Fact，类型不同会让 `f.asOf` 炸；防分叉靠"不写盘"，不靠造类型 |
| 只有一个 `scan_one()`：`bars=None` 时读盘出收盘 Fact，传 `bars` 时出 LiveFact | 一个 owner、一套公式；不造第二个函数 |
| 内存变量叫 `live_store`，磁盘的叫 `facts` / `kline` | 带 `live` 的不会被误传给 `store.write_facts` |

### 8.2 唯一入口，让改的人只能改对地方

| 入口 | 收拢什么 |
|---|---|
| `poll_periods()` | 设置页 ∪ extraPeriods 的并集；别处不许自己拼 |
| `prune_live(current_set)` | 关 / 取消收藏 / 改周期 / 重启 四个清理时机都调它 |
| `scan.scan_one(..., bars=...)` | 唯一公式入口；不传 bars 读盘、传了用内存 bars |

### 8.3 物理隔离，让错误写不出来

- **内存态没有 `data/live/` 目录**——下个 AI 找不到文件，自然去内存找。
- L3 看不见 L1（`sys.path`），L2 不认识 live。
- **LiveFact 没有写盘函数**——想写进 facts 表都无路径可走。

**L3 用 L2 的边界（防下个 AI 学错，2026-12-07 划清）**：

- `l2_in` 是 **L2 读外部世界的输入口**（docstring 明写：读 L1、读 L2 产物、读不到 L3），
  **不是** "L2 对 L3 输出的门"。不要为"L3 用 L2 的东西"造转发层——那是双重标准。
- L3 看得见 L2，**直接 import 是现有模式**：`decide.py`/`notify.py`/`events.py`/`read_model.py`
  全直接 `import periods`，`read_model.py`/`app.py` 还直接 `import scan`。
  所以时段常量直接 `periods.US_EQUITY_OPEN_MIN/CLOSE_MIN`，不造 `l2_in.trading_window()`。
- **但"能 import" ≠ "能自己算"**：`periods` 是真相常量/语法（直用）；
  `indicators` / `scan` 的公式**只能调 `scan_one`，不许在 L3 重写**。这条是 AGENTS.md"L3 不重算指标"的具体落点。

### 8.4 最后才是注释 + 契约测试

- 每个非常规决定旁边写 **why**（为什么 N≠1、为什么一轮一进程、为什么并集、为什么内存不落盘），
  代码里引用本 Plan 文件名，完整推演在这里。
- 契约测试只锁三条：LiveFact 与"同一份 bars 直接调 `ladder`/`cd_signals`"同结果；关按钮后内存空且无 live 磁盘文件；
  `/api/run` 前后 facts 字节不变。不测展示细节。

---

## 九、前置工作（开工前必须做完）

分两组：**确认类**是"看清楚现状"，**收口类**是"定死就不再改的契约"。
收口类不做完就动手，写到一半改一个会牵连一片。

### 9.1 确认类 —— **2026-12-07 已做完，结果如下**

| # | 项 | 结果 |
|---|---|---|
| 1 | futu SDK 环境 | ✅ `uv run --with futu-api` 可临时装真 SDK **10.12.7208**（`futu` 空壳包不行，必须是 `futu-api`）。**不往全局/项目装**，用 uv 临时环境，跟 skill 一致 |
| 2 | OpenD 连通 | ✅ PID 57256 在跑，端口 11111，`qot_logined: True`，server_ver 1011，市场状态正常 |
| 3 | K 线决策门 | ✅ 用 futu skill 的 `get_kline.py` 实测：`US.AAPL` 30m 拉 10 根，OHLC/volume/turnover **全齐**；历史模式（start 参数）也通，能拉完整序列。→ **决策门通过，按本 Plan 往下做** |
| 4 | `scan_one()` 签名 | ✅ 已核实：`scan_one(symbol, level, observed_at=None)` 内部 `bar_io.load_bars()` 自己读盘。**修复方式按用户口径——给它加 `bars=None` 参数，不新建函数**（新建=分叉）。已核实仅 4 个调用方（3 测试 + `scan.py:422`），全是前 3 个位置参数，末尾加参安全 |
| 5 | settings section 机制 | `settings.py` 只有 `schedule`/`notify` 两个 section，每个自带校验 + diff + `changedAt`；加 `opend` 是照模具加一个 `_write_opend()`，零机制改造 |
| 6 | 判定字段现状 | `read_model.py:348/1009` 的 `canOpen = bool(d and d.action=="open")`，`d` 来自 REST 判定 → **B 方案"判定恒取 REST"现状已是如此**，只要不让 live 覆盖这几个字段 |
| 7 | 前端字段表 | 显示字段：`close`/`blueUpper`/`blueLower`/`position`/`distBlueUpper`/`cd`/`spark`（app.js:815-830、2737-2745）；判定字段：`action`/`reasonText`/`canOpen`（驱动"模拟开仓"按钮 1012 行 + 汇总计数 1968 行） |
| 8 | 测试基线 | ✅ **190 tests, OK, 7.9s**——上一份 Plan 记的 2 条 notify 失败现在不红了（telegram HTTP 400 被捕获为日志） |
| 9 | 判定日期补丁 | 收口项 10 一起定：判定那栏标 REST 事实日期，不跟 live 的 `asOf` 混 |

### 9.2 收口类 —— **2026-12-07 全部定死**

| # | 收口项 | **定值** |
|---|---|---|
| 1 | adapter IO 协议 | `--list <file>`：跟 REST 完全同形 `{"symbols":[{"code":"US.AAPL"},...]}`（app.py:435 现成模具，直接复用）。`--periods 30m,60m`。stdout 每行一个 JSON：`{symbol, period, fetched_at, source, bars}`；无 `count`、无状态标记 |
| 2 | LiveFact 类型 | **就是 `l2_out.Fact`**（`fact_index` 里装的是它，`executor.py:389`），**不造独立 dataclass**——否则 `f.asOf` 访问炸。区别只在来源（内存 bars）和生命周期（不写盘），不在类型。§8.1 原写"独立 dataclass"作废 |
| 3 | overview payload 结构 | **不新增 `row.live`**；组装前用 LiveFact 覆盖 `b["fact_index"][(sym, level)]`，payload 形状不变，`quote()`/`brief()` 零改动 |
| 4 | `starred.json` 的 `useOpenD` | 对象条目 `{"code":"US.LITE","extraPeriods":["15m"],"useOpenD":true}`；字符串条目=纯收藏；字段名 `useOpenD` 定死；写回走 `starred_doc()` 原文 |
| 5 | 设置页 `opend` section | 存 `config/opend.json`（照 settings 模具），字段 `periods`（数组，默认 REST 那 6 个日内周期）、`lookback`（整数，默认 10，软上限 60）。间隔不进配置（写死 60 秒） |
| 6 | 唯一入口签名 | `poll_periods()` → 返回周期数组（设置页 ∪ 收藏 `extraPeriods`，`FUTU_KTYPE` 校验）；`prune_live(current_set)` → 删掉内存里不在 set 里的键。两个都在 app.py |
| 7 | 线程模型 | 轮询线程写、HTTP 线程读；写时构造新 `dict` 整体换 reference，读无锁；不引入缓存层、不加细粒度锁 |
| 8 | 公式入口 | **改 `scan_one` 加 `bars=None`**（不新建函数=不分叉）；不传读盘、传了用内存。4 个调用方已核实安全 |
| 9 | B 方案字段来源 | 显示字段（close/蓝梯/黄梯/position/dist/asOf/cd/spark）经 `fact_index` 覆盖自动取 live；判定字段（action/reason/reasonText/canOpen）从 `dec` 取，**结构上就不可能混** |
| 10 | "无数据"/"无判定" 显示 | 有 live 无 REST 事实：显示 live 值，判定栏显示"无判定"、`canOpen=false`、按钮禁用；判定栏另标 REST 事实日期（如"判定基于 12-06 收盘"），不跟 live 的 `asOf` 混；配置有但两样都没有 → "无数据"，不填 0 |
| 11 | 边界行为 | adapter 返回空 bars → 当轮跳过该 (票,周期)，**不删旧内存值**（下轮 N 根能补）；连续失败不报警不降级（用户口径：点按钮即已开 OpenD）；字段不全 → 缺的不写，Fact 对应字段放 `None`，前端显示"—"，不补数 |

**收口完成。** 2026-12-07 第二轮又补定 7 处（之前漏的 + 内部打架的）：

| # | 之前没定/打架的 | **定值** |
|---|---|---|
| 1 | adapter 怎么知道首次全量 vs 增量 | `--list` 文件里带标记：`{"symbols":[{"code":"US.AAPL","full":true},...]}`——`full:true`=首次抓 370，`false`/缺省=增量抓 N。**app.py 决定，adapter 照做**（L1 不判断）。仍是一轮一个进程、一份 list |
| 2 | `scan_one` 的 `observed_at` 传什么 | 核实：`Fact.asOf = last["ts"]`（bar 时刻），`observed_at` 只进 `Signal.observedAt`，**不进 Fact.asOf**。所以调用时 `observed_at=None` 即可；live 卡要显示 `fetched_at`，在覆盖 `fact_index` 时**显式 `replace(fact, asOf=fetched_at)`**（Fact 是 dataclass，用 `dataclasses.replace`，不原地改） |
| 3 | `known_levels()` 的配置怎么进 ctx 不重复读盘 | 挂到 `RoundContext`：新增 `ctx.opend_periods`（只读属性，从 `config/opend.json` 读一次，跟现有 `_watchlist_raw` 一个模具）；`known_levels(ctx)` 从它取，不每次读盘 |
| 4 | "无数据"显示 vs "quote() 零改动"矛盾 | **改 `brief()`/`_watchlist()` 的过滤，不改 `quote()`**：`quote()` 返回 None 时不再丢弃，而是在 `read_model` 里补一行"无数据"投影（symbol + 配置周期 + `noData:true`），前端按 `noData` 渲染。`quote()` 本身仍零改动 |
| 5 | `l2_in.trading_window()` 转发多余 | **砍掉**：核实 `_boot_trading.py` 的 sys.path 本来就含 L2，`read_model.py:34`/`app.py:40` 已 `import scan`——L3 直接 import `periods.US_EQUITY_OPEN_MIN` 是现有模式，不违规。为两个常量加转发层才是"为可配而可配"。§1.2 文件表那行删掉 |
| 6 | 判定日期从哪取 | `Decision.date`（`decide.py:47`）就有，判定栏直接显示 `d.date`，不用从 fact 拼。无判定时显示"无判定"、不标日期 |
| 7 | app.py 起子进程命令 | 写死 `uv run --with futu-api python <adapter_dir>/adapter.py --list <tmp> --periods <...>`；路径经 `l2_in.adapter_dir("futu-opend")` 取，不硬编码。uv 首次装包几秒（已缓存则秒起），每分钟一轮可接受 |

### 9.3 第三轮补定（开工时撞到的前置遗漏）

| # | 之前漏的 | **定值** |
|---|---|---|
| 1 | **ktype 从哪来**（开工第一步就卡住） | **周期名是唯一真相；两套编码各自由名字推导，不互相 import**：REST 的 `periods.mjs` 用 `FUTU_KTYPE` 数字表（API 要数字）；OpenD 的 `adapter.py` 用 SDK 的 `KLType` 常量，按名字推导（`30m`→`K_30M`、`2h`→`K_120M`、`4h`→`K_240M`、`daily`→`K_DAY`…），**不手写第二张名单、不读 JS 文件**。映射不了就报错。已核实 SDK 自带完整 `KLType`（含 K_120M/K_240M），skill 脚本 `get_kline.py` 就是这么用的 |
| 2 | adapter 拿不到数字的"富途支持哪些周期"名单 | **不需要**——名单归 L3（设置页 ∪ extraPeriods），adapter 只校验"名字能否映射成 KLType"。L1 不挑周期、不挑票，跟 REST 的"收到什么抓什么"一致 |
| 3 | **SDK 调用签名 + 取最近 N 根的正确姿势**（开工看 skill 脚本才发现） | `request_history_kline(..., max_count, ...)` → 三元组；`max_count` 是"从 start 往后最多给几根"，**不是"最近的几根"**。设 370 会拿到最早的 370 根（半年前的数据，实测踩过）。按 skill `get_kline.py` 的用法：**`max_count=1000`（SDK 单次上限），`start` 用统一公式 `int(周期分钟数 × 370 / 390) + 5` 天（所有周期同一公式，无分支），从返回里取最后 370 根**。实测 5 个周期 last 全对齐 REST 的 12-04。复权 `AuType.QFQ`、`session=Session.NONE` |
| 4 | **`start` 怎么算**（首次要 370 根） | 按周期覆盖天数算：用 `periods.minutes(level)` × 370 ÷ 390（每天交易分钟）× 1.8（周末/节假日余量），够覆盖即可；`end` = 今天。拿到多少算多少，不够不补。不去精确对齐交易日——尽力而为，跟 REST 口径一致 |
| 5 | **OpenD 历史 K 线稀缺额度** ⚠️ | AGENTS.md：新标的首次查历史 K 线扣 1 额度（总 300、约一月恢复）。开工前实测用 `US.AAPL` 查了两次历史（是否已扣未知）。**用户 2026-12-07 已授权查收藏里的票**（`US.ISRG`/`US.COHR`/`US.LITE`），实测标的只用这三只，不加新的 |
| 6 | **N 怎么传给 adapter**（开工又发现的参数缺口） | `--lookback <N>`（整数，默认 10，软上限 60，跟设置页 `lookback` 同一个值）。app.py 每轮从 `config/opend.json` 读 `lookback` 传进去。**改回 A 后语义**：不再是 SDK 拉几根（SDK 统一拉 370），而是 app.py merge 时覆盖末尾 N 根补洞用——adapter 可以不要这个参数，但保留给 app.py 决定 merge 范围 |
| 7 | **增量轮走哪条 SDK 路径** —— **最终改回 A（全历史）** | 曾定 B（实时订阅），研究 skill 官方口径后推翻：**统一走 `request_history_kline`**，首次和增量都用同一路径，每轮请求足量（370 上限），app.py 端 merge 取需要的部分。理由：① 历史额度是**一次性成本**（30 天内同票重复请求不累计、同票不同周期只占 1 个）——实测 3 票 6 周期 = 3 个额度，剩余 298；② 订阅额度**持续占用**（每票每 SubType 占 1 个，不足 1 分钟关连接不释放）——我们一轮一进程每轮重订阅会叠加，3 票×6 周期=18 个常驻；③ 每轮全量彻底消除"中断丢 bar"。**性能实测**：3 票×6 周期=18 请求，并发 8 路，**0.47 秒**（最慢 0.28 秒），一分钟一轮毫无压力。`--lookback` 不再是 SDK 拉几根，改成 app.py merge 时覆盖末尾几根补洞用 |
| 8 | **官方口径**（skill 文档） | `get_kline.py` 给了 `--start`/`--end` 就走历史、没给才走订阅；API_LIMITS 明写"调用 `request_history_kline` 前先 `get_history_kl_quota` 检查"。历史=一次性额度，订阅=持续额度——这是选 A 的官方依据 |
| 9 | **time_key 形状差异**（改 adapter 时实测发现） | REST 富 JSON 的 `time_key` = **UTC 毫秒整数**（实测 `1785864600000`、`time_zone:-4`）；OpenD SDK 返回的 `time_key` = **美东本地时间字符串**（`'2026-12-04 16:00:00'`）。`bar_as_of`（L2）按毫秒做 `ms/1000`，传字符串会炸。**归一化归 L1**：adapter 用 `zoneinfo.ZoneInfo("America/New_York")` 把美东字符串转 UTC 毫秒，输出跟 REST 同形；L2 不改、不 import L1 |
| 10 | **bars 内部形状**（`scan_one` 加 bars 时） | `compute_fact` 要 `ts` 字段（`bars[-1]["ts"]`），而 L1 富 JSON 只有 `time_key`。`bars.load_bars()` 经 `bar_as_of` 生成 `ts`。**app.py 调 `scan_one(bars=...)` 前要先把 adapter 的 bars 转成内部形状**——复用 `bar_as_of`（L2 owner，L3 可直用）：`{"ts": bar_as_of(b, level), "open/high/low/close": ...}`，不做第二套转换 |

**为什么这不是分叉**：两套编码是数据商自己两套接口的产物（REST 数字 ktype / OpenD SDK 字符串 KLType），
不是我们造的两份判断。共同上游是周期名，两边都从名字推导、都不手写名单。

### 9.4 第四轮排查（顺着执行路径逐项核对代码才发现）

| # | 之前假设错的 | **定值** |
|---|---|---|
| 1 | **bars 形状**：内存定了 `dict[time_key]`，但 `compute_fact` 用 `bars[i]`、`bars[-1]["ts"]`、`closes[max(0,i+1-250):i+1]`——要的是**有序 list**，dict 传进去会炸 | 内存结构改成 `{"bars": [bar,...]有序list, "index": {time_key: pos}}`。merge 时按 index 覆盖或 append（O(N)）；**传给 `scan_one(bars=...)` 的是有序 list**，dict 只做去重索引 |
| 2 | **CD 字段来源**：`quote()` 的 `per[lv]["cd"]` 来自 `ctx.window_hits()` → `ctx.window()` → `ctx.facts()` 最后 `bars_per_5_days` 根（data_ctx.py:209-243），**不是 fact_index** | **作废局部补丁**，走下方"全局缓存注入"——注入后 `ctx.window()` 自动读到 live 最后一根，CD 跟盘中动，窗口口径仍是 `bars_per_5_days` 唯一实现 |
| 3 | **spark 来源**：`_card_by_level()` 的 spark 来自 `ctx.facts(lv,sym)` 的最后 N 根收盘（read_model.py:279-295），也不在 fact_index 里 | **用户定 B + 全局注入**：作废 `_card_by_level` 局部补丁，走缓存注入后 spark 自动跟 live 动，详情页图/快照页也一起动——这就是用户要的"除账本外全部全局" |

**替换范围铁律（用户 2026-12-07 定）：除账本/判定写入外，全部全局替换。**

- **全局生效**：`ctx.facts()` 读到的任何地方都拿 live——观察台/信号池卡片、`fact_index`、
  CD（`ctx.window()`/`window_hits()`）、spark、详情页 `stock()`/`stock_facts()`、快照页、日期轴、lag。
  只有 `useOpenD` 的收藏票有 live 数据，所以替换天然只发生在那些票上，不需要范围判断。
- **不碰**：`executor.build()` → `decide()` → `store.write_facts` / 账本写入。
- **实现（零分支）**：`ctx.build()` **先**跑完判定/写账本（此刻 `_facts` 还是纯 REST），
  **build 完**再把 live fact 注入 `ctx._facts` 缓存（覆盖最后一根）。
  之后所有 `ctx.facts()` 调用自动拿到 live——不再需要 §9.4 第 2/3 条里那些"在 quote 里包一层"、
  "在 _card_by_level 里换 rows 最后一行"的局部补丁，**全部作废**。
- **注入要改两处形状**（核实 `data_ctx.py:193-204` / `executor.py:389`）：
  1. `ctx._facts[(sym,level)][-1]` → 换成 live 的 **dict 行**（`ctx.facts()` 返回 dict 列表，
     docstring 明写"不许原地改"，用新 dict 替换列表末元素、不要原地赋值）
  2. `b["fact_index"][(sym,level)]` → 换成 live 的 **`Fact` dataclass**（`scan_one(..., bars=bars)` 返回的那个，
     asOf 用 `dataclasses.replace(fact, asOf=fetched_at)`）
  只改一处会漏：`fact_index` 管 quote 的显示字段，`_facts` 管 CD/spark/详情页/日期轴。
- 只改内存、不写盘。

**教训**：第九节前三轮是"按 Plan 自查"，这轮是"顺着代码执行路径核对数据实际从哪来"——
才发现 `fact_index` 只覆盖显示字段的一部分，`cd` / `spark` 走的是 `ctx.facts()` 另一条路。
**以后前置排查的标准：逐个字段追到它的真实数据源，不是看它在哪一层被组装。**

---

---

## 十、实施后自查发现的 bug（2026-12-07，已全部修复并验证）

**验证**：`GET /api/opend` start→running:true / stop→running:false / 2 秒后仍 false；
190 tests OK；JS/Python 语法 OK。

| # | 问题 | 修法 |
|---|---|---|
| 1 | `lookback` 读了但没用——全历史 merge 后这个参数悬空，设置页显示无效项 | 删掉设置页的 `lookback` 项、配置字段、adapter/app 里相关读取；只留 `periods` |
| 2 | 前端按钮状态不持久——页面刷新后服务在轮询、按钮却显示"关" | 加 `GET /api/opend` 返回 `{running}`，前端初始化时查一次；stop 按钮也用它 |
| 3 | 周末也会跑——时段判断只比 09:30-16:00，周六 10:00 在窗口内 | 加 `datetime.weekday() >= 5` 判断，周末直接跳过 |
| 4 | stop 后轮询可能复活——`_opend_loop` 在 tick 后重新拿锁设新 Timer，恰好用户点了 stop 会把新 Timer 设回去 | Timer 回调里带 generation token：stop 时递增，`_opend_loop` 检查 token 不匹配就不设下一个 |
| 5 | `_opend_start()` 立即 `_opend_tick()` 在锁外——快速连点可能并发两个 tick | start 时把 tick 和 Timer 设置放在同一个锁内，并用 token 防重入 |

## 十一、遗留的债（记录，不在这轮解决）

1. **本机 futu SDK 环境** —— 写 Plan 时不猜，第一步实施时实测：装在哪、能否 import、OpenD 是否返回所需 bar。
2. **OpenD GUI 需用户自己启动登录** —— 机器管不了，如实记录。
3. **`snapshot.py` 的旧表格输出** —— 保留给人看，但不再当数据通道；确认没有其他地方依赖它。
4. **bar 字段可能不全** —— OpenD 若只给部分 OHLC，缺的字段不写，前端按缺口显示，不补数。
5. **序列长度可能不到 370** —— 按实拿到几根算几根（就是 `len(bars)`，不设 `count` 字段），不补数、不拿 REST 拼。
