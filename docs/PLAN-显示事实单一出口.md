# 计划：显示事实单一出口（修 live / REST 分叉）

> 2026-12-07 立。来源：OpenD 自动刷新上线后，用户问"详情页价格会不会变"，
> 全站排查发现同一页出现两个价格。
> 前几轮一直在问"哪个入口忘了注入"——方向错了。正确的问题是：**为什么一个字段有两个 owner？**
> 二轮修正：`ctx.facts()` 除显示外还有写路径消费者，"记得关 overlay"与被删掉的
> "记得注入"是同一类脆弱。方案从"开关 + 事后改"改成"**两个出口，结构上不互通**"。

---

## 一、现象

| # | 现象 | 后果 |
|---|---|---|
| 1 | 详情页抬头卡价格/涨跌/位置/CD 是 REST 收盘价，图表序列是盘中价 | **同一页两个价格** |
| 2 | 图表 tooltip 的涨跌幅是 REST（`ctx.facts()` overlay 漏 `chg`） | 价格 live、涨跌 REST |
| 3 | 概念页成员行碰巧对——靠 `daily()` 先注入、共用 ctx 的调用顺序 | 顺序一改就坏 |
| 4 | 个股页/概念页停留时不自动刷新 | 数据对，但看不到 |
| 5 | 快照生成时若 OpenD 开着，盘中价会写进静态快照 | 静态产物不纯 |
| 6 | **人工写接口 / CLI 的判定可能吃 live** | 新 ctx 直接 `executor.build()`，overlay 默认开（`app.py:903-904`、`executor.py:842-844`） |

账本页、历史回看、设置页"不变"是**对的**，不在本 Plan 范围。

---

## 二、根因：一个字段两个 owner + 一个可变开关

### 2.1 `b["fact_index"]` 两个 owner

- **账本写入**：`executor.open_event()` (`executor.py:269,276,298`) 和平仓循环
  (`:789,806,809`) 读它的 `f.asOf` 写 `signalAt` / `asOf`
- **显示投影**：`read_model.quote()` (`read_model.py:683-716`) 读它的 `close/chg/position/...`

当前做法：`daily()` 在 `build()` **之后**调 `_inject_live(ctx, b)`，把 `b["fact_index"]`
整份换成 live Fact（`read_model.py:1163-1166`）——改的是账本也在读的那个对象。

### 2.2 `ctx.facts()` 也有写路径消费者

`ctx.facts()` 不是纯显示方法：

- `executor.new_cd_signals()` (`executor.py:128,134`) 用它判 `lagging()` 和取 CD 窗口
- `data_ctx.latest_facts()` (`data_ctx.py:298`) 用它构造 `fact_index` → 判定输入
- 没有出事全靠 `build()` 内 `live_overlay=False` 这一个时序

`live_overlay` 是 `ctx` 上的可变开关，谁都能翻。规则若写成"记得关"，
和被删掉的"记得注入"是同一类脆弱——只是漏法换了方向。

### 2.3 结论

**靠"记得调用"或"记得关"维持的正确，迟早会漏一处。** 必须靠结构。

---

## 三、架构定论

> **一个事实源，两个出口，结构上不互通，读取时分流。**

### 3.1 五条规则

**规则 1：`facts()` 恒为纯 REST，删掉 `live_overlay` 开关**

`data_ctx.py:67,207,343-350` 的开关和 `build()` 里的关/恢复/清缓存全部删除。
`ctx.facts()` 永远返回落盘事实，不再有 overlay 分支。

- `executor.py:128/134/298` 和 `latest_facts()` 天然吃不到 live——**判定/账本结构上不可能混**
- `app.py:903-904` 人工写接口、`executor.py:842-844` CLI 自动修复（原来靠开关"记得关"，其实没关）

**规则 2：一次请求只取一次快照，`live_entries()` 是 live 的唯一访问口**

**构造时取一次** `live_state.snapshot()` 存 `self._live_snap`，一请求一个快照。
不写"第一次用到时再取"——那会让轮询线程在渲染中途换快照，
同一页的汇总卡和图表拿到两个价：从"跨源分叉"变成"跨时刻分叉"。
这不是缓存：没有失效逻辑，生命周期就是一个请求，保证的是"这一屏是同一时刻的"。

