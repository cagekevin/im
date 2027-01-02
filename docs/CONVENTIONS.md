# 项目编码与架构约定规范（`CONVENTIONS.md` 结构化整理）

本规范指导跨任务的编码实现与架构维护，遵循**单一真源**原则：架构约定以本规范为准，随讨论与代码演进实时覆盖更新，不保留并存旧版本。日常执行方式见根目录 `AGENTS.md`，具体任务方案见 `docs/plan/PLAN-<编号>-<日期>-<主题>.md`。

**架构上需要解释的东西，必须写进来。** 做了取舍（为什么不走另一条路、为什么不复用旧入口、为什么按这个身份记而不是那个）就要留下理由，否则下个 AI 只看到结果、看不到边界，迟早把"暂时不看"改回"彻底放弃"这类反向操作。写法：完整理由只写在 owner 文件那一处，其余涉及的文件留一行交叉引用指向它——同一段理由散落多处等于没有。一项设计若属于新概念，owner 还要登记到本文 4.2。这不是写文档凑数，是让代码自己说清"为什么"，让读它的人不用猜。

---

## 1. 架构分层、可见性与总口规范

### 1.1 层级与可见性边界

* **三层归因**：数据异常归 L1、算法异常归 L2、决策/判定异常归 L3。
* **`sys.path` 强制约束**：由 `_boot_*.py` 设置搜索路径。层间源码依赖保持单向，源适配器目录不加入共享路径；同进程加载 L2 后，L1 根模块可见。

| 层级 / 目录 | 可见范围 | 不可见范围 | 核心职责边界 |
| --- | --- | --- | --- |
| `common` | 仅自身（叶子节点） | 全部其他层 | 通用基础能力 |
| L1 `l1-base` | 仅自身 | L2、L3、`common` | 抓数与原始数据接入 |
| L2 `l2-compute` | L1（经由 `l1_out`） | L3 | 指标与事实计算，**不下结论** |
| L3 `trading_system` | L2 | **L1** | 决策判定与账本/服务，**不重算指标** |

* **独立 Agent 不进运行时**：`agents/` 是独立 Agent 区，`agents/scripts/` 的离线工具只调用项目内的 owner 与已落盘数据，不修改运行时文件，不进 L1/L2/L3 运行时链路、不进判定/账本；Agent 私有原始数据放 `agents/data/`，离线分析产物放 `agents/output/`；完整约定见 §1.4。
* **兄弟隔离**：父目录 `l3-analysis/` 不加入任何 `sys.path`，各兄弟线之间互不可见。
* **向内/向外门禁**：
  * `l2_in` 是 L2 读取外部世界（L1 及 L2 既有产物）的输入口，**不可读取 L3**，也不作为 L2 向 L3 输出的门。L3 直接 import 下层属于既有合法模式。
  * **能 import ≠ 能自行计算**：L3 可直接使用 `periods` 的常量与语法；交易判定使用 `scan_one` 的事实；离线研究可复用 `indicators` 的公式。缠论计算通过 `chanlun.compute` / `compute_with_zs` 与 `chanlun_screen` 的投影入口，严禁在 L3 重写公式或直接碰 `chanlun_core`。
  * 新建转发层或新规则前，先核查仓库同类文件现有实现；若与现有模式冲突，则不新建。
* **结构优先于文档**：落实一条规则的优先级是 **结构 > 入口/类型 > 唯一产出点 > 扫描 > ADR**。规则若只能靠 ADR 或测试维持，就还没做完——能升级为类型/入口/唯一产出点的必须升级；ADR 只记录"为什么"，不当完成标准。
  * 实例：`FactView` / `Quote` / `StockPage` 用 `frozen dataclass`，少一个块或原地改都在构造时报错；`quote` 唯一构造器；常量只留一个 owner。

### 1.2 每层唯一总输入与总输出

| 层级 | 总输入口 | 总输出口 |
| --- | --- | --- |
| L1 | 各数据源适配器 | `l1-base/l1_out.py`（Python）+ `paths.mjs`（JS） |
| L2 | `l2-compute/l2_in.py` | `l2-compute/l2_out.py`（产物读写） |
| L3 | `trading_system/data_ctx.py`（读）+ `decide.py`（判定） | `ledger/writer.py`（写） |

* 绕过总输入/总输出口属于违规，受 `TestNoHardcodedPaths`、`TestOneOwnerPerFile`、`TestDataComesFromOnePlace` 自动化守卫约束。

### 1.3 周期独立：每个周期一条自洽的交易链

**每个周期是独立的，不跨周期。** 一条交易链——CD 入池 → 站上蓝梯买 → 跌破下沿卖——在同一个周期内闭环：30m 的入池、开仓、平仓只看 30m 自己的 K 线与指标，不引用日线/周线的任何判定。周线、日线、2h 各有各的链，互不参照、互不拖连。这是周期独立的意思，不是单指"新鲜度各看各的"。

由此两条禁令：

- **禁止跨周期广播状态**：一个周期的数据状态（如某周期"过期"）不得合并成"整轮"状态去限制别的周期开仓/平仓。周线的数据停在哪、判成什么，与 30m 该不该平仓无关。
- **过期判定按周期自己的节奏**（已毕业：2026-12-12 删掉 `market_stale` 统一阈值闸门，结构已保证）：未走完的周期是正常状态，不是数据过期——周线一周一根，本周还没出线、最新 Bar 停在上一周，本就如此。不得用统一的绝对天数阈值套所有周期：同一个天数对 2h 是过期，对周线可能只是还没到出线的时候（2026-12-12 用户定）。判旧的唯一手段是 `lagging()` 比同批 Bar 的时间先后，不判"距今几天"。

### 1.4 独立 Agent 离线工具（`agents/scripts/`）

`agents/scripts/` 是独立 Agent 的离线工具区，不属于运行时组件：只调用项目内的 owner 与已落盘数据，输出事实/统计，不修改运行时文件。独立 Agent 与网站运行时的数据/产物边界：`agents/data/` 放 Agent 私有原始数据，`agents/output/` 放 Agent 离线分析产物；L3 运行时不得读取或写入这两处目录。

