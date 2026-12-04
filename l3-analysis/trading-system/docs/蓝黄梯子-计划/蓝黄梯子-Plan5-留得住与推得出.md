# Plan 5 · 留得住 + 推得出（Message + Snapshot）

> 阶段 5 / 产出 `notify.py`、`state/messages.jsonl`、`snapshots/`、移动端
> 闸门 **G-5**：重复跑不重推、快照不被今天的代码改写、推送失败必须留痕

## 零、入场条件（先说清楚能做什么）

| 事实 | 现值 | 对阶段 5 的影响 |
|---|---|---|
| 影子运行 G-3 | **0/5 日** | 通知"什么时候该响"没有真实样本，只能按规则造 |
| `events.jsonl` | **0 字节** | 快照会是空页；能验证结构，验证不了内容 |
| 穿出/跌破信号 | 9 条（今天），**全是 `not_in_pool`** | Message 只发 open/close/anomaly → **今天生成 0 条**，P5-a 要造样本 |
| `snapshot.py` | **已被 L3 六区快照占用** | 新文件叫 `snapshot_page.py`（放 `server/`），不叫 `snapshot.py` |

**所以阶段 5 可以现在开始，但只能做到"结构对"。**
判定"该不该响"要等真实交易，那是 Plan6 P6-b 之后的事。

## 一、先定形状（这一节不写代码）

前四个阶段的教训：**先画界面再补语义，一定返工。** 所以先把两个原语定死。

### 1.1 Message：从 Decision 和 Anomaly 生成，**skip 不发**

**先定两条，这两条决定今天能生成几条：**

> ① Message 只从 `Decision.action ∈ {open, close}` 生成，**`skip` 一律不发**。
> ② Anomaly **只发 `severity=warn` 的**，常态汇总类只进页面、不推送。

为什么 ①：

- `skip` 有两类——"本来就没资格"（`not_in_pool` / `already_open` / `lifecycle_used`）和"被放弃"（额度/概念）。
- **今天 9 条穿出全是 `not_in_pool`**（观察池 0 只）。发出去就是 9 条"穿出"，点进去写着"未入池、不可开仓"。
- 噪音的代价不是烦，**是你会关掉通知**。关掉之后真信号也收不到，等于没有通知。

为什么 ②：今天 `build()` 的 anomalies 有 **1 条 `out_of_scope`**（41 只清单外文件）。
按"异常都发"的口径，它会天天来一条 `anomaly|out_of_scope||2026-12-04`——
日期一变就是新键，于是**每天一条**。这正是"习惯性无视"的起点。

所以异常分等级：

| kind | severity | 推送 | 理由 |
|---|---|---|---|
| `position_no_bar` | warn | ✅ | 持仓卡死，平不掉 |
| `orphan_close` | warn | ✅ | 账本少一笔 |
| `missing_index` | warn | ✅ | 破位数不可信 → 额度可能算错 |
| `market_stale` | warn | ✅ | 全市场过期，本轮不开不平 |
| `duplicate_watch` | warn | ✅ | 同一票被入了两次池 |
| `open_without_tradeId` | warn | ✅ | 无法配对平仓 |
| `stale_data` | info | ❌ | 逐只落后，页面能看 |
| `out_of_scope` | info | ❌ | 41 只旧文件的常态 |
| `missing_data` | info | ❌ | 清单里缺文件，页面能看 |
| **未知 kind** | warn | ✅ | **不能默认静默**——新加的异常类型不报，等于白加 |

**"不发"≠"不报"。** info 类仍然进 `/api/anomalies`，只是不打扰人。

**所以今天跑 `notify` 的正确结果是 1 条 open/close + 0 条异常 = 1 条消息？不是——是 0 条。**
今天没有 open/close（全 skip），`out_of_scope` 是 info。**净结果 0 条。**

G-5a 因此**不许拿今天当样本**——必须造一个 `open` 来验（见 §二）。

### 形状：信封 + 七字段

`messages.jsonl` 里所有行都有 `type`，读的时候按 `type` 分派，**不靠"有没有 title"猜**：

```json
{"type":"message","id":"msg-20261204-160500-01",
 "kind":"open","symbol":"US.BOTZ","level":"daily","severity":"action",
 "title":"BOTZ 穿出上沿","body":"收盘 31.44 > 上沿 31.33，CD 11-27，额度内，开 1 笔",
 "dedupKey":"open|US.BOTZ|daily|2026-12-03T16:00:00-05:00",
 "createdAt":"2026-12-04T16:05:00-05:00","read":false}
```

