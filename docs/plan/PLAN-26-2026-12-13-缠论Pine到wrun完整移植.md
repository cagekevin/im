# 缠论 Pine → wrun 完整移植：先调查差异，再定架构

> 2026-12-13 立。**调查 + 方案文档，不改代码、不改那个 wrun 脚本。**
> 起因：用户指出 OpenMarket AI 移植的 `chanlun_pine`（文件 `~/Downloads/Untitled-1`，604 行）跟 Pine 原版（`/tmp/chanlun_core.pine`，2164 行）"信号显示等好多地方不一样"，要求不要随随便便移植，先查清所有不同点，再从架构上完整正确地移植。
>
> **本 Plan 只回答两件事**：① 到底哪里不一样（逐项，带证据）；② 要从架构上做对，该怎么做、按什么顺序做、怎么验收。

---

## 零、一句话结论

派生的 wrun 脚本把 Pine 的**结构序列**（分型→笔→中枢→背驰→信号→预判）在语法上搬过来了，30 个设置也**全部接线**（已核实，见 §2），但有三类根本问题：

1. **架构选错**：把"只在最后一根 bar 全量重算"当成重算策略，与 wrun 的执行模型冲突（forming bar 收盘会再算一次、句柄按快照恢复），直接导致实时盘里结构闪烁、显示不稳。
2. **口径未核实**：MACD 面积从"逐笔累加 hist"改成"全局前缀和 + base 偏移"，是等价性未知的重写；两个 MACD 实现是否逐位一致也没验证。背驰面积一变，B1/S1 全变。
3. **能力缺失被当成静默丢弃**：`timenow`、历史逐根回放、完整状态导出、静态告警文案四项没搬，且没有统一登记，用户只在图上看到"少东西"，不知道为什么。

**判断**：不是在现有 604 行上"再改几行"能修好的。要按本 Plan 重建架构，一次做对。

---

## 一、调查方法（可复现）

| 步骤 | 做法 | 产物 |
|---|---|---|
| 1 | 拉 Pine 原文 `curl .../chanlun_core.pine -o /tmp/chanlun_core.pine`，2164 行 | 原文 |
| 2 | 读 `~/Downloads/Untitled-1`，604 行 | 派生版 |
| 3 | 逐函数对照：Pine 19 个函数 vs wrun 21 个函数 | §2 差异表 |
| 4 | 逐设置核对接线：`grep` 每个设置的 reader 与使用点 | §2.1 |
| 5 | 查 wrun 官方文档核实接口语义（执行模型/句柄/MACD/容量/设置） | §3 前置 |

**工具与数据源**：Pine 原文 GitHub raw；wrun 文档 `openmarket.xyz/wrun/*.md`；两个文件都是采集时快照。

---

## 二、完整差异清单（逐项，带证据）

### 2.1 设置项：全部接线，不是问题源

核实结论：Pine 30 个 `input.*`，wrun 30 个 `param.*`，一一对应；每个都在 `onStart()`（524–533 行）用正确的 reader 读取（`bool→pb_`、数字→`p_`），且每个变量至少被用 3 次。

| 用户抱怨 | 核实结果 |
|---|---|
| "一个按钮管所有设置" | 不成立。30 个独立 param，无 `presets()`，无 `when` 总闸 |
| "设置全不生效" | 不成立。`show_buy_signals`→420 行、`area_ratio_threshold`→288/300 行等，均有落点 |

**结论**：不在这上面浪费时间。wrun 官方常见错误页列的三个静默失效（never read / read before start-up / read only inside branches）在本脚本里都没犯。

### 2.2 架构层差异（真正的根）