| 约定 | 具体要求 | 违反的后果 |
| --- | --- | --- |
| 不动项目文件 | 不修改 L1/L2/L3 源码、`config/`、账本、`state/`、`snapshots/`，不写 `l1-base/data/`、`l2-compute/output/`。允许写盘仅限独立 Agent 私有目录：`agents/data/`（显式抓取/下载的原始数据）与 `agents/output/`（离线分析产物），均已 gitignore | 工具变成第二套数据生产者，项目状态被旁路改写 |
| 只调用，不复制 | 公式复用 `l2-compute/indicators.py`；本地数据走 `l2_in`；运行时路径走 `l1_out`，Agent 私有路径走 `_boot_agents.DATA_DIR` / `_boot_agents.OUTPUT_DIR`；筛选器口径复用 `scanner_expr.py` 与 `config/scanner_fields.json` / `scanner_presets.json` / `scanner_labels.json`。不另抄一份公式/字段映射/预设/清单 | 同一口径两处实现，改一处漏一处 |
| 依赖单向 | 附属工具可以 import 项目只读模块；L1/L2/L3 运行时不得 import `agents/scripts/`，不进判定/账本/调度 | 运行时依赖离线脚本，链路反向耦合 |
| 数据隔离 | 只读项目已落盘数据（本地 kline、`rs-history/`、`rs/` 投影、`market-health/`、`market-breadth/` 等），不联网抓数、不写回源数据；Agent 自有背景数据与回测冻结数据放 `agents/data/`。数据口径与局限写在对应 SOP（回测 → `agents/回测分析师.md`；技术面/选股/赔率主手册 → `agents/技术分析师.md`；筛选器字段口径细节 → `agents/技术分析师-筛选器参考.md`） | 抓数与分析混在一起，真相源被污染 |
| 只出事实，不下结论 | 输出事实/统计/候选行，买卖判断、仓位、账本归 L3 模型按 SOP 做；工具里不写信号定性或账本写逻辑 | 判断被编译进代码，绕开 SOP |
| 写类工具不适用 | `fetch_context.py`（抓背景数据落盘 `agents/data/context/`）、`backtest.py --fetch`（下载/校验回测冻结数据落盘 `agents/data/backtest/`）、`alarm.py`（写富途到价提醒）、`facts_card.py --fetch`（显式加 `--fetch` 时复用 L3 `executor.fetch` 调 L1 `kline.mjs` 补 K 线，默认不带该参数仍只读）、`download_rs_history.py --rebuild`（从真相源重投影 `rs/`）、数据同步适配器是数据/配置写入的正式入口，各有自己的约定 | 把只读约定套到写入入口，责任混乱 |

完成标准：新增或修改 `agents/scripts/` 下工具后，被修改的文件只有独立 Agent 私有目录（`agents/data/` 与 `agents/output/`）；删掉该脚本不会影响任何运行时链路。

---

## 2. 防分叉结构与数据/交易隔离原则

### 2.1 防分叉三层机制（重结构，轻注释）

针对同形不同源对象（如 `Fact` 与盘中实时事实、磁盘与内存、REST 与 OpenD）：

1. **名称与类型区分**：语义不同的对象通过清晰命名或类型区分；若类型相同则复用同一结构（例如 `fact_index` 存放 `Fact` 时不另造 `LiveFact` dataclass，差异体现在来源与生命周期）。
2. **单一入口演进**：优先修改既有函数而非新建函数；扩展能力时增加可选参数（如 `scan_one(..., bars=None)`）。
3. **物理路径隔离**：禁止创建 `data/live/` 目录或写盘函数，从结构上消除错误写入路径。
4. **一进一出**：每项新增必须同时删掉对应的旧实现。不留别名（`old = new`）、不留双表、不留第二入口、不留旧请求；删不掉就不加——找不到可删项说明它可能是重复概念，先停下重新归谁。
5. **配置原子写统一走 `atomic_json.write_json()`**：先写 `.tmp`（名字带 pid）→ `fsync` → `os.replace` → 回读；`os.replace` 必须在锁的临界区内（锁只包写不包读）。禁止各模块另写一份 tmp + replace。

### 2.2 显示与交易判定的严格隔离

* **盘中数据仅限显示**：盘中实时快照仅可覆盖 `quote()` 投影出的价格/涨跌/位置/距离，**严禁进入判定逻辑与账本记录**。
* **判定认源与显示驱动**：
  * 判定层恒定认 REST 数据。
  * 显示层按**实际数据**驱动（`known_levels()` = `KNOWN` ∪ 事实表周期（计划 view 明确追加 5m 能力））：有数据则展示，无数据则显示 `"无数据"`。配置（`extraPeriods`）只决定抓哪些，不决定显示哪些——勾了但没抓到就显示"无数据"，不补假数据；抓到了即使没勾也显示。

* **结构隔离而非分支判断**：通过结构隔离实现差异，不在 `quote()` 内部做模式分支。
* **价格/涨跌/位置/距离走快照，列表/判定梯子数值/CD 恒 REST**：显示层的价格与涨跌由 `quote()` 从 `RoundContext.quotes` 叠加（`quote_state` 计划票实时快照、不按周期）；**位置与距离用实时价 + REST 梯沿重算**——但**整段计算归 L2**：L3 调 `scan.project(fact, price)`，把"价"和"事实"递过去、把结果拿回来，**不自己比较梯沿、不选基准、不算百分比**。这样"价落在蓝梯哪一段"的知识只有 L2 一份，L3 只搬运，分层不破。列表与正式判定的梯子上下沿数值和 CD 恒走 `ctx.facts()` / `window_hits()`；图表预览另见下条。代价：梯沿本身盘中会漂移，用收盘梯沿 + 现价判出的位置有偏差，收盘归位（2026-12-10 用户确认接受）。动作始终认 REST decision，不随盘中价改。
* **图表盘中预览（PLAN-42）**：OpenD 订阅需求由 `_opend_subscription_plan()` 仅取已经启用且属于 Watchlist 的注册剧本；L1 常驻 worker 订阅后取最近 60 根、持续推送；L2 `scan.live_facts` 用既有正式原始历史预热，计算临时 facts，绝不写表。`live_state.merge_facts` 只合并正式末根之后的临时 facts（正式优先）；`read_model.stock` 用合并后的 bars 算显示缠论/MACD，复制 AI fact card 仍正式。无正式 5m 时只显示实际临时窗口，盘后 REST 同步仅给计划票追加 5m 正式历史，不改变默认六周期及正式筛选范围。
* **快照单一访问口**：`ctx.facts()` 恒为纯 REST；`RoundContext.quotes` 是唯一读 `quote_state` 的快照入口，只有 `quote()` 消费它做显示投影，判定/账本/窗口都够不到。`with_quotes` 默认 `False`，只有显示入口显式 `True`；构造时取一次快照，一屏同一时刻。OpenD 开关只服务于剧本中心：开启时只订阅已开启盘中关注的注册计划票并让剧本中心每 15 秒自动刷新；关闭时停止订阅，其他页面不做周期自动刷新。

