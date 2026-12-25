# Webull 自定义指标（Script Editor）学习资料

> 抓取整理于 2026-12-25。**纯外部平台参考，不进 L1/L2/L3 运行时链路**，与 `docs/archive/富途资料/` 同类。
> 官网**没有正式语法手册**；语法部分来自社区函数表与真实 `.webull` 脚本源码反推，标注了各自出处，不要当成官方文档。

## 1. 官方信息（官网原文要点）

### 1.1 Script Editor 是什么
来源：[Webull Help Center · Script Editor (FAQ 10782)](https://www.webull.com/help/faq/10782-Script-Editor)

- 允许所有投资者自定义并分享自己的交易指标，突出关注的市场数据与价格走势，保存设置供日后使用、并可分享给他人。
- 采用**简化编码语言**，**设计灵感来自 TradingView Pine Script**；Webull 针对数据存储、执行时间、语法执行做了优化，使语言比通用编程语言更易上手。
- **官网未说明**：是否兼容 Pine Script 语法、语言名称、函数/关键字/运算符、脚本结构、平台范围、数量限制、是否支持回测/自动化。
- 结论：只能确认"受 Pine Script 启发"，**不能确认支持 Pine Script 语法**。实际上直接粘 Pine Script 会报错（见第 5 节对照）。

### 1.2 入口
来源：[Webull Help Center · FAQ 10524](https://www.webull.com/help/faq/10524)

- 网页版（WebTrade）：选标的 → 点 **Indicator** 图标 → **Script Editor**。
- FAQ 原文明确：**Script Editor 目前仅在网页版可用**（App 中没有该入口）。
- 编辑器内另有 **Vega AI**：可用普通英文描述指标需求，生成脚本草稿、参数说明、逻辑与视觉映射；生成后提供 Copy / Replace all with this code / Add to chart / Save as a new indicator 四个动作。

### 1.3 告警（桌面端）
来源：[Webull Learn · Custom Indicator Alerts](https://www.webull.com/learn/courseware/t39L96)

- 桌面端 9.0 支持基于**自创或自定义指标**设告警，实时监控市场数据，满足预设条件时触发。
- 三种建法：图表右键菜单 / Quotes 组件 / 已用指标的菜单。
- 配置项：标的、触发周期（interval）、触发条件（可用任意自定义指标）、触发频率、有效期（**最长 1 个月，触发即自动关闭**）、告警消息。
- **关键坑**：修改关联指标的脚本代码或参数后，**已有告警仍按原始脚本触发**；要反映新配置必须新建告警。
- Quick Order Entry 只预填下单窗口，不是自动交易。

### 1.4 其它官方入口
- 指标管理：[FAQ 132](https://www.webull.com/help/faq/132-How-can-I-find-more-indicators-in-the-Webull-app)（App：Chart Toolbox → Indicators → Settings → All Indicators；桌面/WebTrade：Indicator Settings）。
- 桌面端指标设置：[Webull MY · Desktop - Chart Indicators Settings](https://www.webullapp.com.my/learn/courseware/lp9NiU/Desktop-Chart-Indicators-Settings?courseId=nlvkJF)（添加、编辑、保存指标设置）。
- 官网 TradingView 合作页：[Webull x TradingView](https://webull-us.com/partners/tradingview)（提到 Pine Script、策略测试器，属另一条合作线，不等同于 Script Editor）。

## 2. 语言写法（来自真实脚本 + 社区函数表）

详表见同目录 `函数参考.md`。核心形态：

- 赋值式、一行一个表达式；注释 `//`；无需 `var` / 分号；无 `study()` / `indicator()` 声明行。
- 函数按命名空间：`define` / `plt` / `plt.fill_between` / `hline` / `iff` 为全局，`ind.*`（指标）、`math.*`（数学）、`time.*`（时间）、`color.*`、`display.*`、`bar_check.*`。

| 类别 | 写法示例 |
|---|---|
| 参数输入 | `fast_len = define(9, name="Fast EMA", min=1)` |
| 内置序列 | `open` `high` `low` `close` `volume` `hl2` `hlc3` `ohlc4` `bar_check.*` |
| 指标 | `ind.ema(close, fast_len)`、`ind.sma`、`ind.rsi`、`ind.macd`、`ind.bb`、`ind.atr`、`ind.vwma` |
| 数学 | `math.lowest(low, n)`、`math.highest(high, n)`、`math.sum`、`math.std` |
| 条件 | `iff(cond, 真值, 假值)`（可嵌套） |
| 画线 | `p = plt(series, name="", color=color.blue, line_width=2, type=plt.type_line)` 返回 plot 对象供填充用 |
| 填充 | `plt.fill_between(p1, p2, color=color.green, opacity=10, name="")` |
| 水平线 | `hline(60)`（返回 plot 对象，可作 fill 边界） |
| 颜色 / 显隐 | `color.green` 等常量或 `"color=#0057FF"`；`display=display.none` 隐藏 |
| 绘图类型 | `plt.type_line` / `histogram` / `columns` / `area` / `circles` / `cross` / `stepline` / `linebr` |

最小可用示例（语法与同目录真实脚本一致）：

```text
fast_len = define(9, name="Fast EMA", min=1)
slow_len = define(21, name="Slow EMA", min=1)

fast = ind.ema(close, fast_len)
slow = ind.ema(close, slow_len)

p_fast = plt(fast, name="Fast EMA", color=color.blue, line_width=2)
p_slow = plt(slow, name="Slow EMA", color=color.yellow, line_width=2)
plt.fill_between(p_fast, p_slow, color=color.green, opacity=10, name="Momentum")
hline(0)
```

## 3. Pine Script → Webull 语法对照（同一指标的真实移植）

`示例-原版Pine对照.pine`（Pine 原版）与 `示例-EMA-Ribbon.webull`（Webull 移植版）是同一个 "Saty Pivot Ribbon" 指标，逐行对照得出：

| Pine Script | Webull |
|---|---|
| `study(title=..., overlay=true)` | 无声明行 |
| `input(title="Fast EMA", defval=8, minval=1)` | `fast_ema = define(8, name="Fast EMA", min=1)` |
| `ema(close, fast_ema)` | `ind.ema(close, fast_ema)` |
| `plot(series=..., title=..., color=..., display=...)` | `plt(..., name=..., color=..., display=...)` |
| `fill(p1, p2, color=..., opacity=40)` | `plt.fill_between(p1, p2, color=..., opacity=40, name=...)` |
| `iff(cond, a, b)` | `iff(cond, a, b)`（相同） |

注意：Webull 脚本里**不直接支持跨周期取数**（`MPHinace Pivot Ribbon.webull` 源码注释原文："Cross-timeframe fetching is not directly supported in Webull based on available functions"）。

## 4. 样本文件

| 文件 | 内容 | 出处 |
|---|---|---|
| `示例-EMA-Ribbon.webull` | 主图 EMA ribbon + 条件填充 `iff` + `plt.fill_between` | [mphinance/webull_indicators](https://github.com/mphinance/webull_indicators) |
| `示例-副图-Stoch-RSI.webull` | 副图：手写慢随机指标 `math.lowest/highest`、`hline`、`display.none` | 同上 |
| `示例-原版Pine对照.pine` | 上面 EMA ribbon 的 TradingView Pine 原版，用于语法对照 | 同上 |

## 5. 已知坑与验证要点

来源：[TC Trading Lab · Webull Script Editor Tutorial (2026-04-29)](https://tctradinglab.com/webull-script-editor-tutorial-how-to-build-custom-indicators-step-by-step)

- **不要把 Pine Script 原样粘贴**：概念可迁移，语法、函数、生成代码必须单独检查。
- **Vega AI 输出只是草稿**：可能编译报错，指标画出来 ≠ 计算正确；视频 3:26 处 Vega 未能自动修完所有错误。报错时保留可用版本，把完整错误贴回 Vega 要求最小修正。
- **验证方法**：同标的、同周期下把自定义 EMA/RSI 与 Webull 内置版对齐（长度、价格来源）；交叉是"事件"，不应每根 bar 重复触发；区分 open bar 与 completed bar，确认盘中标记是否会消失。
- **周期措辞**：RSI(60) 是 60 根 bar，日线才是 60 个交易日，不能笼统说 60 天。
- **参数化**：EMA 周期、RSI 长度/阈值应做成 `define(...)` 可调。
- **告警与脚本版本**：见 1.3，改脚本后旧告警不更新。
- **函数表可信度**：`函数参考.md` 由社区按编辑器截图整理，非官方文档；以编辑器内语法提示为准。

## 6. 相关链接汇总

- 官方 FAQ（Script Editor）：https://www.webull.com/help/faq/10782-Script-Editor
- 官方 FAQ（入口，仅网页版）：https://www.webull.com/help/faq/10524
- 官方 Learn（自定义指标告警）：https://www.webull.com/learn/courseware/t39L96
- 官方 FAQ（更多指标入口）：https://www.webull.com/help/faq/132-How-can-I-find-more-indicators-in-the-Webull-app
- 社区函数表与脚本仓库：https://github.com/mphinance/webull_indicators
- 第三方教程（Vega AI 用法与验证）：https://tctradinglab.com/webull-script-editor-tutorial-how-to-build-custom-indicators-step-by-step

## 7. 相关主题

- Webull MCP（Agentic Trading，行情/账户/交易接入，不含自定义指标编写）：见同目录 `MCP-学习资料.md`