| # | 方面 | Pine 原版 | wrun 派生版 | 影响 |
|---|---|---|---|---|
| A1 | **重算时机** | `needFullRebuild = islastconfirmedhistory or (isconfirmed and not ishistory)`（1438 行）：历史加载完成一次、实时 bar 收盘时重建；未收盘 tick 不重建结构 | `if (!bar.isLast()) return`（570 行）后无条件 `build*`；forming bar 每次重新评估都全量重建 | 实时盘结构反复重算、闪烁；与 wrun 快照恢复语义叠加 → 显示不稳 |
| A2 | **回调模型** | Pine 每根 bar 执行一次，脚本靠 `barstate` 分流 | wrun 文档：每 bar 一次，forming bar 最多每秒重新评估一次并合并；**收盘后再以 closed bar 算一次，`bar.isLast()` 为 false** | 派生版在 closed 重算那次直接跳过所有 build，最后一次画的东西在收盘重算里没了 → 图可能闪掉/不一致 |
| A3 | **状态持久化** | `var array`  Across bar 累积 mergedBars；确认时全量重建下游 | `Pool`/`List` 模块级预分配，环形缓冲 + `bar_base` 偏移 | 状态模型不同，需要按 wrun 快照语义重新设计，不能照搬 |
| A4 | **句柄生命周期** | `line.new/label.new` 每轮 `delete()` 再重建，Pine 自己管 | `HandlePool` 复用；wrun 文档：句柄跨 bar 保持身份、forming bar 前恢复快照、最多 1000/kind、1500 总、每 run 2000 绘图 | 派生版 `line_pool(0,500)+box(500,500)+label(1000,500)` 合法但语义要重新对齐；超过 2000 绘图会截断 |
| A5 | **数据窗口** | Pine 依赖全历史 K 线（5000 根上限来自 `max_lines_count` 等） | wrun 图表加载多少算多少，pan-back 重跑；candle input `bars` 1–5000 | 派生版假设 5000 根环形缓冲，实际窗口由图表决定，需显式声明 `warmup` 与窗口口径 |

### 2.3 算法层差异（口径未验证）

| # | 函数 | Pine | wrun | 风险 |
|---|---|---|---|---|
| B1 | **MACD 面积** | `calcMacdArea`（609）：`sum(hist[start..end])`，直接逐根累加 | `macdArea`（106）+ `macd_prefix` 前缀和 + `bar_base` 偏移（539–546） | **等价性未证**。环形缓冲 evict 时 `macd_prefix_base` 的取值、NaN 兜底、起止索引都可能 off-by-one，背驰面积一错则 B1/S1 全错 |
| B2 | **MACD 实现** | `ta.macd` | `new Macd(12,26,9)` kit | 文档只保证"非有限输入行为与 ta.macd 一致"，EMA seed 明确（首 period 均值），但**未声明与 TV 逐位一致**；需在同数据上比对 |
| B3 | **背驰扫描** | `detectTrendBeiChi`（645）：预计算 `areaByStroke[]`，双循环 O(m²) | `buildBeiChi`（267）：循环内现算 `macdArea` | 现算能算出相同值则等价，但配合 B1 的前缀和，误差被放大 |
| B4 | **笔/中枢/信号/N/M6** | 已逐函数对照：`buildBi`/`identifyZhongShu`/`detectThird`/`detectSecond`/`filterSpacing`/`scoreSignal` 等 | 派生版对应函数逻辑一致 | 逻辑一致，但**必须在同一数据源上逐位置比对结果**，不能靠肉眼 |
| B5 | **信号标签文字** | 多行：`★{score} {type}\n价格\n止损 {sl}`（1824–1836） | `sb_*` 拼接，含 `sb_char(10)` 换行（446–454） | 基本一致，但风格/句柄复用可能丢样式，需在图上核对 |
| B6 | **预判面板** | 完整六类 + 描述文本 + 状态 + 缓存（`computePredictions` 1156，`predictionsCached` 1897） | `buildPredictions`（345）：只留最新中枢快照，描述文本简化，无缓存 | **少了一整个生命周期**：状态描述、`形成中`/`观察背驰`细分、6 行完整内容不齐 |

### 2.4 能力缺失（wrun 平台限制，不是 bug）

| # | Pine 有、wrun 没有 | 派生版处理 | 性质 |
|---|---|---|---|
| C1 | `timenow` 墙上时钟 | 改成 `bar.closeTime()` | 平台不提供实时钟，需接受差异并显式标注 |
| C2 | 历史逐根回放（每根历史 bar 的结构状态） | 只算最新一根 | 派生版的 `if (!bar.isLast()) return` 直接放弃历史，需新架构解决 |
| C3 | 完整状态导出 | 只暴露底层函数 + 中枢表 | 若只用于看图可接受；要接 L2 则不够 |
| C4 | `alertcondition` 静态文案 | 改成 OpenMarket alert 规则 | 需重建，且告警只在实时 bar 有效（C1 相关） |