### 2.3 过度配置克制原则

* 仅当用户会**随时调整**的参数才进入设置页；变更频率极低（如一年一次）的参数直接写死在代码中，避免为可配而可配。

### 2.4 接口、字段与命名的收口规范

接口契约、数据流字段、同物异名、配置与状态文件、周期、落盘产物六份对照表记录当前状态的唯一台账；本节约束后续改动，发现不一致按债务登记（`governance/tools/debt.py`），不新增别名或双写兼容绕过。

- **接口契约**：HTTP 路由的请求、响应、错误码以 `docs/接口契约对照表.md` 为准。前端实际读取的字段是 Web 响应的契约，前端不消费的后端字段属于多余字段。新增或修改路由、响应字段、错误码必须同步更新对照表与测试。`factsCard` / `factsPrompt` 是给外部 AI 的实时数据块，整块保留，不按网页前端字段裁剪。
- **数据流与字段**：每个响应字段都能沿 `owner → data_ctx/read_model 投影 → API 响应 → 前端读取` 追溯到唯一来源和消费者，登记在 `docs/数据流与前后端字段对照.md`。不留无前端消费者的响应键，不另做第二套读模型，不绕过 `ctx.facts()` 读取原始 K 线。
- **命名**：同一实体或同一值在代码和 API 只有一个 canonical 名字，现行词表与跨层投影 owner 见 `docs/同物异名清单.md`。外部数据字段、外部协议与外部 AI 冻结字段保持其外部名字，不与内部命名混用。
- **配置、周期与产物**：配置、凭据与运行态文件见 `docs/配置与状态文件对照表.md`；周期值及两层 owner 见 `docs/周期对照表.md`；落盘路径、生产者、消费者与重建方式见 `docs/落盘产物对照表.md`。新增文件按 §5.2 归属规则放置，无 owner 或无读取方的配置/状态路径/产物按债务处理。
- **违规处理**：发现前端没要的多余字段、双键或别名、同物异名、断链字段、第二份实现，按债务治理登记为债务，一次处理一条；不通过新增别名、双写兼容或额外检查脚本绕过。

---

## 3. 数据层与 `ctx` 取数规范

### 3.1 `ctx` 请求生命周期（一屏一请求一 ctx）

* **唯一读盘入口**：`trading_system/data_ctx.py` 是交易线读取事实表、事件流、清单、外部快照的唯一入口。其他模块禁止直接调用 `store.read_facts` 或 `events.load_events`。
* **原始 K 线边界（结构硬约束）**：`l1-base/data/kline/` 的原始 K 线内容只能由 L1 抓数脚本及 L2 `l2_in.kline_doc → bars.load_bars` 读取，用于 `scan.fill` 正式写表及 `scan.live_facts` 的正式历史预热。`data_ctx.RoundContext` **不提供** `bars()` / `volumes()` / `has_kline()` 等原始 K 线读取口；L3 网页读模型（`server/read_model.py`、`server/app.py`）、`executor.py`、`decide.py` 和前端不得直接调用 `l2_in.kline_doc`、`bars.load_bars` 或任何原始 K 线读取函数。
  * 网页/读模型的行情、涨跌、K 线 OHLC、指标、筛选器、判定、账本统计全部来自事实表 `ctx.facts()`；缠论来自落盘快照，实时价来自快照，名称来自外部 RS `company_name`（取不到落 symbol）。
  * facts 落后就显示 facts 的 `asOf`，缺就报缺，**禁止用原始 K 线兜底或拿原始 K 线当新鲜度裁判**。
  * 独立 agent 自己的脚本（`agents/` 目录）若要读原始 K 线，只能在自己的脚本/小圈子内使用，不得被网页读模型、`server/` 或 `data_ctx` 引入；需要进入网页的数字必须先经 L2 写入事实表。
  * 成交量：facts 没有 volume，L3 K 线图不再画量柱、统计栏量显示 `—`；要恢复成交量只能把 volume 加进 L2 `Fact` schema，不在 L3 另读原始 K 线。
* **单屏单上下文**：一次页面请求对应一个 `ctx` 与一轮 `build`。所需多块数据在单次请求中齐备构建，并将同一 `ctx` 传入各组装函数（如 `read_model.terminal_page`、`read_model.stock_page`、`read_model.stocks_list`、`executor.build_levels`）。
* **跨屏独立不缓存**：`/api/overview?view=market|concepts|stocks|plans|ledger`、股票列表 `/api/stocks/list`、个股详情 `/api/stock/{symbol}` 为独立请求，各自构造 `ctx`。**跨屏不共享 `ctx`，也不做缓存**；同口径统一走 owner 函数（如列表排序投影走 `read_model.stocks_list`、行投影走 `read_model._terminal_row`）。请求内复用 `ctx` 已消除重复计算，缓存会引入算法分叉风险。

### 3.2 数据层核心准则

* **诚实优先于完成任务（ADR-0000）**：获取几条就报告几条，拉取失败即报错，结果为空即报错；禁止用假数据让 L3 产生错误置信。
* **只搬运不判断（ADR-0001）**：数据层不得包含“是否为信号”等业务判断。
* **字段与缺口规范**：
  * `raw` 保持源返回值一致；`value` 仅做类型或精度格式化，不附加加工逻辑。
  * 缺失数据明确输出 `value: null + ERROR`，严禁填 `0`、填 mock、用代理值冒充或静默跳过。

* **配置就近与语义等价**：
  * 标的、字段位置、降级链、标准字段集等配置存放在对应源目录的 `config.json` 中，不硬编码也不集中堆放。
  * 同一模式下不同数据源的字段集须保持一致，降级前后 L2 行为不得静默改变；格式统一优先于字段数量（ADR-0003）。

* **准则边界**：零正则扫描约束仅针对自建代码（ADR-0003 边界）。

---

## 4. 数据分类、作用域与概念所有权

### 4.1 数据类别与作用域映射