**`with_live` 默认 `False`，只有显示入口显式传 `True`**（实施时从原 Plan 的
"默认 True、快照传 False"反过来）。理由：判定/写路径（`executor` / `tick` /
`app.py` 的辅助 ctx）根本不用 live，默认 False 让它们自动不取；
显示入口 `read_model._ctx()` 显式 True。失败方向也安全：
显示漏传 → REST 旧价（看得见）；判定漏传 → 不吃 live（本来就该如此）。
快照 ctx 不传即为 False，不需要"记得关"。

`ctx.live_entries()` 是**唯一读 `_live_snap` 的方法**，返回 `{(sym,lv): Fact}`。
`display_facts()` 和 `display_index()` 都经它拿，**谁都不直接摸 `_live_snap`**——
"只有一处知道 live"才在字面上成立。快照在构造后不变，
`live_entries()` 请求内 memo（`_live_facts`），不每次重建 dict。

`display_facts(level, symbol)`：`facts()` 的纯 REST 列表 + `live_entries()` 的 Fact
整行替换末行（按落盘 key 集合裁剪，见规则 5）。不写缓存、不改 `self._facts`。

显示侧 **5 处**改道（`read_model.py:71,266,286,1185,1217`）：
`_facts` / `_spark` / `_card_by_level` / `stock_facts` / `stock`。
**归档 `_fact_at` 和 `recent_dates` 保持 `facts()`（REST）**——
归档页走日期过滤、日期轴不该冒出今天的盘中日期，改成 live 是错的。
原 Plan 写"7 处全改道"是错的，实施时修正。

**live-only 周期必须单独成行**：`display_index` 允许新增 REST 没有的 `(sym,lv)`，
但 `display_facts()` 若按"REST 打底、覆盖末行"实现，REST 侧返回 `[]` 时
直接返回空——live-only 的票在序列/图表那条路照样显示不出来，两个出口不一致。
`display_facts()` 必须写成：REST 有 → 覆盖末行；REST 空但 `live_entries()` 有 →
把 live Fact 按落盘形状单独成一行返回；两者都无 → 空。

**`bars` 字段口径（实施确定）**：live Fact 的 `bars` 是本次抓数窗口(370)，
REST 末行是累积历史(实测 US.KGC 740)——两个值静默切换会让页面跳。
`display_facts()` 末行**沿用 REST 的 `bars`**，只换价格和指标；
live-only（REST 为空）没有 REST bars 可用，才用 live 自己的值。
测试锁死：REST bars 740 + live bars 370 → display 末行 bars 必须是 740。

**规则 3：CD 保持 REST——`display_window_hits()` 不存在**

`quote()` 的 `cd` 字段走 `view.window_hits` → `ctx.window_hits()` →
`window()` → `facts()`（`read_model.py:699-704`、`data_ctx.py:258-264,250`）。
`facts()` 改纯 REST 后它自然返回 REST——**这是对的，不是漏改**。

**CD 是离散事件，和账本同源**：位置/距离/涨跌是连续量，盘中动没关系；
CD 一动就出现"页面有信号、账本没有"，和事件流对不上。
所以 `FactView.window_hits` 继续指 `ctx.window_hits`，**不加 `display_window_hits`**，
`_hits` 缓存不用分两份（判定和显示读同一个 CD，本来就该一致）。
这条同时消灭了"CD 检测逻辑复制一份"的风险——根本没有第二个窗口实现。

代价：页面 CD 不随盘中动。可接受——它本来就不该动。

**规则 4：`b["fact_index"]` 回归单一 owner，显示索引是派生视图**

- `b["fact_index"]` owner 是 `executor`，恒为纯 REST；账本写入 (`executor.py:269,789`)
  和通知 (`notify_telegram.py:58,83-92`) 读它
- 新增 `ctx.display_index(b)`：REST 打底，经 `live_entries()` 覆盖/新增条目，
  **返回新 dict**，`b` 不动；允许 REST 没有的 `(sym,lv)`