---

## 三、架构前置（已核实，不可猜）

以下都是查 wrun 官方文档得来的，是这个 Plan 的输入，不是复查项：

1. **执行模型**（`core-concepts/execution-model.md`）：`onStart()` 每轮一次、在首 bar 前；`onBar()` 每 bar 一次。forming bar 每次更新前**恢复最后一根 closed bar 的模块状态+句柄快照**，收盘后再以 `bar.isLast()=false` 算一次。改设置 → 对 loaded bars 重跑，不重编译。**有跨 bar 状态的文件，pan-back 会重跑全部 loaded history。**
2. **句柄**（`presentation/drawing-objects.md`）：句柄跨 bar 保持身份，`HandlePool` 是 Pine `max_*_count` 的移植；复用句柄保留上次样式，必须每次重设；每 kind ≤1000、总 ≤1500、每 run 绘图 ≤2000。
3. **内存**（`core-concepts/collections.md`）：模块上限 **4 MiB**；`Pool(capacity)` 构造时预分配 `capacity+1` 个对象，不增长；跨 bar 容器都算进 4 MiB。
4. **MACD**（`functions/oscillators.md`）：`new Macd(12,26,9)`，`.hist = macd - signal`；EMA seed 为首个 period 有限值的均值，首值在 `slowPeriod-1`；signal 首值 `slowPeriod+signalPeriod-2`；非有限输入行为同 `ta.macd`。**需比对，不可假设一致。**
5. **命名空间**（core-concepts）：metrics/metric_get 等按 ID 取数；OpenMarket MCP 按 workspace 取激活图表；无全局指标名索引。
6. **设置**（`settings/*`）：15 种 param kind；reader 在 `onStart()` 起可读；改设置重跑 loaded bars。

---

## 四、架构方案（怎样才算"完整正确移植"）

### 4.1 总原则：不做"逐行翻译"，做"口径等价 + 平台原生重写"

Pine 和 wrun 是两个执行模型。**正确做法不是把 Pine 的 2164 行逐行翻成 wrun，而是保证：同一份 K 线输入下，M1–M6 每一层的结构序列、信号、预判数值与 Pine 逐个相等（在允许误差内）**，用 wrun 原生的方式实现。

三条硬规矩：

1. **唯一口径源**：所有"笔的最小间距、背驰面积比、中枢宽度"等口径，只在 wrun 脚本的参数区定义一次；Pine 原文作为**对照基准（oracle）**，不作为运行依赖。
2. **分层怎么做由 wrun 决定**：Pine 的 `needFullRebuild` 是 Pine 执行模型的补丁；wrun 要用 `bar.isClosed()` + 快照语义原生实现，不照搬 `if (!bar.isLast()) return`。
3. **无未来函数**：所有计算只能用"截止当前 bar 已确认"的数据；预判面板的状态判定要用信号当根的值，不用未来笔（Pine 已这么做，见 1048–1052、1763、1809）。

### 4.2 建议的分层（对齐本项目"防分叉"约定）

```
第 0 层 数据准备（wrun 原生）
  - 在 onBar() 里逐根累积：mergedBars、macd hist、Atr、MA
  - 只在 bar.isClosed() 时提交一根确认 bar
  - 环形缓冲容量按"实际需要的最少根数"定，不用 5000 拍脑袋

第 1 层 结构计算（纯函数，无状态）
  fractal → 笔 → 中枢 → 背驰 → 信号
  输入：确认后的序列 + 口径参数
  输出：结构数组
  触发：仅当确认 bar 变化时重算（不是每个 tick）

第 2 层 预判计算
  基于第 1 层 + 当前价，按 Pine computePredictions 六类完整实现
  带缓存语义（wrun 里靠"输入未变则不重算"实现，不用 timenow）

第 3 层 呈现
  - 绘图：HandlePool 复用，每次 set 全部样式（句柄保留上次样式）
  - 表格：按 Pine 7×8 结构，缺值清空
  - 告警：实时 bar 触发，条件与预判阈值一致
```