| 数据类别 | Owner / 所在位置 | 作用域 | 典型示例 |
| --- | --- | --- | --- |
| 健康诊断探针 | `app.py health()`（`GET /api/health`） | 仅诊断响应，不承载页面展示数据 | `ok / today / eventsPath / eventsBytes / stateIsolated`（部署/菜单栏自检） |
| 一屏读模型 | `read_model.terminal_page(view)` / `stock_page` / `stocks_list` / `scanner_payload` | 单次请求内共享 `ctx` | 大盘、板块、股票列表、账本、个股详情、筛选器元数据 |
| 唯一实体 | `read_model.quote()` | 跨三个及以上投影复用 | 观察池行、板块成员、个股详情速览 |
| 共享列表投影 | `read_model._terminal_row()` + `_pick()` | 屏幕内共享 | 大盘指数行、股票列表固定列、板块成员行 |
| 原子事实 | `l2_out.Fact` | 只读，各模块从 `ctx` 获取 | 价格、OHLC、梯子、CD、距离 |
| 原始 K 线（OHLCV 文件） | `l1-base/data/kline/`；仅 L2 写表链路（`l2_in.kline_doc → bars.load_bars → scan.fill`）读取 | L3/网页/读模型不可读；独立 agents 脚本只在自己小圈子内读 | 补表、抓数；不得进入 `data_ctx.RoundContext` |
| 事实表标的名单 | `l2_out.fact_symbols(level)` → `data_ctx.fact_symbols(level)` | 一轮缓存 | 事实表覆盖 |
| 扫描范围 | `executor.build()`（仅 Watchlist；缺口由 `ctx.latest_facts()` gaps 暴露） | Watchlist 是标的唯一来源，持仓、观察池和 Fact 不扩充成员 | 移出后的持仓按最后一条 Fact 收盘价写本地平仓事件，无价时报缺口 |
| 公共前端组件与壳状态 | `server/web/ui.js`（`$` / `modal`（返回 token，过期 token 丢弃写入）/ `panel` / `table` / `spark` / `linePlot` / `bindPlots` / `resetPlots`）；`server/web/api.js` 统一请求超时、`AbortSignal` 与 `isAbortError`；`server/web/router.js` 持有页面请求/刷新生命周期；`server/web/state.js` 只存跨页壳状态（`page/symbol/scroll`） | 所有视图调用 | 公共组件、请求封装、页面路由与跨页壳状态；各页数据与筛选状态归各自模块 |
| 图表实例生命周期 | `server/web/chart.js`（`LadderChart.mount/update/destroy/destroyAll/createLink`；模块内 `mounts` 按容器唯一实例） | 实例私有；跨图联动走 `createLink()` 返回的 link；数据更新走 `update()`（保留实例、可见逻辑范围与交叉光标），销毁走 `destroy()` / `destroyAll()`；指标开关换图层经 `update()` 的 `setLayers`（不重置实例） | 缩放、平移、十字光标位置、当前图元；入口页只持有面板元数据，不直接管理图表实例 |

* **判据：前端实际读取的字段才是契约 → 放那一页的读模型 payload；不在全站探针里造副本。**
  页面字段 owner 是 `read_model.terminal_page(view)` / `stock_page` / `stocks_list` / `scanner_payload`；
  各页只回对应 `server/web/*.js` 实际消费的字段。`/api/health` 只做部署/菜单栏诊断，不承载展示数据
  （旧 `health` 全局共享与 `SNAPSHOT.health` 已随前端收口删除）。
* 跨页确实共用的实体只走 `read_model.quote()` 等既有 owner 函数，各页按需投影，禁止另起一套同名字段实现。
* **清单外标的的文件只是残留，不是待办。** `config/watchlist.json` 是标的唯一来源（见上表「扫描范围」）。
  事实表、`l1-base/data/kline/`、缠论快照里出现的清单外标的，都是历史上在清单、后来被移出的残留文件：
  **不补抓、不重算、不重建、不清理，也不当缺口去追**。
  `check_facts.py` 对它们的落后/缺表照实打印，属记录，不需要处理；要处理的只有清单成员缺口（`watchlist_missing`）。

### 4.2 概念单一实现（Owner 清单）

同一概念在多处重复实现即属违规，即便当前输出一致也会掩盖后续分叉。Owner 定义为“出错时应负责修复的位置”。