| 字段 | 值从哪来 | 为什么必须有 |
|---|---|---|
| `type` | `message` / `read` / `delivery` | 一个文件三种行，没有 type 只能靠猜字段 |
| `id` | `msg-YYYYMMDD-HHMMSS-序号` | read / delivery 都要引用它 |
| `kind` | `open` / `close` / `anomaly` | 页面按类型上色、按类型排序 |
| `symbol` `level` | 从 Decision / Anomaly 原样搬 | **不补这两个，页面只能去拆 dedupKey 字符串——那是把键当字段用** |
| `severity` | `info` / `warn` / `action` | ⚠️ **不叫 `level`**，见下 |
| `title` `body` | 人话，不是原因码 | 通知是给人看的 |
| `dedupKey` | 见下 | 去重 |
| `createdAt` / `read` | `timeutil.now_iso()` / 由 read 行推导 | |

**`severity` 不能叫 `level`（这是架构 3.7 的旧错）：**

3.7 原来把消息等级写成 `level`，但 `level` 在 Fact / Signal / Decision 里一直是**周期**（daily/30m）。
两个 `level` 撞在一起，页面写 `"/?symbol=" + m.symbol + "&level=" + m.level` 就会得到
`?levels=action`——跳到详情页是 404，而且很难查。**消息等级叫 `severity`，`level` 永远表示周期。**

### 三条规矩（P6-b 之前不许改）

1. **dedupKey 按 kind 拼，且不含标题**
   - `open|{symbol}|{level}|{signalAt}`
   - `close|{tradeId}`
   - `anomaly|{kind}|{symbol}|{date}`
   - **不许用 `title` 或"当前时间"做键**——标题改一个字就变成新消息，重复推就是这么来的
   - 也不许用原始的 `cross_up|...`：那是 **Signal** 的语义，消息对应的是**判定**，两者不是一回事

2. **只追加，已读也是追加**

   ```json
   {"type":"read","id":"msg-20261204-160500-01","at":"2026-12-04T18:20:00-05:00"}
   ```
   不改旧行。理由和事件流一样：能改的记录等于没有记录。

3. **投递（delivery）也是追加，不是改状态**

   ```json
   {"type":"delivery","id":"msg-20261204-160500-01","attempt":1,
    "state":"failed","channel":"webhook","error":"401 unauthorized",
    "at":"2026-12-04T16:05:03-05:00"}
   ```
   `state` = `pending` / `sent` / `failed`；重试就再来一条，`attempt` 递增，读时取最大的那条。
   **这是 P6-b 的地基，不是实现细节**——七字段里没有 state，而消息行又不许改，
   不加 delivery 记录，P6-b 一定要破"只追加"。

### 谁生成、放哪、被谁调用

| 项 | 定 |
|---|---|
| 模块 | `l2-processing/notify.py`（与 decide / executor 同级） |
| 输入 | **一次 `executor.build()` 的结果**，不自己再 scan + decide（否则第三条链路） |
| 触发 | tick：`notify.generate(b)` —— **复用 executor 那份 b**；CLI：`python notify.py`（自己 build，只用于写事件之前或手动补发） |
| **禁止** | **在 GET 里调**——`/api/daily` 是读接口，调 notify 就变成"看一眼页面就产生一条通知" |
| **禁止** | **`--date` 参数**。见下 |
| 文件 | `paths.messages_path()` → `trading_state_dir()/messages.jsonl`，这样 `TRADING_STATE_DIR` 能连锁一起隔离 |

**为什么不能有 `--date D`：**

`executor.build("daily", D)` 里的 `D` **只是一个标签**，扫描的仍然是今天的数据
（`scan.scan_all` 不看 D）。所以 `notify --date 2026-12-03` 会生成
"12-03 的开仓消息 + 12-04 的行情"——这就是 PRD 3.5.1 禁止的后见之明，
而且它比页面上错更难发现，因为通知**一发出就收不回来**。

历史回放要等 `decisions` 也落盘（和 Fact 一样），那是 P5 之后的事。

### 1.2 Snapshot：是**产物**，不是投影

