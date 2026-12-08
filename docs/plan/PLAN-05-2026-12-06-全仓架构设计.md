# PLAN · 全仓架构设计（草案，待确认）

> 状态：草案，未动代码。
> 目的：先把整个仓库的“形状”定死——层、总口、契约、所有权、生命周期。
> 定完再看具体页面/功能；否则每加一个块都会变成补丁。

---

## 一、现状判定

### 1. 已经成立的结构（继续保持）

| 结构 | 守卫 |
|---|---|
| 分层单向、可见性由 `_boot_*` 表达 | `test_layering.py` |
| L1 / L2 / L3 各有总输入、总输出 | `test_layering.py::TestEachLayerHasOneGate` |
| 外部数据只从 `data_ctx.RoundContext` 进 L3 | `TestDataComesFromOnePlace` |
| `Fact` 只来自事实表，公式只有一份 | `TestFactHasOneSource` / `TestOneFormulaOnePlace` |
| 一屏一个 `ctx`、一次 `build` 的雏形（`overview`） | `read_model.overview` |
| 快照复用同一套前端渲染器 | `snapshot_page` + `app.js` 静态分支 |

### 2. 结构缺口（按严重度）

| # | 缺口 | 现象 | 后果 |
|---|---|---|---|
| A | 屏幕读模型契约不完整 | `overview` 的块很全；个股详情旧总口只有序列 + 当前票 quote | 新块只能临时挂接口/借前端数据 |
| B | 同一概念多套行装配 | `quote`、旧的私有列表实现、`_watchlist`、`_market`、概念成员行、归档代码各自拼行 | 字段口径迟早漂移；历史页是第二套实现 |
| C | 启动数据与屏幕数据边界靠自觉 | 前端 `SYMBOLS` 来自 `health`，可以被拿去渲染屏幕块 | 清单变化时，页面块来自两个时点 |
| D | 读/写生命周期靠注释 | `tick` 先建 `ctx`、补表后再 `build`，靠“补表前别读事实”的注释约束 | 一旦有人提前读事实，缓存会返回补表前的数据 |
| E | “改一处必须改两处” | `read_model` 里那份重复常量与 `executor.SKIP_WRITE_REASONS` 并存 | 漏改一处就是分叉 |
| F | 文档与代码漂移 | `l2-compute/README.md` 仍列着不存在的 `resonance.py` / `constants.py`；`docs/priority.md` 已过时 | 下一个人按文档找代码会找错 |
| G | 读模型/API 契约没有测试 | 分层有测试，但“一屏一个响应”“brief 唯一 owner”没有守卫 | 结构靠记忆维持 |

---

## 二、目标：四条铁律

1. **分层单向**：L1 不认识 L2/L3；L2 不认识 L3；L3 只看得见 L1+L2+自己。
2. **每层一个总口**：L1 `l1_out`；L2 `l2_in` / `l2_out`；L3 读 `data_ctx`、写 `ledger/writer`。
3. **算一次，读很多次**：`Fact` 不可变；页面/判定都不重算；不用缓存掩盖重复调用。
4. **一屏 = 一个读模型 = 一个 `ctx` = 一次 `build` = 一个响应**：
   页面上的每个块都从这一屏的总口出，禁止某块自己再找第二个数据源。

这四条不是新原则，是把现有原则补完整。

---

## 二·五、结构优先：让违规不可能

> ADR-0002 的升级阶梯：**结构 > 入口/类型 > 唯一产出点 > 扫描 > ADR。**
> ADR 只记录“为什么”，不是执行手段。一条规则如果只能靠 ADR 或测试维持，
> 就还没做完——能升级为类型/入口/唯一产出点的，必须升级。