| 概念 | 唯一 Owner |
| --- | --- |
| 时间与配置读写的底层原语 | `common/timeutil.py`（当前时刻、ISO8601 解析、日差）+ `common/atomic_json.py`（原子写/读） |
| 公式（EMA / 梯子 / CD） | `l2-compute/indicators.py` |
| 缠论算法本体（来源 chanlun-pro-replica commit a0f49c0，口径不变；仅允许结果等价性能优化） | `l2-compute/chanlun_core.py` |
| 缠论结构→图表数据（原样搬运原仓库 `cl_data_to_tv_chart`，函数体不改） | `l2-compute/chanlun_chart.py`（9 类原生形状；分组/文字/显示开关都归它，本仓不重写） |
| 缠论入口（输入桥梁 bars→引擎行 + 裁掉重复 kline 数组） | `l2-compute/chanlun.py::compute(bars, config)`——本仓缠论计算入口，含 `compute_with_zs`（同一次引擎同时出 9 类结构与 MACD 序列 `dif`·`dea`·`hist`，返回 `(struct, macd)` 二元组）与引擎行转换；参数配置 `trading_system/config/chanlun.json`（全量键，改文件生效） |
| 缠论多周期选股摘要/判据/快照（PLAN-32；照参考仓库 `xg_multiple_xd_bi_mmd` / `xg_multiple_low_level_12mmd`） | `l2-compute/chanlun_screen.py`（`level_state` / `pair_hits` / `triple_hits` / `single_hit` / `build_level`）；快照产物 `l2-compute/output/chanlun-screen/{level}.json`（可重建、不进 git、不在请求里现算）；L3 读取 `data_ctx.chanlun_screen(level)`；字段/胶囊 `config/scanner_fields.json`（`source=derived`）+ `read_model.scanner_payload(...)`；前端 `server/web/stocks.js` 列表胶囊 |
| 买卖点中文名（表格胶囊/个股导航/复制事实卡） | `l2-compute/chanlun_screen.py::_TAG_CN`（经 `mmd_cn()` 查表）；`read_model.terminal_page(stocks)` 随 `buyPointLabels` 下发，前端查表不内嵌映射 |
| 缠论纯事实卡片（股票页复制给 AI 分析，单一真源） | `l2-compute/chanlun_screen.py::facts_card(series, symbol, rs, config)`（L2 纯函数，读个股页已算好的 9 类结构投影出 `meta / anchor_price_map / cross_tf_equalities / timeframe_state / recent_events_diff / rs` 6 块；含纯数值事实 `meta.atr14Abs`、`active_zs.box_atr`（箱宽÷ATR14）、`meta.levels[lv].staleVsDaily`（非周/日线 asOf 早于日线）；给了 config 才逐根回放补 `first_seen_ts`/`lag_bars`/`bars_ago`/`is_done`/`evidence`(当前段 vs 对比段)/`ref_anchor`/DD·GG/`zg_locked`·`zg_cap`·`zd_locked`·`zd_cap`(ZG/ZD 锁死态与半静态封界，纯前三笔算术)/增量 diff；只出确定性事实、零形容词、分币级对齐（仅 ±0.01 噪声、禁 ±1% 共振聚类）、显式截断、原地翻译、`_r2` 拒绝 nan）；L3 `read_model.stock_page` 调一次挂 `StockPage.factsCard`；外部 AI 卡整块保留，不塞「主波段周期推荐」结论；前端 `server/web/chanlun_copy.js::buildChanlunCopyText(card)` 与 `agents/scripts/facts_card.py::render()` 只做固定模板渲染、零计算（输出 ATR14 / 数据完整性 / 箱宽） |
| 图表渲染器（蜡烛/网格/十字/浮窗 + 通用图元 + 副图 pane + 指标注册表） | `server/web/chart.js`（唯一 owner：`mount/update/destroy/destroyAll/createLink` 与指标注册表；不认识具体指标；副图走 LWC 原生 `addPane`，规格 = 柱 + 线，开关只增删 pane；颜色只写 style.css 的 CSS 变量名） |
| 指标模块（指标数据 → 通用图元 / 副图规格） | `server/web/indicators/<id>.js`：`ladder.js`（蓝梯+CD）、`chanlun.js`（缠论）出主图图元 `build(series)`；`macd.js`（MACD 副图）出 `pane(series)` 副图规格；经 `LadderChart.registerIndicator` 注册，id 对应 `series[level].indicators[id]` |
| `Fact` / `Signal` 定义与计算 | `l2-compute/l2_out.py`（`Fact`）+ `l2-compute/scan.py`（计算；逐 Bar 指标逐列一次算并由 `optional_metrics` 写入 `Fact`，L3 不现算） |
| 事实表读写（平铺，PLAN-41 回退 + 单一追加入口） | `l2_out` 唯一 owner：唯一写入口 `append_facts(facts)`（只收 `Fact` 批次；盘上读旧表后只追加更大 asOf，同/旧位置抛 `FactWriteConflict`，整批校验通过才逐文件 tmp+`os.replace` 原子写 `output/facts/{level}/{symbol}.jsonl`）；行表写/合并为私有实现，没有 `write_facts`/`merge_fact_rows` 公开口、`replace`/`rebuild` 开关或基表注入；无代目录、指针、发布锁，更新期间刷新可能看到半套为已知限制 |
| `Fact` 读取与追加 | `l2_out.read_fact_rows(level, symbol)` 解析（坏行报错、文件不存在才是空），`store.read_facts` 按 `(level, symbol)` 的 mtime/size 缓存；`data_ctx.RoundContext` 一轮内复用读取结果；缺 schema/短历史残表/周线旧行进 `gap` 报缺，不自动重建 |
| 通用本地快照发布深模块（给未来实时行情，当前无业务调用方） | `common/snapshot_store.py`（`SnapshotStore.current()` / `publish(changes)` + `Snapshot` 只读句柄；内部隐藏暂存、跨进程锁、原子切指针、活跃句柄保护与旧版本回收；不接事实表、不接 OpenD、不改 HTTP） |
| 请求配置/静态文档快照（PLAN-40 I4） | `data_ctx.RoundContext`：`scanner_config`（fields/presets/labels 同请求一次读、同版）、`market_health_labels`（marketHealth 中文词表 dict，供 `_market_health_payload`）、`intent`、`starred_doc`、`company_profile(symbol)`、`chanlun_config`、`facts_card_prompt`、`chanlun_screen(level)`；配置 owner `settings.config_json`/`scanner_expr.load_fields` 只供快照读取，读失败原样抛错、缺失按语义返回空/None；`read_model` 只消费 ctx |
| 事实表标的名单 | `l2_out.fact_symbols(level)`（只读目录）→ `data_ctx.RoundContext.fact_symbols(level)`；股票列表范围 owner 为 `read_model.terminal_scope()`（仅 Watchlist，事实表不决定成员） |
| 个股 K 线图序列 | `read_model.stock()`：正式 `ctx.facts()` 与 `live_state.merge_facts` 临时数据合并投影；不含成交量、不读原始 K 线；复制事实卡纯正式 |
| 盘中计划 | `trade_plans.py` 唯一配置 owner（`config/trade_plans.json`，`RoundContext.trade_plans` 读，`settings.write` 单票发布/启停/清空写）；Agent 通过既有发布接口提交单票完整剧本，注册表是唯一当前真源；移出关注保留，清空或移出 Watchlist 删除整票 |
| 计划目标 R | `l2-compute/trade_math.py::plan_rr`（由原 Agent 公式移动；Agent 与盘中 `trade_plans.project` 共用） |
| OpenD 订阅和临时行情 | `adapter.py` 唯一 SDK 通道；`app._opend_subscription_plan` 仅计划关注需求；`scan.live_facts` 计算；`live_state` 临时序列；`quote_state.merge` 快慢价按行情时刻合并 |
| 标的中文名 | `data_ctx.RoundContext.symbol_name()`：外部 RS `bySymbol[sym].full.company_name` → 空（由调用方落 symbol）；不读 K 线文件 |
| `Quote` / `Brief` 定义与投影 | `server/read_model.py` |
| 屏幕读模型（一屏一口） | `server/read_model.py`（`terminal_page(view)` / `stock_page` / `stocks_list` / `scanner_payload`） |
| 周期语法（分钟数、中文名） | `l2-compute/periods.py`（`cn()`；前端展示经 `read_model.level_labels()` 下发的 `levelLabels`，不内嵌映射） |
| 周期能力（富途支持的 `ktype`） | `l1-base/futu-rest/lib/periods.mjs` 中的 `FUTU_KTYPE` |
| 页面显示周期 | `server/read_model.py` 的 `known_levels()`（`terminal_page(stocks)`、`stock_page`、`api_stock` 校验共用；前端不硬编码周期名单） |
| 页面默认展示周期 | `settings.default_level()`（固定 `daily`；`intent.json` 不再配置默认周期，页面/读模型/接口未指定周期时统一走它） |
| 默认抓取周期 | `l2-compute/periods.py` 的 `KNOWN` |
| 路径定义 | 各层 `paths*` / `l1_out` / `l2_out`；独立 Agent 私有路径由 `_boot_agents.OUTPUT_DIR` / `_boot_agents.DATA_DIR` 提供；RS 日期枚举由 `l1_out.rs_history_dates` / `rs_dates` 提供 |
| 账本推导与写入 | `ledger/events.py`（推导）+ `ledger/writer.py`（写入） |
| 交易成本与持仓预估净盈亏 | `ledger/money.py`（`unrealized` 用展示价、已付买入费与预计卖出费估算，缺价返回 None；不写账本） |
| 清单成员 | `ledger/concepts.py` |
| 判定逻辑 | `trading_system/decide.py` |
| CD 事件（这一根有没有，用于入池） | `new_cd_signals()` 取 `latest` 的末根 |
| CD 状态（窗口内有没有，用于共振/简表/概念） | `ctx.window()` 是 5 日窗口唯一实现，`window_hits()` 是它的布尔视图；都读 `Fact.cdBuy`，别处不自己切窗口 |
| stock-screener 静态发布地址 | `l1-base/stock-screener/screener_static.py` 统一 manifest 地址和版本目录解析，健康宽度与背景采集共用 |
| 外部 RS 数据（唯一真相源） | `l1-base/data/rs-history/`（对方 release 原样，唯一真相源）；`rs/` 只由 `l1-base/stock-screener/download_rs_history.py --rebuild --symbols <代码串>` 从真相源确定性派生，**不许直接写 `rs/`**。`adapter.py` 不再拉 RS |
| 真实成交口径（回测/plan 基准共用） | `price_action.py::PLAN_SLIP_PCT`（滑点）/ `_is_confirm_bar`（确认）/ `high_bucket`（分档）；`backtest.py` 两种模式引用不重写，`--plan-base` 默认模式口径一致。改口径两处同步 |
| 筛选器表达式与字段形状 | `scanner_expr.py`（求值 + `field→column` 归一，唯一实现）；字段元数据 `config/scanner_fields.json`、预设 `config/scanner_presets.json`；一屏组装 `read_model.scanner_payload`。前端零计算、不复制字段映射表 |
| 筛选器数据定义（加数据/改来源唯一入口） | `config/scanner_fields.json` 每条记录：`column`/`kind`/`source`/`shape`/`group`/`label`。数据只有两种形态——`shape=scalar`（单值，默认）与 `shape=series`（数组，如 spark）；`source=external`→`rs/full`、`source=local`→`ctx.facts()`；与 `Quote` 同义的字段声明 `quoteField` / `quoteTime`，所选周期才同义的字段另声明 `quoteLevel`，统一从 `quote()` 取值。`scanner_payload` 的唯一"统一行"函数按字段表逐条取值，**条件求值/排序/展示共用这一行**（禁再直接吃 `full`、禁静态投影白名单）。**加数据/改来源只改字段表一处** |
| 筛选器展示列定义（加列/改展示唯一入口） | `server/read_model.py::scanner_payload()` 按 `config/scanner_fields.json` 投影 `columnFields`（排除 `shape=series` 与固定列同义字段 `SCANNER_FIXED_COLUMNS`）和 `filterFields`，经 `stocks_list().scanner` 随列表响应下发给前端 `server/web/stocks.js`；列设置/筛选器只消费清单与 `labels`，不判 shape、不维护固定列名单。**加列/改列只改字段表或 `SCANNER_FIXED_COLUMNS` 一处** |
| 筛选器展示文案（唯一入口） | `config/scanner_labels.json`：字段 label / 分组名 / 预设名 / 枚举值（形态、操作状态、行业、是/否、any/all）全部按组集中；允许保留英文/IBD 术语，不要求全中文（2026-12-30 用户定 B）。`scanner_payload` 随响应下发 `labels`，前端只有**一个** `label(group, value)` 查表函数，未收录原样显示，禁在 JS 内嵌映射表或第二套兜底写法。字段表不带 label（只有数据属性）。默认排序字段 owner = `read_model.SCANNER_DEFAULT_SORT`，由 `read_model.stocks_list` 后端实际排序并随响应下发 `sortBy`/`sortOrder`（字段声明 `quoteField` 命中固定列时归一到固定展示列），表头箭头只消费这两个字段，前端不维护比较器或排序键别名；`stocks_list().scanner` 只下发 `presets/presetExpressions/labels/fields/filterFields/columnFields`，排序服务股票列表接口 |
| 大盘健康展示词（外部英文枚举→中文） | `config/ui.json` 的 `marketHealth` + `settings.market_health_labels(doc)`（纯投影）经 `RoundContext.market_health_labels` 同请求读一次；`read_model._market_health_payload()` 是唯一展示投影，只输出大盘页实际读取的 `date/exposureScore/stance/distributionDays/trend/vix/components[{label,value}]/history[{date,exposureScore}]`，直接把 `stance/trend/components` 翻成中文最终展示值下发（未收录 key 原样回显不丢项，原始英文仍留在 `ctx.market_health`/L1 快照）；前端 `market.js` 只渲染，不查 label 字典 |