| 项 | 规则 |
|---|---|
| 文件 | `snapshots/YYYY-MM-DD.html`，一天一份 |
| 当日重跑 | **覆盖**（当日以最后一次为准） |
| 历史日 | **永不覆盖**。重跑昨天 = 篡改证据 |
| 内容 | 当天 `read_model.daily()` 的输出，冻结成 HTML |
| 体积 | 单文件、CSS/JS 全内联、< 2MB |
| 索引 | `snapshots/index.html`，按月分组，一行一天 |
| 导航 | 每页「← 前一日 / 后一日 →」 |

**一条硬断言（G-5b 就验它）：**

> 用今天的代码重新生成 12-03 的快照，文件**逐字节不变**。

做到这条的唯一方法是：**历史日不许重新生成，只许读。** 生成器里必须有
`if 目标文件已存在 and 日期 < 今天: 直接退出`。

**为什么快照必须先于推送做：** 风险不对称。
快照错了你翻文件能发现；通知错了你**会以为它通知了**，然后漏掉一次真实信号。

## 二、四段交付（按可验证性排序）

| 段 | 内容 | 闸门 | 能现在做吗 |
|---|---|---|---|
| **P5-a** | `notify.py`：Decision/Anomaly → Message，入库不推送 | **G-5a** ✅ | ✅ 完成（2026-12-04） |
| **P5-b** | 每日快照：生成器 + 索引页 + 前一日/后一日导航 | **G-5b** ◐ | ◐ 12-05 复核抓出两条假绿，已修，待复核 |
| **P5-c** | 推送渠道 + 失败留痕 + 补发不重复 | **G-5c** | → **并入 Plan6 P6-b**（G-3 已跳过） |
| **P5-d** | 移动端：pinch 缩放、卡片化 | — | ✅ 完成（2026-12-04，待真机确认） |

P5-a 已交付（2026-12-04，含二次复核三条）：
- `l2-processing/notify.py` —— `from_build()` 纯函数 + `append()` 幂等写 + `generate(b)` 主入口 + `run()` CLI
- `paths.messages_path()` → `trading_state_dir()/messages.jsonl`（`TRADING_STATE_DIR` 连锁隔离）
- `constants.LEVEL_CN` —— 级别中文名（标题写"BOTZ 日线 开仓"而不是"BOTZ daily"）
- 未知 anomaly kind 默认 `warn`：新加的异常类型不报，等于白加
- 0 条时不碰文件（原来会建出一个空的 `.lock`，看起来像"写过了"）
- `tests/test_notify.py`（与 test_engine / test_server / test_snapshot 同目录）13 项

**二次复核修的三条（都是"会静默失效"型）：**

| # | 问题 | 修法 |
|---|---|---|
| 1 | 异常键写成了 `anomaly\|kind\|symbol`（无日期），与本节定义相反；异常修好后复发**永远不再提醒** | 补回 `\|{date}`：同日一次，跨天是新的提醒 |
| 2 | `run()` 自己又 build 一次。executor 写完后 derive 看到"已持仓"→ `already_open` → 过滤后 0 条，**账本记了、通知没发**，日志还显示"0 条" | 加 `generate(b)` 主入口（tick 传同一份 b）；`run()` 保留但检测到当天已有 open/close 就显式报警 |
| 3 | `append()` 序号每次从 01 开始，同一秒两次写入会撞 id | 先扫该秒已有最大序号，从下一个开始 |

P5-d 已交付（2026-12-04）：
- **双指缩放**：改 `svg.style.width`（有 viewBox，矢量放大不糊），缩放后按手指中心回正滚动位置；`MIN 1 → MAX 3`
- **单指平移**：容器 `overflow-x: auto`，天然支持；`touchmove` 用 `passive:false` 只在双指时 `preventDefault`，单指不抢滚动
- **点按十字线**：`touchstart/move` 跟随，抬手 3 秒后自动收
- **观察池 / 概念表手机变卡片**：`td[data-th]` + CSS，一行一张卡，字段名靠 `::before` 显示
- 账本手机只留核心列（`hide-sm`：观察天 / 最大浮盈 / 最大浮亏）

⚠️ **只做了代码层验证**（静态资源 200、`node --check`、65 项测试），没有真机。
pinch 的实际手感（两根手指会不会误触页面缩放、放大后横向滚动是否跟手）要你在手机上过一遍。