| 规则 | 结构手段（让违规不可能） | 违规会变成什么 |
|---|---|---|
| 一屏一个读模型 | `StockPage` / `OverviewPayload` 用 frozen dataclass，字段必填；API 边界 `asdict` | 少一个块 = 构造时 `TypeError`；不可能返回半截响应 |
| 屏幕块不借 health | 视图函数签名只接收 `screen` payload；`health` / `SYMBOLS` 封装在搜索模块，不在视图作用域 | 视图内拿不到 `health`（模块边界） |
| `Quote` 唯一且不可变 | `Quote` 是 frozen dataclass；唯一构造器 `build_quote(FactView, sym)`；投影只能 `replace` / `to_dict` | 原地改 `Quote` = `FrozenInstanceError`；第二份 quote 无处构造 |
| `Brief` 唯一列表 | 只有 `brief(view) -> tuple[BriefRow, ...]` 返回该列表；`BriefRow` frozen | 第二份列表必须重写类型/函数，所有调用点都会暴露 |
| 归档复用 `quote` | `quote` 只接受 `FactView`；归档必须构造 `FactView` | 手写行无法产出 `Quote` 类型（除非绕过类型，grep 可见） |
| 常量唯一 | 删掉重复常量，只 `import executor.SKIP_WRITE_REASONS` | 旧名不存在 = `AttributeError` |
| tick 读写顺序 | `IntentContext`（无 facts/build）与 `ReadContext`（有 facts/build）拆成两个类型；填充后只能拿到 `ReadContext` | 在 `IntentContext` 上读事实/构建 = `AttributeError` |
| 前端一屏一请求 | 视图是纯渲染函数，只接收 payload；`api` / `fetch` 只存在于 loader 模块 | 视图里没有 fetch 可调用（模块作用域） |

**代价**：这些是真重构，不是写文档：
- `Quote` / `BriefRow` / `StockPage` dataclass：改 `read_model` 的组装；
- `FactView`：改 `quote` 的输入，归档页必须跟着走；
- `IntentContext` / `ReadContext`：改 `data_ctx`、`executor`、`tick`；
- 前端模块拆分：把 `app.js` 的 loader 与 view 作用域分开。

**做不了的降级**：只有“模块边界/类型”覆盖不到的规则，才允许用扫描或契约测试兜底；
ADR 只记录原因，不当作完成标准。

---

## 三、四个契约

### 3.1 契约 A：数据分类

| 类别 | Owner | 作用域 | 允许谁用 |
|---|---|---|---|
| 启动数据 | `health`（`/api/health` 与 `SNAPSHOT.health` 同构） | 全局，`boot()` 一次 | 周期表、默认周期、UI 文案、纪律、搜索用的成员清单 |
| 一屏读模型 | `read_model.overview` / `read_model.stock_page` | 单次请求共享 `ctx` | 观察台、账本、概念详情、个股详情 |
| 唯一实体 | `read_model.quote()` | 三个以上投影复用 | 行情摘要（身份/价格/位置/距离/多周期） |
| 共享列表投影 | `read_model.brief()` | 屏幕内共享 | “全部标的摘要”只有这一份 |
| 原子事实 | `l2_out.Fact` | 只读 | 价格、梯子、CD、距离 |
| 公共前端组件 | `app.js` 顶层 | 所有视图 | `posDist` / `multiPeriodTable` / `makePoolCard` 等 |

**铁律**：启动数据不承载行情；屏幕块不从 `health` 借数据；`quote` 不被第二次实现。

### 3.2 契约 B：屏幕读模型

每个屏幕的响应块必须列全；新增块只能加进对应屏幕契约，不能新开平行请求。

| 屏幕 | 读模型 | 一次 ctx/build | 响应块 |
|---|---|---|---|
| 观察台 | `overview(daily)` | ✓ | market / watchlist / positions / ledger / account / concepts / actions / anomalies / brief / recentDates |
| 账本 | 同一份 `overview(daily)` | ✓ | 前端只取账本相关块，不另请求 |
| 概念详情 | `overview(concept=…)` | ✓ | concept 详情 + 裁剪后的 daily |
| 个股详情 | `stock_page(symbol, levels)` | ✓ | quote / series / **list** / profile / asOf |
| 历史日期 | `overview(date=…)` | ✓ | 归档 payload（事件截断 + 事实表） |
| 静态快照 | `snapshot_page._payload` | ✓ | 复用上述读模型，冻结成单文件 |

**当前唯一不完整的是个股详情**：缺“全部标的列表”块。补法是让它从同一个 `ctx/build` 里出，而不是前端再请求或借 `health`。

### 3.3 契约 C：实体与投影