**事件与状态是两种语义，各自唯一**：入池必须用事件（用窗口会让同一段下跌连续 5 天入池，生命周期乱）；共振/简表/概念必须用状态（CD 平均 65 根才一次，只看末根 92% 漏掉）。同名不同义是 bug 源头。`window()` 返回命中的那一行而非布尔——`new_cd_signals` 还要用它的 `asOf`，只给布尔会逼它再切一次窗口（第四份实现）。

---

## 5. 计算复用、目录结构与运维工具

### 5.1 算一次，读很多次

通过减少重复计算与重复读盘提升性能，而非依赖缓存掩盖重复调用。单次请求中，同一 `Fact`、清单、事件流与 `build` 结果均应**只算一次、只读一次盘**。

**事实不可变**：一根历史 Bar 的 `Fact` 是已经发生过的事实，算一次、存永久、永不修改（梯子/CD 与逐 Bar 可选指标进 `Fact`，之后谁都不许再算）。只有已收盘 Bar 进最终事实表；只追加比最新 asOf 更大的行，同/旧位置整批拒绝。运行时没有 replace/rebuild/整表覆盖入口；缺 schema 字段、短历史残表或周线旧行进 `gap` 报缺，不改写历史；schema 升级或数据修复如需处理，离开运行时作为一次性离线治理单独决定。窗口命中、共振级、位置变化等派生量仍是**查询**（数已有 Fact 行），不是字段、不是缓存——存成字段或建缓存表会过期且分叉后不知信哪个。缺少历史时登记异常，不自动重算、不篡改历史（如拆股不自动重算旧 Fact）。