### 4.3 逐个差异的处理决定

| 差异 | 决定 |
|---|---|
| A1/A2 重算时机 | **重写**：改为 `bar.isClosed()` 提交确认 bar；结构重算只由"确认集合变化"触发；forming bar 只更新预判面板与告警，不重建 M1–M5 |
| A4 句柄 | **保留 HandlePool**，但每次 `next()` 后重设全部样式；库容量按实测接线数定，不超 1000/1500 |
| A5 窗口 | **显式化**：声明 `warmup()`，写明"本指标需要多少根历史"，与 Pine 依赖的历史深度对齐 |
| B1 MACD 面积 | **换回逐笔累加**：用每笔的起止原始索引直接在 hist 数组上求和，取消前缀和与 `bar_base` 偏移（少一层等价性赌注） |
| B2 MACD 口径 | **先比对再定**：在同一组 K 线上，逐 bar 导出 `Macd.hist` 与 Pine `ta.macd` 的 hist 比对；不一致则自己用 EMA 实现，不依赖 kit |
| B3 背驰扫描 | 保留预计算 `area[]` 思路（与 Pine 一致），消除重复计算 |
| B6 预判 | **补全六类 + 状态文案 + 缓存语义**，删掉"简化快照" |
| C1/C2/C3/C4 | **登记为已知差异**，写进脚本头部注释和分发说明；不假装没有 |

---

## 五、验证方案（怎么证明"做对了"）

这是本 Plan 最重要的一节。**没有逐位比对就不算移植完成。**

1. **造基准数据**：固定一个品种/周期/时间窗，导出 OHLC（含至少 500 根，覆盖多个中枢），作为两边共同输入。
2. **Pine 侧 oracle**：在 TradingView 上跑原版，逐 bar 导出：分型、笔（起止索引/价格/方向）、中枢（ZG/ZD/GG/DD/起止）、背驰（类型/面积比）、信号（B1–S3）、预判面板六行。
3. **wrun 侧**：同一输入跑移植版，导出同样字段。
4. **逐项 diff**，按阈值判定：
   - 结构（分型/笔/中枢）：起止索引、方向、价格**逐位一致**
   - 背驰面积比：差值 < 1e-6
   - 信号序列：类型 + bar 索引**逐位一致**
   - 预判：六类齐全、触发价与状态文案一致
5. **实时行为验证**：同一张图开着观察一根 forming bar 的完整生命周期——结构线不闪、收盘后不消失、预判面板只更新距离与状态。
6. **容量验证**：长历史（≥2000 bar）下无 `wrun_draw_total_limit`、无 `Drawings capped`、无内存增长报错。

**只有 1–6 全过，才算"完整正确移植"。**

---

## 六、落地顺序（确认后才做）

| 阶段 | 内容 | 完成判据 |
|---|---|---|
| 0 | 把本 Plan 的差异表转成一份逐项 checklist（本文 §2 即 checklist） | 每项有"已改/未改"标记 |
| 1 | 搭骨架：wrun 分层重写（§4.2），先只跑通"分型→笔→中枢" | 与 Pine oracle 前三层逐位一致 |
| 2 | 背驰 + 信号：改回逐笔累加面积，补全六类信号 | 背驰/信号与 oracle 逐位一致 |
| 3 | 预判面板：六类完整 + 状态文案 + 缓存 | 六行与 oracle 一致 |
| 4 | 呈现层：句柄/表格/告警全部按 §4.3 处理 | 实时生命周期验证通过 |
| 5 | 差异登记：C1–C4 写进分发说明 | 用户能看到"哪些没有、为什么" |

**每阶段单独验收，不攒到最后。** 上一阶段没逐位一致，不进下一阶段。

---

## 七、不做的事

| 不做 | 为什么 |
|---|---|
| 在现有 604 行上打补丁 | A1/A2 是架构问题，补丁只会积累例外（AGENTS.md「最讨厌例外」） |
| 把"Wrun 不支持"当偷懒筐 | 四项缺失必须登记，不许静默（PLAN-25 三态原则） |
| 不验证就声称"移植好了" | 数字必须跑出来；想出来的不算（AGENTS.md） |
| 把 Pine 当运行依赖 | Pine 只是 oracle；运行时只认 wrun 一份口径，防分叉 |
| 一次全改 | 分阶段逐位验收，避免"改完一大片、错了不知哪错" |