| 对象 | 内容 | 规则 |
|---|---|---|
| `Fact` | 一根 Bar 的全部计算结果 | 不可变；唯一来源事实表 |
| `Quote` | 身份 + 主周期行情 + `periods` | 唯一摘要实体；投影只读 |
| `Brief` | `Quote` 的列表投影 | “全部标的摘要”唯一 owner |
| 列表块（侧边栏/导航） | `Brief` 的字段选择：`symbol/name/close/chg` | **字段选择，不是第二份实现** |
| 屏幕专用行（池状态/概念归属/大盘口径/归档） | `Quote` + 该屏状态 | 只加状态，不重算行情 |

规则：
- `Quote` 的字段表写进文档；新增字段先改 `Quote`，再改投影。
- 投影不得原地改共享对象；需要扩展时复制后再加。
- 归档页如果继续手写行，必须声明“这是历史契约”，并与 `Quote` 做字段对齐；能复用就复用。

### 3.4 契约 D：前端视图

| 规则 | 内容 |
|---|---|
| 一屏一响应 | 每个 `renderX` 只消费自己那一屏的响应；不为一个块再发第二个请求 |
| 启动数据专用 | `health` 只用于周期表/UI/纪律/搜索联想；不渲染屏幕数据块 |
| 组件唯一 | 格式化/表格/卡片函数只在 `app.js` 顶层定义一次 |
| 静态一致 | 在线与静态快照的块要么一致，要么显式降级并写明 |
| 生命周期 | `boot()` 负责路由与清理；视图注册的监听器必须可注销 |

---

## 四、生命周期

### 4.1 只读请求
```
route → read_model(screen) → new RoundContext → build() 一次 → 组装该屏所有块 → 响应
```
- 同一请求内 `ctx` 只建一次。
- 不跨请求缓存 build 结果。

### 4.2 写入 / tick
```
intent ctx（只读清单/参数/账户）
  → fetch（L1）
  → fill facts（L2）
  → 新的读取 ctx（或显式失效）
  → build() 一次
  → decide → writer
  → notify / snapshot
```
目标：不再靠“补表前别读事实”的注释；用**两个阶段两个 ctx**或显式失效把顺序变成结构。

### 4.3 历史
- 事件流截断一次；事实表按 `asOf ≤ date` 取最后一根。
- 不重判、不补判；没落盘的留空。
- 历史行与今日行的字段对齐，否则就是第二套实现。

### 4.4 快照
- 同一读模型、同一 `ctx`；
- 静态模式只读内嵌数据；
- 历史日期永不覆盖。

---

## 五、以后加功能怎么走

在现有“设计三问”前加**第零问**：

0. **这属于哪类数据、哪一屏？**
   - 启动数据 / 屏幕读模型 / 唯一实体 / 共享投影 / 原子事实。
   - 先回答归属，再谈实现；跨类借用直接否决。

然后：
1. 归谁：一个 owner 文件。
2. 走哪条路：已有屏幕总口能带就带，不新开接口。
3. 什么形态：优先复用 `Quote` / `Brief` / `Fact`，加一个就删掉旧的。

---

## 六、一进一出：每项新增必须删掉旧的

> AGENTS 的硬要求：**加一个就删掉对应的旧的。两个并存即使结果一致也是分叉。**
> 下面这张表是本次设计的“总账”，没有对应删除项的新增，一律不做。

| 新增 / 改造 | 必须同时删掉 | 为什么 |
|---|---|---|
| 公共投影 `brief()` | 旧的私有列表入口名（直接改名，不留别名） | 同一份列表不能有两个入口名 |
| 个股详情总口 `stock_page()` | 旧的详情总口名（直接改名，不留兼容层） | 同一屏不能有两个读模型名 |
| 详情响应里的“列表块” | 任何 `_sidebar_rows()` / `_symbol_list()` 新函数设想；任何前端用 `SYMBOLS` 拼行情的代码 | 列表只是 `brief` 的字段选择，不是第二份实现 |
| 归档页复用 `quote` / `brief` | `_payload_from_archive` 里手写的 market / watchlist 行装配 | 归档页不能是第二套字段口径 |
| 常量只留一个 owner | 两份重复常量中删掉一份，只留 `executor.SKIP_WRITE_REASONS` | “改一处必须改两处”本身就是分叉 |
| tick 的两阶段 ctx | 旧的“单 ctx 先建后补表”写法 + 靠注释约束的顺序 | 顺序要变成结构，不是记忆 |
| 新的 ADR（一屏一读模型等） | 被它取代的旧文档：`docs/priority.md` 归档；README 里不存在的文件行删除 | 文档也不能两份并存 |
| 新增契约测试 | 与新契约冲突的旧断言 / 旧实现测试 | 旧测试锁的是旧口径，留着就是双重标准 |
| 前端列表组件 | 各视图里重复的行拼装/格式化代码 | 组件只能有一个 owner |