| 重复形态 | 规范做法 | 守卫 / 位置 |
| --- | --- | --- |
| 回溯原始 K 线现算 `Fact` | L3 仅读取事实表 | `test_engine.py::TestFactHasOneSource` |
| web/读模型用原始 K 线兜底价格、走势、图表或校验新鲜度 | 结构删除原始 K 线入口：`data_ctx` 不暴露 `bars/volumes/has_kline`，L3 只读 `ctx.facts()`（见 §3.1「原始 K 线边界」） | 无入口可调 |
| L3 重算 L2 指标 | L2 预先算好，L3 按状态选值展示 | 第 1 节分层边界 |
| 单次页面加载多轮 `build` | 单请求单 `ctx`，按需一次出齐 | `read_model.terminal_page` / `stock_page` / `stocks_list` |
| 多个派生函数重复读盘 | 单次读取后将同一 `raw` / `ctx` 向下传递 | `concepts._doc()` / `RoundContext` |
| 逐根重算梯子 / CD | 整段一次性计算，按下标取各根结果 | `scan.scan_history` |

**整轮锁**：手动执行入口须共用同一把任务闸 `paths_l3.round_lock()`，防止两次重任务同时跑（撞上非阻塞回 `busy`）；它**不承担事实表数据正确性**——正常事实表是每天一次批处理，平铺单文件原子替换，更新期间刷新看到半套是已知限制，不引入代发布或 CAS。账本侧 `writer` 的锁只包单行写入，不包"读-判-写"事务，所以判定任务须串行（`/api/run`、`executor.run`、补表任务共用任务闸），否则两边并发会各写一笔开仓，**账本污染不可逆**。唯一的状态是事实表：不另造"跑过没"的 `tick.json` / `backfilled` 文件——`scan_fill` 幂等、writer 查重，重复触发本来就安全。

### 5.2 目录布局与产物归属

```text
l1-base/       抓数；data/ 为 L1 原始数据与外部快照（kline/、market-health/、market-breadth/、rs-history/、rs/、futu-watchlist/）
l2-compute/    指标/事实计算；output/facts/、output/chanlun-screen/ 为 L2 可重建产物
l3-analysis/trading_system/
  config/      交易线配置（意图、规则、词表、清单、模板；L3 运行时读取，独立 Agent 只读复用）
  state/       交易线运行态（events.jsonl、日志、锁；TRADING_STATE_DIR 可隔离）
  server/      页面读模型与 server/web
agents/config/ Agent 专属静态词表/映射
agents/data/   独立 Agent 私有原始数据（context/、backtest/；可重下，gitignore）
agents/output/ 独立 Agent 离线分析产物（context/、playbook 图及历史归档、各分析脚本 --out）
agents/thinkScript/ 独立 Agent 的 TOS 脚本与 watchlist
rules/         业务数据规范与经验教训
docs/          约定、对照表、审计报告与归档
governance/    ADR 与债务账本
```

归属判定顺序：

1. **事实 / 计算 / 意图 / 运行态四分**：外部事实与源快照放 `l1-base/data/`；L2 计算结果放 `l2-compute/output/`；用户意图、规则、静态词表与资料放读取层的 `config/`；运行中的账本、日志与锁放 `l3-analysis/trading_system/state/`；独立 Agent 私有原始数据放 `agents/data/`，离线分析产物放 `agents/output/`。
2. **配置跟随读取层**：L3 配置只放 `l3-analysis/trading_system/config/`，Agent 专属配置只放 `agents/config/`；L1/L2 不读 L3 配置，L3 不直接读 `agents/config/`，独立 Agent 工具按 §1.4 只读复用 L3 配置；本地凭据只放仓库根 `.env`，由 `common/envfile.py` 唯一读写。
3. **真相源与派生分层**：`rs-history/` 是 RS 真相源、`rs/` 是其确定性投影；`events.jsonl` 是账本真相源，`facts/`、`chanlun-screen/` 是可重算产物；派生缓存不得写回成源数据，运行态不得放进 `config/` 或代码目录。
4. **周期边界**：`l1-base/futu-rest/lib/periods.mjs` 的 `FUTU_KTYPE` 是 L1 数据源能力目录（可大于内部可用周期）；`l2-compute/periods.py` 是内部周期语法、`KNOWN`、中文名与窗口推导的 owner。能进入抓取、配置、展示、判定的周期必须是「L1 能抓 ∩ L2 能识别」；`starred extraPeriods` 按 `periods.minutes()` 过滤无效值，`/api/fetch` 只接受有效周期、无合法周期时返回错误；新增可用周期同步 `periods.py` 并登记 `docs/周期对照表.md`。
5. **一个文件一个 owner**：路径从 `paths_l3` / `l1_out` / `l2_out` / `common` / `_boot_agents`（独立 Agent 私有路径）对应路径入口取，不手拼；新增配置、状态路径或落盘产物先登记对应三张对照表；无读取方的配置、无生产读写的路径属于债务。
6. **写入方式固定**：JSON 配置/状态走 `common/atomic_json.py`，`.env` 走 `common/envfile.py`，账本事件走 `ledger/writer.py`，追加日志走 `common/appendlog.py`；新增产物目录同步 `.gitignore`；运行态文件不纳入版本管理（说明性 README 除外，已跟踪的运行态文件按债务处理）；测试写状态必须设置 `TRADING_STATE_DIR`。
7. **Agent 产物边界**：`agents/data/` 只放独立 Agent 私有原始数据，`agents/output/` 只放独立 Agent 离线分析产物；L3 运行时不得读取或写入这两处目录；它们只供独立 Agent 离线链路使用。