- **不循环调 `display_facts()`**：`live_entries()` 已给出 Fact 直接塞进 index；
  每个 key 调一次 `display_facts` 会拷整段历史，20 只 × 6 周期 × 6 个 `fact_view`
  调用点是几十万次无谓 dict 拷贝
- **请求内 memo**：同一 ctx 上存一份 `self._display_index`，一屏 6 个 `fact_view`
  调用点不重复全量拷贝；ctx 一次请求一个，请求结束自然失效——**不是跨请求缓存，无失效逻辑**
- `fact_view(ctx, b)` 内部取 `ctx.display_index(b)`；`read_model.py:193` 改用 `view.index`
- 删 `_inject_live` (`read_model.py:1151-1166`) 及 `daily()` 的调用

**规则 5：显示末行按落盘形状替换**

`asdict(fact)` 会多出 `symbol`/`level`，以及 `L2_METRICS` 关掉的可选字段。
用 `l2_out._row(fact)` 或等价裁剪，保持末行与历史行 key 集合一致。
`chg` 等字段由此自动是 live——一处改，全站字段齐。
**`_row` 是 L2 私有函数**（下划线开头，L3 直接 import 算越界，`l2_out` 无公开等价）：
实施时在 `l2_out` 加公开导出 `row_of(fact)`（内部转调 `_row`，公式仍只有一处），
`data_ctx` 调它；不许在 L3 复制裁剪逻辑。

**规则 7：快照与历史回看用空 live 快照**

删开关后，`read_model` 内部一律 `display_*`，快照调 `daily()` 照样拿到 live——
"天然纯净"不成立。`snapshot_page.generate()` 默认目标就是**今天**
（`snapshot_page.py:184-199`，tick 同一天反复覆盖），必走 build + display 路径。

做法（`display_live` 标记方案已否）：`RoundContext.__init__` 加构造参数
`with_live=False`（**默认 False，实施时从原 Plan 的 True 反过来**），
**只决定 `_live_snap` 填不填**，不新增第二个状态字段：

```python
def __init__(self, date=None, with_live=False):
    ...
    self._live_snap = live_state.snapshot() if with_live else {}
```

只有 `read_model._ctx()` 显式传 `with_live=True`；快照 `snapshot_page.py:50`
**不传（默认 False 即可，原 Plan 写的显式 `with_live=False` 是冗余的）**。

`live_entries()` 在 `_live_snap` 为空时返回空 dict，`display_facts()` / `display_index()`
自然走 REST 分支——**这是"没有 live 数据"，不是"决定不用 live"**，
不需要委托方法、不存在标记和快照不一致的可能。快照 ctx 不传 `with_live`
（默认 False 即纯 REST，`snapshot_page.py:50`）；历史回看分支同理，不靠日期过滤兜底。

和之前否掉的 B 方案的区别：B 是让 `facts()` 带 live、`build()` 吃到；
这里 `facts()` 恒 REST，构造参数只决定 `_live_snap` 填不填，`build()` 完全不受影响。

失败方向：漏传 → 快照 ctx 加载了 live → 快照含盘中价，静态产物看得见、重生成即可，
进不了账本。

**规则 6：`known_levels()` 并入 live 周期**

`display_index` 允许新增 REST 没有的 `(sym,lv)`，但 `known_levels()` 现在是
`KNOWN ∪ l2_out.fact_levels()`（只读磁盘目录，`read_model.py:94-121`），
不并 live 周期——收藏票只勾了 OpenD 的 15m 会在 `read_model.py:327` 被过滤掉。
实施时比原 Plan 更准：不读配置（配置是意图），而是并 `live_entries()` 里
**实际出现**的周期。`known_levels()` = `KNOWN ∪ 事实表周期 ∪ live 实际周期`。
`PLAN-OpenD未收盘接入.md:372,552` 里的 `ctx.opend_periods` 方案作废——
配置声明了周期但没数据时显示空面板，违背"有才显示"。

### 3.2 Decision 与 Fact 的边界（写进 Plan，不改代码）