---

## 八、前置状态与待确认

**已核实**（不是猜）：30 个设置接线、wrun 执行模型、句柄生命周期、Pool 4 MiB 预算、Macd seed 口径、绘图上限 1000/1500/2000。

**用户决定（2026-12-13）**：
1. **重写架构**（不是在现有 604 行上补丁）。
2. oracle 数据未指定 → **按默认 QQQ/USD 1d + 500 根**执行，用户要换再换。
3. 平台缺失**能补的补回来，不能补的才放弃**（不接受一律登记了事）。

---

## 九、四项缺失可补性调查（查 wrun 官方，非推测）

> **2026-12-13 更正**：初稿把这四项记成"历史逐根回放 / 完整状态导出 / alertcondition"，是误读截图。用户截图（`MXL5C1A2M9GMZ`）原文列的四项是下面 D1–D4；此前误记的"状态导出"是我主动加的增强（已做，见 C3 output），不属于截图舍弃项。

| # | 截图原文舍弃项 | 能否补 | 依据 | 状态 |
|---|---|---|---|---|
| D1 | `timenow` / prediction table timestamp（line 1307）——"wrun has no wall-clock value for this table cell" | **不能** | `time-and-sessions-kit.md`："The module never sees a wall clock" | **放弃**，用 `bar.closeTime()`，注明非墙钟 |
| D2 | `computePredictions` full six-type real-time lifecycle（line 751）——"simplified latest-center snapshot rather than all B1/B2/B3/S1/S2/S3 prediction states" | **能补** | 纯算法，Pine 1156–1368 已逐行对照 | **已补**（阶段 3：六类预判 + 状态文案） |
| D3 | full `detectConsolidationBeiChi` historical scan（line 544）——"checks the latest eligible pair incrementally, not every qualifying pair across all centers" | **能补** | 纯算法，Pine 748–787 已逐行对照 | **已补**（阶段 2：遍历所有中枢所有笔对） |
| D4 | detailed `buildBi` diagnostic log sequence（line 318）——"logs emitted strokes only, not every phase and candidate" | **能补，但与告警互斥** | `debugging.md`：`log.*` 把契约升到 `wrun-7`，告警引擎不支持（`WRUN_ABI_UNSUPPORTED: wrun-7`） | **放弃**（用户 2026-12-13 选 A：保告警舍日志）。需要时另出 debug 版（无 alert） |

**总决定**：D1（墙钟）、D4（诊断日志）放弃并标注；D2/D3 已补。D4 放弃导致 `show_build_bi_debug` 这个设置也一并删除（30 → 29 个 param，Pine 的第 3 个设置在正式版没有对应功能——这是"加一个删一个"的代价，用户已认可）。需要 D4 时按需出 debug 版，不混进正式版（防分叉）。另：C3 状态导出（17 个 output）与有限窗口快照（HistoryOf 500）是我主动增加的增强项，非截图舍弃项，保留。

用户已确认重写 → 进入 §6 阶段 0。实现前按 AGENTS.md 先交设计三问；接口核实在本文 §3 已完成。

---

## 十、实施进度

| 阶段 | 状态 | 产物 |
|---|---|---|
| 0 差异 checklist | 完成 | 本文 §2 |
| 1 骨架 + 分型/笔/中枢 | 代码已写，待 oracle 逐位验收 | `~/Downloads/chanlun_full.wrun`（owner 文件，905 行） |
| 2 背驰 + 信号 | **代码已写，待验收** | 同文件：逐笔累加面积（B1 已按 Plan 改回）、趋势/盘整背驰、B1–S3 全信号、质量评分、止损 |
| 3 预判 + 告警文案（C4） | **代码已写，待验收** | 同文件：六类预判完整、7×8 面板、alert 静态 title/description + 动态 text slot |
| 4 呈现微调 | **代码已写，待验收** | 分型标签用 ATR 半幅偏移模拟 Pine abovebar/belowbar |
| D4 诊断日志 | **放弃（用户选 A）** | 与告警互斥（wrun-7）；需要时另出无告警的 debug 版 |