### G-5a · 消息幂等（样本必须造，不能拿今天）

今天：9 条穿出全 `not_in_pool`（skip 不发）+ 1 条 `out_of_scope`（info 不发）= **0 条消息**。
真空跑一遍"只多 0 条"会假通过，所以样本必须造。

造样本：临时 `TRADING_STATE_DIR` 写一条 `watch_add US.BOTZ`（它今天真穿出），
再跑 `notify` —— 这才有 1 条 `open` 意向。

```
① 只有 skip 时跑        → 0 条（且要明确输出"0 条"，不静默）
② 造 watch_add US.BOTZ  → 1 条 open
③ 连跑 3 次             → 仍然 1 条
④ 改标题文案再跑        → 仍然 1 条（键里没有标题）
⑤ 加一条 warn 异常      → 才多第 2 条
```

### G-5b · 快照冻结

```
① 数字可追溯，但要分三类查（一句话说不清，会让人以为快照错了）：
   - 行情类（close / blueUpper / position / chg20）→ output/YYYY-MM/facts-YYYY-MM-DD.jsonl
   - 额度类（quotaPct）→ rules/config/params.json 的 quotaByBreach + 当日四指数 position
   - 状态类（watchlist / positions / ledger）→ events.jsonl 截断到当日
② 重跑生成器 → 历史日文件 md5 **和 mtime 都不变**
   （只验 md5 是空验证：一个"看到文件存在就退出"的实现当然不变；
     要能证明它压根没重新算，日志里必须有 skipped 原因）
③ 断网双击打开 → 正常渲染（CSS/JS/图全内联）
④ 文件 < 2MB
⑤ **PRD「放弃了哪几只」必须列名字**：造 2 条 skip（一条 quota_insufficient、
   一条 concept_limit）→ 页上要出现这两只的代码，只给"额度不足 2 只"是没答完
⑥ **口径不许混**："被放弃"（钱/概念/现金）和"没资格"（not_in_pool / already_open /
   lifecycle_used）要分成两张表说。今天 9 条全是 not_in_pool——把它们标成"放弃原因"
   会让人以为今天放弃了 9 只
⑦ **模块在 `server/` 下**：`l2-processing/snapshot_page.py` 不许存在（否则它就是反向依赖 read_model）
```

⑤⑥ 是 12-05 补的：原闸门只验了"能生成、不覆盖、挡未来"，
**没验 PRD 要的字段有没有真的出现在页上**，于是打了一个假绿。

### G-5c · 推送失真

```
① 重复跑 3 次 → 只收到 1 条
② 故意填错 token → 消息标 state=failed，页面 /api/messages 能看到失败
③ 修好 token 后补发 → 补发成功，且不产生第二条
```

## 三、五条硬约束（对治我前四阶段的老毛病）

这不是提醒，是**可执行判据**。违反一次就该在评审里被指出来。

| # | 约束 | 怎么算违反 |
|---|---|---|
| 1 | **新概念先登记 owner** | `rules/所有权.md` 的表里没有它，代码里已经有两处实现 |
| 2 | **每个端点必须写空态和失败态** | 只写了 200 的正常形状，`[]` 或 500 时页面会崩 |
| 3 | **"以后处理"必须落成 anomaly 或债务单** | 代码里出现"留给异常清单"但没有对应检出逻辑 |
| 4 | **测试写"它可能怎么错"，不是"它现在怎么对"** | 只测 happy path；或者断言常量而不跑行为 |
| 5 | **代码与文档同轮改完** | 改完 `grep 旧名字` 还能命中 |

第 4 条展开一下，这是前四次最贵的一条：
**每个 bug 的修法必须配一条反向测试**——不是"现在能过"，是"如果把它改回去，测试会红"。
所以 P5 的每个闸门都要有一个"故意改坏"的验证步骤。

**2026-12-05 加：这句话原来是口号，现在是脚本。**

用户看过后指出"你把代码抄一遍然后说写了测试，脱裤子放屁"。判据落地成
`l2-processing/tests/mutation_check.py`：把实现逐条改坏，确认对应测试变红。

三条自证特征（中一条就等于没测）：