配套规则：

- **不留别名**：旧函数名/旧字段名直接删，不写 `old = new` 兼容层。
- **不留双表**：字段表只改一处；旧表删除。
- **不留旧请求**：屏幕块只能从该屏总口出；旧的“再请求一次补一块”删掉。
- **删不掉就不加**：如果一项新增找不到可删的旧实现，说明它可能是重复概念，先停下来重新归谁。

---

## 七、改造顺序（每步都可单独验收）

| 阶段 | 做什么（含删除） | 验收 | 风险 |
|---|---|---|---|
| P0 基线 | 跑测试、盘点 API/屏幕/owner；不改代码 | 测试全绿；契约清单核对完 | 无 |
| P1 契约固化 | 把每条规则映射到“结构手段”（类型 / 入口 / 唯一产出点）；ADR 只做记录；更新 AGENTS 表；**归档 `priority.md`、删除 README 里不存在的文件行** | 每条规则都有结构手段；ADR 不是完成标准 | 无代码风险 |
| P2 后端读模型收口 | `Quote` / `StockPage` 改 frozen dataclass（必填字段）；`quote` 只接受 `FactView`；旧的列表/详情入口名删除，只留 `brief` / `stock_page`；归档行改走 `quote`；常量只留一个 owner。**旧名、旧手写行、旧常量同时删除** | 少块/改 `Quote` = 类型或构造错误；grep 不到旧名；测试全绿；无新端点 | 中 |
| P3 前端壳与视图 | 视图只消费本屏响应；列表块用 `brief` 字段选择；公共组件收口；静态对齐。**删除前端对 `SYMBOLS` 的屏幕数据用法、删除重复行拼装** | 每屏一次请求；在线/静态块一致或显式降级 | 中 |
| P4 生命周期与错误 | tick 改成“意图 ctx + 读取 ctx”；统一错误/空态语义（含“在清单但无 K 线 = no_data 空态，不是 unknown_symbol 错误”）。**删除旧的单 ctx 顺序和靠注释的约束** | 补表后判定一定读到新事实；错误码一致；无 K 线详情页显示“未接入” | 中 |
| P5 契约测试 | 只对**已确认的逻辑**加结构测试：一屏一响应、`brief` 唯一 owner、归档字段对齐。**同时删除与新契约冲突的旧断言** | 改坏实现必须红；旧断言不再锁旧口径 | 低 |
| P6 清理 | 修 README 文件清单、归档过时文档、删死代码；**快照去重：概念成员行不再内嵌 quote/periods，按 symbol 引用 `daily.brief`** | 文档与代码一致；grep 无重复实现；快照体积明显下降 | 低 |

**顺序理由**：先定契约，再收后端，再收前端，最后才加测试。逻辑没定之前的测试一律无效（已写进 AGENTS）。

**进度**：
- P1 文档部分完成（2026-12-06）——ADR-0008 / 0009 / 0010 仅作记录；AGENTS 数据分类表更新；`priority.md` 归档；`l2-compute/README.md` 删除 `resonance.py` / `constants.py` 与失效的 4.6 节。
- P2 后端完成（2026-12-06）——`Quote` / `StockPage` frozen dataclass；`quote` 只接受 `FactView`；`brief` / `stock_page` 改名；`/api/stock` 带上 `brief` 列表块；归档行改走 `quote`；重复常量删除。**P3 前端仍是旧路径。**
- P5 契约测试完成（2026-12-06）——新增一屏一 ctx / 一次 build、`brief` 唯一来源（mock 后所有消费方必须失败）、概念成员行只存状态 + `byLevel`、归档行字段对齐；`mutation_check` 增三条并修好一条失效替换点。
- P6 快照去重完成（2026-12-06）——概念成员行不再内嵌 quote，行情按 symbol 从 `daily.brief` 取；快照 1,501,937 → 1,304,726 字节（-192.6 KiB），`concepts` 795.3 → 601.1 KB。剩余大头是 `byLevel` 的 spark（550.2 KB），按设计保留。