### 阶段 4 / 收尾自查（2026-12-13）

- 分型标签上下偏移：用 `current_atr * 0.5` 替代 Pine 的 `yloc.abovebar/belowbar`（wrun handle 无 yloc 参数）。
- **D4 诊断日志全部移除**：log 调用会升级契约到 `wrun-7`，导致告警布防被拒。告警是用户明确要保留的功能，故舍日志。一并删掉 `show_build_bi_debug` 这个 param（30→29），避免 is-never-read。
- 静态自查：`log.` 仅出现在注释文字、无实际调用；29 个 param；17 个 output ↔ 17 个 out_ 调用配平（后增至 18，见下）；alert 声明仍在；lint 无错。
- 仍未验证（同前）：Run 环境 + Pine oracle 数据缺失；Macd 口径未逐位比对；C2 全量逐根回放未做（当前 HistoryOf(500) 有限窗口）。

### 编译与开关修复（2026-12-13 续）

1. **编译错误**：用户 Run 报第 471 行 `Identifier expected`。根因是 `.get(i).字段` 链式访问——wrun 不支持。全文 7 处同类写法一次性改为"先存变量再取字段"，并清掉过程中引入的 `null`（wrun 不支持）。
2. **预判面板关不掉**：`render.table` 是声明式的，显示"最近一根写齐所有 cell 的 bar"；原本 `if (show_prediction) drawPredictionPanel()` 关掉后表格停在最后一帧。修复：新增 data-only output `prediction_rows_shown` + `render.table` 的 `rows_by` 指向它；开=8 行、关=0 行；关闭时还调 `clearPredictionPanel()` 把所有 cell 写空（表格只认"写过"）。18 个 output ↔ 18 个 out_ 配平，lint 无错。
3. **待用户验证**：`rows_by: 0` 是否连边框背景都完全不画，官方文档未明说。若实测关掉后仍残留空框，改用 frame/panel 体系（文档明说"unwritten frame leaves its consumer absent"）。
4. **笔线可关**：用户实测图上报"笔只画一条、不连续"，要求不要显示。经解释（预判触发价=进入段前高、信号标签价=离开段实际触发点，两者本就不同，非 bug）后，按用户要求新增 `show_stroke_lines_input` 开关（默认关闭），笔线+笔标签一起 gate；笔仍参与中枢/背驰/信号计算。draw() 开头对三个 HandlePool 调 `.clear()`（官方确认 `clear()` 删除所有在用句柄），避免关闭后旧绘图残留。
5. **用户实测状态**：编译已过（能出图、出面板、出信号），说明 wrun 语法层面可用；仍是行为/口径未逐位验证。
6. **算法对跑实测（2026-12-13）**：用户质疑中枢算法错导致预警错。写 `/tmp/chanlun_compare.py`，把 Pine 与 wrun 的包含处理/分型/笔/中枢各逐行翻成 Python，用仓库真实 K 线对跑：
   - GLW 日线 740 根：合并 593 / 分型 281 / 笔 14 / 中枢 1 —— 四层逐位一致
   - BTBT 日线 740 根：合并 576 / 分型 273 / 笔 16 / 中枢 2 —— 四层逐位一致
   - GEV 60m 370 根：合并 260 / 分型 116 / 笔 10 / 中枢 0 —— 四层逐位一致（两边都是 0 个中枢）
   - **结论：算法层排除**。中枢画不出来只剩绘制时机与坐标两种可能。