### 5.3 单只标的清理工具

清理单只标的历史数据时须使用现成工具，禁止手工执行 `rm`：

```bash
python3 governance/tools/purge_symbol.py US.ANT --dry-run
python3 governance/tools/purge_symbol.py US.ANT

```

* 该工具清理 L1 K 线文件与 L2 平铺事实表文件（`l2_out.facts_path`，直接删除）；**不改动**清单成员、事件账本、持仓与快照。

---

## 6. 编码准则、测试契约与周期管理

### 6.1 编码准则

* **零正则（全仓适用）**：字符串处理统一使用精确匹配、包含判断或 `split`，禁止使用正则表达式将判断逻辑隐入代码。该规则适用于全仓，包括测试、守卫与工具脚本，无例外。
* **唯一实现**：同一概念禁止多处实现，计算公式尤甚。
* **诊断入口边界**：`scan_all()` 仅作诊断入口，不作为数据源；L3 判定只读事实表，日常补齐事实表使用 `scan.fill()`。

### 6.2 测试契约与门禁映射

* **只测高价值契约**：聚焦返回结构、数值口径、调用/不调用行为与分层边界；仅锁定违反后会真实破坏系统的契约。
* **排除低效测试**：不测试纯展示层（文案、DOM、样式、布局、渲染由人工验收）；不编写恒真断言（如常量等于自身、赋值后等于赋入值、纯函数固定输入输出）。
* **守卫代码同样零正则**：源码结构或路径断言使用精确匹配、包含或 `split`，不写 `re.search`，防止守卫成为第二套判断源。
* **成本收益评估**：无法明确说明“守护哪条契约”以及“违反时会导致什么错误”的测试应予删除。

| 约束规则 | 对应守卫 / 测试 |
| --- | --- |
| 分层单向、两线独立、每层单一总口 | `tests/test_layering.py` |
| 外部数据仅通过 `data_ctx.RoundContext` 进入 L3 | `test_layering.py::TestDataComesFromOnePlace`（含组装层禁止 `open()` / 配置直读 / `indicators` 调用） |
| `Fact` 唯一来源为事实表（`build` 不得回溯 K 线现算） | `test_engine.py::TestFactHasOneSource` |
| 零正则 / 不硬编码 / 公式唯一 / 不造假 / 空头承诺 | `tests/test_rules_enforced.py` |
| 事件账本、通知、快照、读模型行为 | `tests/test_engine.py` 等 |
| 测试有效性校验 | `tests/mutation_check.py` |

### 6.3 抓数硬上限（370 根）

* **上限锁定**：每个周期抓取上限为 **370 根**，不得超出。370 为富途单次 `num` 上限与单页拉取最大值，已满足 `EMA(89)` 收敛（残留约 `0.025%`）及 `pct250` 需求。
* **窗口顺应上限**：窗口长度按 370 根上限顺应，不反推增加抓数。例如 5 分钟周期“5 日”对应 390 根，实际取 370 根（约 4.7 天），不为此多抓一页，也不将“5 日”硬写为 `390 根`。
* **参数与分页约束**：`periods.mjs` 中各周期 `barsDefault` 均设为 `370`，不按周期调大；`kline.mjs` 将超额参数截断至 `370`，不实现分页拉取。
* **缺口诚实处理**：短周期窗口不足 370 根时按实际根数计算，有多少算多少，不补齐、不填充、不因“未满 370”拒抓；窗口按公式算根数，实际有几根取几根，不虚报数据充足。

### 6.4 新增周期决策矩阵

**真相不可配，秩序可例外**。真相（周期分钟数、交易时段、bars_per_day、ktype 枚举）全局唯一、不可配；秩序（默认抓哪些、某票多看哪层、收藏哪些）可配、允许少数例外。例外只能出现在秩序层，且**只能追加不能替换**——替换会让那只票少一层周期，共振判定静默变成"没信号"，真相被破坏。

新增周期前先区分属于**数据能力事实**还是**系统运行秩序**：

| 关注问题 | 归属位置 | 变更时机与做法 |
| --- | --- | --- |
| 富途支持哪些周期（`ktype`） | `periods.mjs` 的 `FUTU_KTYPE` | 仅当富途新增周期类型时加一行 |
| 默认抓取哪些周期（全标的） | `periods.py` 的 `KNOWN` | 仅当需要全清单标的都抓取时修改 |
| 页面展示哪些周期 | `read_model.known_levels()`（`KNOWN` ∪ 事实表周期） | 无需修改，事实表有数据即展示 |
| 仅给收藏标的增加周期 | `starred.json` 的 `extraPeriods` | 无需修改代码 |

* **高频场景**：`5m`、`15m`、`1m`、`120m`、`monthly` 均已在 `FUTU_KTYPE` 枚举中，为单票增加周期可直接配置 `{"symbol":"US.LITE","extraPeriods":["5m"]}`。
* **抓取清单**：默认周期抓全部成员；追加周期只抓在 `extraPeriods` 里声明它的收藏票。"谁该抓哪个周期"在 L3 拼清单时一次算完，L1 收到什么抓什么、不做判断。用户在 `extraPeriods` 里写了默认周期（如 `["30m"]`）是冗余，忽略——不能因此把 30m 变成"只抓收藏的票"。
* **禁止重复白名单**：不在 `periods.py` 另建周期白名单；语法层识别任意 `<数字>m` / `<数字>h`，“富途支持哪些”以 `FUTU_KTYPE` 为唯一准绳。
* **周期派生量从时段推导、不查表**：`bars_per_day` / `bars_per_5_days` 只由交易时段（`US_EQUITY_*`）和周期长度（`minutes()`）算出，不另存"每天几根"的表——曾因硬编码表让 `1h` 与 `60m` 同种周期算出两个值。同义周期必须同值。
* **时段常量带品种前缀**：`US_EQUITY_OPEN_MIN` / `US_EQUITY_CLOSE_MIN` 明确是美股股票的，不是所有品种。加期货时按品种类型分，不在这个常量上打补丁（期货收盘不同、有夜盘，`bars_per_day` 按品种取不同 span）。
* **实测核对方式**：仓库文档中的 `ktype` 枚举可能不全（如曾漏记 `4h=15`），核对时以实测为准，查看 `l1-base/data/kline/<周期>/_manifest.json` 中的 `ktype` 字段。