`quote()` 的 `close`/`position`/距离走 `display_index`（live），
而 `action`/`canOpen` 来自 `b["decisions"]`（`read_model.py:345,348,1022-1025`，REST）。
这是**有意的分离**：判定认已收盘事实（`CONVENTIONS.md` 三），不能因盘中价改动作。

但同一张卡上"位置说站上蓝梯、动作说应平仓"会像同一时刻的结论。
处理：**页面上把判定字段标为"收盘判定"**，不与 live 行情并排显示得像同一快照。
具体摆法属阶段二（前端），本次不动。

### 3.3 三问

| 问 | 答案 |
|---|---|
| 归谁 | `facts()` → REST 唯一出口（`data_ctx`）；live → `live_entries()` 唯一访问口 + `display_facts()` / `display_index()` 两个派生出口（均 `data_ctx`）；CD → `window_hits()` 保持 REST；显示投影 → `read_model.fact_view` 唯一入口 |
| 走哪条路 | 不新增跨层接口。在 `ctx` 既有总口上分出显示出口，删掉开关和 `_inject_live` |
| 什么形态 | 删 `live_overlay` 一处；加 `live_entries()` + 2 个 `display_*`；构造时取一次快照、`with_live` 默认 False；显示侧 5 处 + index 6 处改道；`known_levels` 并 live 实际周期；`l2_out` 加公开 `row_of`。**不加 `display_window_hits`、`_hits` 不分份** |

---

## 四、前置核实（带源码依据）

| 结论 | 依据 |
|---|---|
| `fact_index` 由 `ctx.latest_facts()` 构造，值是 `Fact` | `executor.py:564`、`data_ctx.py:298-310` |
| `decide()` 不读 `b["fact_index"]`，只用参数 `facts` 自建局部 index | `decide.py:454-471` |
| 账本写入读 `b["fact_index"]` 取 `asOf` | `executor.py:269,789` ← **不能改这个对象** |
| `ctx.facts()` 有写路径消费者 | `executor.py:128,134,298`、`data_ctx.py:298`（`latest_facts`） |
| 人工写接口 / CLI 用新 ctx 直接 `executor.build()`，overlay 默认开 | `app.py:903-904`、`executor.py:842-844`、`data_ctx.py:67` ← **现存洞** |
| `window_hits` → `window` → `facts()`，CD 会随 `facts()` 退回 REST | `data_ctx.py:250,258-264`、`read_model.py:699-704` |
| `read_model` 7 处 `ctx.facts()`：5 处显示改道、2 处归档/日期轴保持 REST | 改道 `:71,266,286,1185,1217`；保持 `:871`（归档日期过滤）、`:1134`（日期轴） |
| `_inject_live` 唯一调用点在 `daily()` | `read_model.py:1147` |
| `known_levels()` 不并 live 周期，live-only 周期会被过滤 | `read_model.py:94-121,327`、`PLAN-OpenD未收盘接入.md:372,552` |
| `asdict(fact)` 字段多于落盘行 | `l2_out.py:111,114,149-160`、`metrics.py:45-79` |
| `live_state` 的 `entry["fact"]` 是 `Fact`，与 index 类型一致 | `app.py:591-597` |

---

## 五、实施步骤

### 阶段一：数据层单一出口（本次全部内容）

阶段一**已完成**（实施记录，非待办）：