7. **绘制时机 bug（已修）**：draw() 原只在 `bar.isLast() && committed != built_at` 时跑一次；forming bar 每次 tick 从已收盘快照恢复会抹掉句柄，因条件不再成立而不重画 → 中枢闪一下就没。改为 `if (bar.isLast()) { if (committed != built_at) rebuild(); draw(); }`，重算按数据变化、绘制每次 isLast 都跑。
8. **诊断 output 签名修复**：`output(name, plot, panel, options)` 四参数，诊断 output 漏了 `overlay`，已补；`prediction_rows_shown` 统一为显式 panel。18→23 个 output 配平，lint 无错。
9. **when 警告修复**：`show_bi_label_input` 依赖 `show_stroke_lines_input` 分支，加 `when: "show_stroke_lines_input"`（官方文档确认写法）。
10. **预判面板"已触发"呈现改进（偏离 Pine 原版，用户认可）**：用户实测 QQQ 60m 面板显示"B1 触发价 683.45"，但图上真正的 B1 在 631.66——质疑"一买怎么指高位"。用真实数据（`/tmp/chanlun_pred_debug_60m.py`）复现了截图每一个数：
    - B1 683.45 = stroke[3]（中枢前向下笔）的 endPrice = **要跌破的门槛**
    - 图上 B1 631.66 = stroke[9] end = **实际生成信号的位置**
    - S3 671.68 = 中枢 initZD（门槛），图上 S3 634.89 = stroke[8] end（实际）
    - 结论：计算对、逻辑对（Pine 原版即如此），但"已触发"旁边挂旧门槛价会误导。
    - **改进**：`predResolveActual()` 在 status==4 时，触发价/止损改用实际信号值（按 kind 从 all_filtered_signals 找最后一个 + 信号那根 ATR 重算止损），未触发仍用门槛价。实测预期：B1 683.45→631.66、S3 671.68→634.89，与图标签一致。
    - 这是**呈现层偏离原版**，已写进脚本注释；计算口径不变。

### 阶段 2/3 落地说明

- **B1 已按 Plan 修**：MACD 面积改回逐笔累加（`macdArea` 遍历 hist），不保留前缀和/`bar_base` 偏移；每根确认 bar 同步存 hist/close/MA/ATR 历史值，用 `bar_base` 偏移索引访问。
- B2 口径仍未验：`new Macd` 的 hist 与 Pine `ta.macd` 是否逐 bar 一致，需 oracle 数据确认；不一致则阶段 4 自己实现 EMA。
- **C4 已补**：alert 的 `title`/`description` 放静态文案，`text` slot 写触发当时动态值；可在 forming bar 触发。
- **分型标签 yloc**：wrun handle 无 `yloc` 参数，Pine 的 abovebar/belowbar 偏移阶段 4 用坐标微调实现（已知外观差异）。
- 全部绘图/字符串 API 只使用现有可运行脚本 `Untitled-1` 出现过的符号；`str_cXX()` 用带参形式（无参形式不存在）。
- 静态自查：17 个 output 声明 ↔ 17 个 out_ 调用配平；无 `GRAY()`、无运行期容量 `StaticArray(n)`；lint 无错。

### 验收状态（未完成，不能声称通过）

同阶段 1：**Run 环境 + Pine oracle 数据**仍缺。阶段 2/3 只是"代码已写、静态自查通过"，逐位一致性未验证。oracle 到位后按 PLAN §5 逐项 diff。

### 阶段 1 落地说明

- 只声明本阶段用到的 8 个 param，避免 `is never read`；其余阶段按需加。
- 重算触发改为 `bar.isLast() && committed != built_at`：forming bar 的重复 tick 由快照恢复保证 `committed` 不变，不重复重算（修 A1/A2）。
- 数据提交只在 `bar.isClosed()`，符合"未收盘不进结构"。
- MACD 面积本阶段不涉及（背驰阶段 2 才用）；届时按 Plan B1 改回逐笔累加，不用前缀和。
- C2 用 `HistoryOf(500)` 存快照，导出 `strokes_5ago` 验证；C3 导出 `n_fractals/n_strokes/n_zones/last_zg/last_zd/last_gg/last_dd/bars_committed`。
- C1 放弃已写进脚本头注释。
- 绘图 API 只使用现有可运行脚本 `Untitled-1` 中出现过的符号；未引入 `LineStyle.Solid` / `.width()` 等未验证写法。

### 阶段 1 验收前置（未完成，不能声称通过）

1. **把 `~/Downloads/chanlun_full.wrun` 贴进 OpenMarket 脚本编辑器 Run**——我没环境，无法编译验证。
2. **导出 Pine oracle**：`QQQ/USD 1d` 最近 500 根，逐 bar 的分型（索引/类型/价格）、笔（起止/方向）、中枢（ZG/ZD/GG/DD）。
3. 两边逐位 diff；全过才进阶段 2。**在这之前，阶段 1 只是"代码已写"，不是"移植正确"。**