---

## 七·五、合入前破坏性验证（P3 完成后执行）

> 这六条不过，不谈合入。每条都要留命令/输出，不接受“看起来没问题”。

| # | 验证 | 做法 | 通过标准 |
|---|---|---|---|
| 1 | 缺字段归档事实 | 临时事实表造一条缺 core 字段、`asOf ≤ date` 的行，请求历史页 | 明确空态/缺口，不是 500 |
| 2 | 无 K 线票进清单 | 临时清单加一只没有 K 线的票，请求概念页 + 详情页 | 两页都不崩，显示无数据 |
| 3 | 断网打开快照 | 生成快照后断网打开 | 仍是单文件；**外部资源引用为 0**（`src=`、外链 `href=`、`fetch(`、`@import`、`url(`）；`http://www.w3.org/2000/svg` 是命名空间常量，不算引用 |
| 4 | `overview` 耗时（相对） | 同机、同 state；预热 1 次后连测 5 次取中位数；P3 前先测“改前” | 改后中位数 ≤ 改前中位数 × 1.2；绝对耗时只记录，不作通过条件 |
| 5 | 旧名 grep | 源码（`*.py` / `*.js` / `*.mjs` / `packaging/` Swift）必须 0；现行文档用新名；`docs/archive/` 与带日期历史 PLAN 豁免；`state/` 排除 | 源码 0 命中；现行文档无旧名；`.gitignore` 已覆盖 `*.log` |
| 6 | health 公共字段 | `health_payload()` 产出前端六字段；live = payload + 诊断字段；快照只写 payload | 公共六字段逐键相等；诊断字段只在 live 且在白名单 |

**口径已定（2026-12-06）**：
- 旧名 grep 不做“全仓字面 0”：历史档案保留旧名是记录当时决策，改掉等于伪造历史；`state/*.log` 是运行时产物，`.gitignore` 已用 `*.log` 覆盖，不为 grep 改日志。
- health 不做“完全同构”：完全同构会把 `eventsPath` / `stateIsolated` 写进可分享的静态快照，泄露本地路径且静态页无意义。公共字段走唯一的 `health_payload()`，诊断字段只加在 live。
- 0.14s 不是 `overview` 基线（那是概念页带 `concept` 的测量）。门禁改成相对：同机同 state、预热 1 次、5 次中位数，改后 ≤ 改前 × 1.2；改前数今天现测。
- 快照第 3 条选 A：门禁查的是**外部资源引用**（`src=`、外链 `href=`、`fetch(`、`@import`、`url(`），不是字面 `http`；不为了 grep 把 `SVG_NS` 拆成字符串拼接。
- 无 K 线票的 404 不阻塞当前合入，但语义错误记入 P4：在清单里只是没数据，应为 `200 + 空 series + reason: "no_data"`（或 404 但 code 为 `no_data`），前端显示“未接入”，不是错误框。

### P3 / P4 完成 + 门禁结果（2026-12-06）

P3 已落地：详情页左侧全部标的列表（代码 / 价格 / 涨跌幅三列）、当前行高亮、`↑/↓` 到顶到底停住、窄屏 ☰ 抽屉、在线 `pushState` 软路由、静态 hash 适配；`/api/stock` 已带 `brief` 列表块；health 公共字段抽成唯一 `health_payload()`。
P4 已落地：tick 改为“意图 ctx → 补表 → 新建读取 ctx”；在清单但无 K 线的标的改为 `200 + reason:no_data + 空 series`，不再返回 `unknown_symbol` 404；前端显示“未接入”。

| # | 结果 | 证据 |
|---|---|---|
| 1 | PASS | 注入缺 `close` 的归档事实后，`/api/overview?date=2026-12-05` 返回 200，`gaps` 含“US.SPY daily 的事实行缺字段”，market 3 条 |
| 2 | PASS | 临时加 `US.NOKLINE`：概念页 200，成员行 `haveData:false` 全空；详情页 **200 + reason:no_data + 空 series**；不在清单的未知代码仍是 404 `unknown_symbol` |
| 3 | PASS（语义） | 快照 1.5MB 单文件；外部 `<script src>` / stylesheet / `@import` / `url(` 均为 0；`fetch(` 有 2 处但都在 `if (STATIC)` 之后，快照里不可达；字面 `http://` 1 处是 SVG 命名空间常量 |
| 4 | PASS | `overview` 改前中位数 0.2296s，P4 后 0.2301s，ratio 1.00（上限 1.2）；绝对耗时 ~0.23s |
| 5 | PASS | 源码（`*.py/*.js/*.mjs/*.swift`）旧名 0；现行文档已用新名；历史 PLAN 豁免；`state/` 排除；`.gitignore` 有 `*.log` |
| 6 | PASS | 公共六字段 live 与快照逐键相等；诊断五字段只在 live；测试 `TestHealthPayload` 守住 |