| 步 | 文件 | 实际改动 |
|---|---|---|
| 1 | `l2_out.py` | 加公开 `row_of(fact)`（内部转调 `_row`），供 L3 裁剪显示末行 |
| 2 | `data_ctx.py` | 删 `live_overlay` 开关；构造时取一次快照、`with_live` **默认 False**；加 `live_entries()`（唯一读 `_live_snap`，请求内 memo）、`display_facts()`、`display_index()`（请求内 memo）；末行 `bars` 沿用 REST；**不加 `display_window_hits`，`_hits` 不分份** |
| 3 | `read_model.py` | `_ctx()` 显式 `with_live=True`；**5 处**显示读取改道（`:71,266,286,1185,1217`）；`fact_view()` 取 `ctx.display_index(b)`、`window_hits` 保持 REST；`:193` 改 `view.index`；`known_levels()` 并 `live_entries()` 里实际出现的周期（比读配置更准——配置是意图，有数据才显示） |
| 4 | `read_model.py` | 删 `_inject_live()` 与 `daily()` 调用；归档 `_fact_at` / `recent_dates` 保持 REST，`facts()` 恒 REST 天然安全，不靠日期过滤兜底 |
| 5 | `snapshot_page.py` | ctx 不传 `with_live`（默认 False 即纯 REST）；`concept_detail` / `stock_facts` 用同一 ctx |
| 6 | 测试 | `l2-compute/tests/test_display.py` 13 条 + `test_server.py` 假 ctx 补 `display_facts`/`display_index`/`live_entries`（Plan 漏了这步）。① `facts()` 恒 REST ② 整行形状 + live-only 单独成行 ③ `display_index` 新 dict / 不污染 `b` ④ CD 恒 REST ⑤ 真跑 `open_event` 断言 `asOf` == REST ⑥ `known_levels` 含 live-only ⑦ 数据断言守卫 ⑧ `with_live=False` 全 REST ⑨ live-only 出完整 Quote ⑩ `bars` 740→370 不跳 ⑪ 一请求一个快照 |

**不改**：`decide.py`、`executor.py` 的判定逻辑、`ledger/`、`notify_telegram.py`、
所有写盘路径。步骤 1 完成后 `app.py:903-904` / `executor.py:842-844` 自动恢复纯 REST，
无需单独改。

### 阶段二：前端刷新范围与字段摆位（独立，依赖阶段一）

- `autoRefreshAllowed()` 放宽到 `daily` + `symbol` + `concept`，**保留** `!params.date`
- `renderStock` / `renderConcept` 加 `scrollY` 读—恢复
- 判定字段标注"收盘判定"，不与 live 行情并排（§3.2）
- 图表状态靠 `STOCK_LINK`，不动 chart.js

**不在本次改动内**。

---

## 六、验收

### 6.1 契约测试

```
cd l2-compute && python -m unittest discover -s tests
```
**实测 203 个全过**（190 既有 + 13 新增）。既有测试里 `test_server.py` 的两个假 ctx
必须补 `display_facts`/`display_index`/`live_entries`——假 ctx 要实现真 ctx 的接口，
这是 Plan 漏掉的一步。新测试里第 ⑤ 条（真跑写路径断言 `asOf`）和第 ⑦ 条（数据断言守卫）最关键。

### 6.2 对照检查（真实数据）

| 检查 | 预期 |
|---|---|
| 详情页抬头卡价格 == 图表最后一根 `close` | 相等（都是 live） |
| 详情页 tooltip 涨跌 == 卡片涨跌 | 相等（`chg` 已整行替换） |
| 卡片 CD 标记 == 账本事件流 | 相等（CD 恒 REST，盘中不变） |
| `/api/run` 前后 facts / events 不变 | 账本认 REST |
| 人工写接口 / CLI `build` 的判定输入 | 纯 REST（不再靠时序） |
| 概念页成员行情 == 观察台 brief 同行 | 相等，不依赖调用顺序 |
| 静态快照 / 历史回看价格 == 落盘事实表末行 | 相等（默认 `with_live=False`，空快照） |
| live-only 周期（如 15m）在页面可见、名称/概念不空 | 可见（`known_levels` 已并） |
| 只有 live 的记录，`quote()` 出完整 Quote | 不炸、字段齐全（验收 ⑨） |
| `bars`：REST 740 + live 370 | display 末行仍是 740，不跳（真实数据 US.KGC 已验证） |
| 判定 ctx / 写路径 ctx | 不取 live 快照（`live_state.snapshot` 只被显示 ctx 调一次） |
| 渲染中途轮询线程换快照 | 同一页所有价格仍一致（构造时取一次） |
| `_inject_live` / `live_overlay` / `display_window_hits` 全仓搜索 | 0 命中（实测） |

**真实数据验证**（US.KGC，651 行）：字段 key 集合一致、REST 缓存未变、
close 20.25→21.25（live）、bars 740→740（不跳）。

### 6.3 结构守卫