| 自证写法 | 为什么没用 |
|---|---|
| `assertEqual(f(x), f(x))` / 同一个函数调两次互相比 | 两边是同一个函数，**永远相等** |
| 只断言"字段存在"，不断言"值是多少" | 把字段表抄了一遍，实现删了字段才红，写错了不红 |
| 断言定义式 `cash == capital - cost - realized` | cash 本来就是这么定义的，**恒真**，还会盖住漏算佣金的 bug |

**判据只有一条：改坏它，红不红。** 不红 = 删掉重写。

## 四、命名冲突（必须先解决）

`l2-processing/snapshot.py` **已被 L3 六区快照占用**（`快照_YYYY-MM-DD.json`，给分析用）。

新的每日快照页**不能也叫 snapshot**——`import snapshot` 取谁取决于 `sys.path` 顺序，
这正是所有权文档要防的"同名两份"。定为：

```
l2-processing/server/snapshot_page.py → 生成 snapshots/YYYY-MM-DD.html（本 Plan）
l2-processing/snapshot.py             → L3 六区快照（不动，不是同一件事）
```

两个产物不同：一个是**给人看的静态页**，一个是**给分析用的 JSON**。
在 `rules/所有权.md` 里登记，否则下一个人一定会混。

**⚠️ 2026-12-05 修正：它必须在 `server/` 下，不能在 `l2-processing/` 根目录。**

第一版放在根目录，结果它 `import read_model`，而 `read_model` 在 `server/`——
**叶子反向依赖上层**，能不能 import 成功取决于 `sys.path` 先插了谁。
那是靠运气跑，不是靠结构跑；换个入口（cron、测试、L3 脚本）就可能 ImportError。

判据：**看它 import 谁。** 只要 import 了 `server/` 里的东西，它就在 `server/` 下。
L3 侧不需要 import 这个模块，只需要 `snapshots/*.html` 这个产物——
产物跨层没问题，模块跨层反向依赖不行。

## 五、不做

| 不做 | 为什么 |
|---|---|
| 真实推送渠道（Telegram/webhook）排第一 | 先本地消息表，能看见再谈推（架构 1111） |
| 快照里放完整 K 线 | 20 只 × 5 周期 ≈ 6MB，手机直接卡死 |
| 历史日重新生成快照 | 那是用后见之明伪造当时 |
| SSE / 实时推送 | 单人、一天看几次，轮询够用 |
| 原生 App | 响应式 + 加主屏 |

## 六、做完的标志

- [ ] `notify.py` 造样本后能生成 1 条 open 意向，title/body 是人话不是原因码
- [ ] **不造样本时生成 0 条**，且这个 0 是明确输出的，不是静默
- [ ] 同一天跑 3 次，`messages.jsonl` 只多 1 条
- [ ] 已读是追加一条 `read`，投递是追加一条 `delivery`，旧行一个字没改
- [ ] 消息带 `kind/symbol/level`，页面能从消息跳到 `/?symbol=US.XXX`
- [ ] `snapshots/2026-12-04.html` 单文件、< 2MB、断网能开
- [ ] 重跑生成器，历史日 md5 不变
- [ ] 推送失败在页面上看得见（`state=failed`）
- [ ] 375px 下三个视图能看，图能 pinch 缩放
- [ ] `grep -rn "TODO\|以后\|留给" l2-processing/ server/` 每一处都有对应 anomaly 或债务单

## 七、文档要一起改的三处

| 位置 | 错 | 改成 |
|---|---|---|
| 架构 **3.7 Message** | 字段叫 `level`（和 Level 原语撞名）；dedupKey 示例是 `cross_up\|...`（那是 Signal 语义） | 补 `type/kind/symbol/severity`；`level` 只表示周期；示例改 `open\|US.QQQ\|daily\|...` |
| PRD 验收 14（933 行） | "（**P4** 阶段，见**第十章**）" —— 章节号错（全文到第九章），阶段号错 | "（**P5** 阶段，形状见架构 3.7）" |
| PRD 947 行 | "已改为必做（**P4**，见 … 7.5）" —— 阶段号错 | "（**P5**，形状见 3.7；运行时序见 7.5）" |

⚠️ 架构 **7.5 是存在的**（1278 行"一天的运行时序"），里面确实写了 tick 里 `scan → decide → executor → notify`。
我之前判它悬空是错的，别删这条引用——但它是**运行时序**，不是 Message 的形状，形状仍然只看 3.7。