UI 实机验证：侧边栏 166 行、US.SPY 高亮、ArrowDown→US.QQQ、ArrowUp→US.SPY；第一行 ArrowUp 不动、最后一行 ArrowDown 不动；窄屏 ☰ 开合通过（用 CSS 覆盖模拟窄屏，浏览器拒绝 `window.resizeTo`）。

**合入前待办**：P5 / P6 已完成（2026-12-06）；快照体积去重已落地。

**快照体积（2026-12-06，P4 报告带上）**：
- 快照 HTML 1.4 MB；payload 1224.7 KB，其中 `concepts` 792.2 KB、`daily` 305.3 KB（`daily.brief` 192.5 KB）、`stocks` 124.3 KB。
- 多出来的主块是 `concepts`：169 条概念成员行**每行都内嵌完整 quote（含 `periods`）**，而 `daily.brief` 已经存了同一份“全部标的摘要”。同一个 symbol 属于多个概念时还会重复。
- 结论：**能只存一份**。概念成员行只留成员状态（`inPool/cd*/action/...`）和卡片切片 `byLevel`，quote 字段按 `symbol` 从 `daily.brief` 查；快照预计减少约 600 KB。归 P6 去重，不在 P4 插队。

---

## 八、全局验收

- [ ] 每个屏幕只有一次请求、一个 `ctx`、一次 `build`。
- [ ] 前端没有任何屏幕块从 `health` 借数据。
- [ ] “全部标的摘要”只有 `brief` 一个 owner。
- [ ] `quote` 没有被第二处实现或重算。
- [ ] 今日页与归档页的字段对齐，或有声明的历史契约。
- [ ] `tick` 补表后的判定一定读到新事实。
- [ ] 不存在“改一处必须改两处”的常量/字段。
- [ ] 文档里的文件清单与代码一致。
- [ ] 测试全绿；新增结构测试只锁已确认的逻辑。
- [ ] **每项新增都有对应的旧实现被删除；grep 不到旧名字。**

---

## 九、明确不做

- 不重写 L1/L2 公式，不改变 `Fact` 的算法。
- 不引入缓存来掩盖重复调用。
- 不新增平行数据源或第二套列表实现。
- 不为某一屏单独开新端点（除非屏幕契约证明现有总口职责不符）。
- 不在逻辑未确认前写测试。
- 不做与契约无关的 UI 美化。
- **不保留兼容别名、双表、双入口。**

---

## 十、已定决策（2026-12-06）

| # | 决策 | 结论 | 关键理由 |
|---|---|---|---|
| 1 | 屏幕总口数量 | **两个**：`overview` + `stock_page` | 日状态三屏共享一份；个股主对象不同，单独一个口，避免万能口分支/超集 |
| 2 | `Quote` 形态 | **frozen dataclass + 边界 `to_dict()`** | 结构保证字段唯一、不可变；投影必须复制后再加状态；删掉 dict 原地 mutation |
| 3 | 归档页 | **复用 `quote` / `brief`，输入改为“某时点的 fact_index + CD 窗口来源”** | 一份行实现；历史 CD 明确为空，不拿今天信号冒充历史 |
| 4 | 前端导航 | **统一 `pushState` 软路由；静态模式用 hash 适配** | 一个 router、一套 cleanup；不做“侧边栏软切、其它整页刷新”的混合路径 |
| 5 | 契约测试 | **确定性契约测试进 CI 当门禁；治理扫描仍只出事实不阻断** | 代码正确性要拦；ADR/债务/文档漂移只报告 |

对应删除项见第六节「一进一出」。执行顺序按 P1 → P2 → P3 → P4 → P5 → P6。