- `ctx.facts()` 无 overlay 分支；**`_live_snap` 只在 `live_entries()` 里被读**
- `display_facts` / `display_index` 只经 `live_entries()` 拿 live，不直接摸 `_live_snap`
- 一屏两个出口读的是同一份构造时快照，不是两次 `snapshot()`

---

## 七、不做的事

| 不做 | 为什么 |
|---|---|
| 造 `LiveFact` 新类型 | 类型相同就是相同（`CONVENTIONS.md` 二） |
| 把账本事件时间改成 live | 账本认已收盘事实（`CONVENTIONS.md` 三） |
| 把通知改成实时行情播报 | 通知是判定播报，和账本同源；改口径是另一个功能 |
| 给前端写第二套 diff 渲染 | 分叉；状态 owner 归 DOM，渲染只有一套 |
| 跨请求缓存 display 结果 | 请求内 memo 足够；跨请求缓存要失效逻辑，是分叉温床 |
| 新增 `l2_in` 转发层 | `CONVENTIONS.md` 一 |
| 顺手改 scheduler / 抓数 / 设置页 | 范围外，看到小毛病记下不动 |

---

## 八、与 OpenD Plan 的三处口径对齐

三份 Plan 各写各的会让实现者拼错，这里定死：

| 口径 | 以谁为准 | 落点 |
|---|---|---|
| live 周期并入 `known_levels` | 本 Plan 规则 6：并 `live_entries()` 实际周期，**不用** `ctx.opend_periods`（配置是意图，有数据才显示） | `PLAN-OpenD未收盘接入.md` 的 `ctx.opend_periods` 方案作废 |
| `canOpen` 取 REST Decision | 本 Plan §3.2 + `CONVENTIONS.md` 三 | 前端阶段二标注"收盘判定" |
| CD 恒 REST | 本 Plan 规则 3（离散事件和账本同源） | 三份文档统一：`window_hits` 不派生 display 版 |
| live 出口命名 | 本 Plan 规则 2/4：`live_entries()` 唯一访问口 + `display_facts` / `display_index` 两个派生出口 | 三份文档统一用这三个名字 |

---

## 九、前置（三项已拍板）

每项都过了三方案对比，按"出错往哪边倒"和"会不会造第二份实现"挑：

| # | 决策 | 否掉的方案 | 为什么选它 |
|---|---|---|---|
| 1 | 快照用**空 live 快照**：`RoundContext(date, with_live=False)`，`_live_snap={}` | ① `display_live` 标记 ② read_model 穿参数 | 标记会和第二状态不一致；read_model 参数要穿 5 个入口。空快照是"没有 live 数据"而不是"决定不用 live"，无委托方法、无第二字段。与 B 方案不同：`facts()` 恒纯，`build()` 不受影响 |
| 2 | `l2_out` 加公开 `row_of(fact)` 转调 `_row` | ① L3 直接 import `_row` ② L3 自己裁剪 ③ live_state 改存 dict | ① 越界 ② 第二份实现 ③ 两种形状并存。`row_of` 一行导出，公式仍一处 |
| 3 | 测试放 `l2-compute/tests/test_display.py` | ① l3 新建 tests ② 塞进 `test_server.py` | ① 要复制 sys.path ② 辨识度差。现有 sys.path（`test_server.py:14-19`）已覆盖 L3，按主题分文件是项目既有模式 |

**已核实**：`ctx.latest_facts()` 全仓只有 `executor.py:358` 一个调用点（`l3-analysis/改代码前必读.md:91` 是文档不是代码）；
`app.py:903-904` 人工写接口调 `executor.build()` 后只走 verdict / 事件写入，不调 read_model，判定走 `facts()` 恒 REST，这条路径无需改；
`l2-compute/tests/` 的 sys.path 覆盖 L3（`test_server.py:14-19`）。

**没有未定项了**：§九 三项已拍板，可以开工。

---

## 十、一句话

**判定与显示从同一份 REST 事实在读取时分叉；
一次请求一个快照，live 只从 `live_entries()` 出；
连续量（价格/位置/距离）走 live，离散事件（CD/判定/账本）恒 REST。**
