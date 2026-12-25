# CD Buy Alert — thinkScript 交接说明

> 2026-12-21 生成。目标：在 thinkorswim（TOS）上，对"高一级趋势健康时的 CD buy 回调买点"做提醒。
> 本目录是**独立交付物**，不进 L1/L2/L3 运行时链路；与仓库 `l2-compute/indicators.py` 是**有意的两套实现**（用户接受分叉，代价是必须自己保证两边一致）。

## 架构（为什么这样分）

| 环节 | 在哪算 | 依据 |
|---|---|---|
| CD buy 信号 | **TOS 脚本**（`CD_Buy_Alert.ts`） | 段落状态机，70 万根 K 线逐根验证与 Python 零差异 |
| 高一级趋势（高点/低点抬高） | **仓库**（`agents/scripts/tos_watchlist.py`） | L2 `swing_pivots` 已验证，严格 5ATR，无未来函数 |
| 两者的桥 | **watchlist** | 只对"趋势在"的票挂 CD buy alert ≡ 趋势在 AND CD buy |

为什么趋势不放 TOS 脚本里：跨周期 5ATR pivot 状态机在 thinkScript 无法编译验证（两版都出错）。把趋势判断留在仓库、用 watchlist 传递，两边各自严格、各自验证过，不需要在 TOS 里实现跨周期 pivot。

## 文件

| 文件 | 用途 |
|---|---|
| `CD_Buy_Alert.ts` | TOS study。严格 CD buy 状态机 + 轮次计数 + Alert（不含趋势判断） |
| `watchlist.txt` | 179 只清单全量（备查，非每日用） |
| `watchlist_daily_trend.txt` | **日线趋势在**的票 —— 给 30m/1h/2h 图表挂 alert 用 |
| `watchlist_weekly_trend.txt` | **周线趋势在**的票 —— 给 4h/日线图表挂 alert 用 |
| `HANDOFF.md` | 本文件 |

## 逻辑（定稿）

- CD buy = MACD 底背离 + 价格新低后，DIF 在零轴下首次收敛（|DIF| 缩小 ≥1%）——跌势衰竭第一根。**已严格验证。**
- 趋势在 = 高点抬高 **且** 低点抬高（最近两个已确认 5ATR 摆动点）；等值闭合，其余算不在。**仓库算，导出 watchlist。**
- 周期对应：30m/1h/2h → 日线趋势列表；4h/日线 → 周线趋势列表。
- 一轮任务：票在趋势列表期间，每出一次 CD buy 提醒"第 N 次"；票从列表移除（趋势破坏）→ 重新导入后计数从 1 开始。

## 每天流程（约 5 分钟）

1. **跑脚本生成当天列表**（仓库根目录，约 10 秒）：
   ```
   python agents/scripts/tos_watchlist.py
   ```
   输出 `thinkScript/watchlist_daily_trend.txt`（日线趋势在，63/179）和 `watchlist_weekly_trend.txt`（周线趋势在，106/179）。

2. **导入 TOS**：MarketWatch → Quotes → 删掉旧趋势 watchlist → 新建 → 右键 Import → 粘贴对应 txt（一列 ticker，无 `US.` 前缀）。

3. **挂 alert**（只对**新进列表**的票）：走 **MarketWatch → Alerts → 选标的 → Study Alert**（不要用图表里的 `Alert()`，见下方「边界」）：
   - Condition Setup：Study 选 `CD_Buy_Alert`，Plot 选 `CDbuy`（布尔型），Trigger If = `TRUE`；aggregation 周期与实际算 CD buy 的周期一致（30m/1h/2h 或 4h/日线）。
   - Notify with：勾邮件 / 短信 / 手机推送（前提是下面「首次安装」已配好通知渠道）。
   - Options：设有效期 → Create。
   - 已在列表且挂过的票不用动。
   - **前置**：先做一次「上线前实测」，确认 `CD_Buy_Alert` 能挂进 Study Alert；若不行，整条流程改走 Scan 动态提醒。

**时间估算**：稳定后每天新进列表的票通常几只，5 分钟够。若某天趋势大切换、新进 20 只以上，逐个挂 alert 会超时（TOS 单标的限制，无法批量挂）——那种日子就优先挂你最关注的票。

## 首次安装（一次性）

1. 导入脚本：Charts → Studies → Edit Studies → `Create...` → 打开 thinkScript 编辑器 → 新建 → 粘贴 `CD_Buy_Alert.ts` 全文 → 保存命名 `CD_Buy_Alert`。脚本只有 `plot CDbuy` 一个 plot，满足 Study Alert「must have exactly one plot」的要求。
2. **配通知渠道**：Setup → Application Settings → Notifications → 填邮箱/手机号并完成确认，否则 Study Alert 的 `Notify with` 里没有邮件/短信/推送可选。
3. **手机端收推送**（桌面端建好 Study Alert 后在 `Notify with` 勾 `Send push notifications to mobile devices`，推到手机 app，不用在手机上设）：手机装 thinkorswim app、登录**同一个 Schwab 账户**，首次登录弹"允许发送通知"选允许（或手机 设置 → 通知 → thinkorswim 打开）；收到后可在 app 菜单 **Alerts（警示）** 查看。提醒跟账户走、不跟设备走。
4. 按上面"每天流程"跑一次脚本、导入两份列表、给列表里的票挂 Study Alert；**第一次挂完拿一只已知出过 CD buy 信号的票验证一次能收到推送**，确认 aggregation 周期和预热根数都对，再铺开。
5. 脚本里的 `Alert(alertOn == "ON" and fire, ...)` 保留作**本地提示**（开着软件时 Message Center 弹窗 + 声音），与 Study Alert 不冲突。

## 上线前实测（一次性，决定每天流程走哪条路）

> 官方没写死 Study Alert 能否脱机、也没确认 `CD_Buy_Alert` 的 `BarNumber()` 在 Study Alert 能否用。别猜，按下面三步用自己账号+手机拿到确定结果，再按分流表定流程。第 2 步随时可做；第 1 步要等开盘行情动（休市测不了）。

**第 0 步（前提，已完成可跳过）**：`Setup → Application Settings → Notifications` 填邮箱/手机号并确认；手机 thinkorswim app 登录**同一个 Schwab 账户**、允许系统通知。

**第 1 步（开盘时段测"关电脑能不能推手机"）**：
- **别用 `close > 0` 这类恒成立的状态条件**：它会秒触发成假阴性（机制见「边界」的"事件 vs 状态"判据），不管脱机通不通都显示"不通"。
- 改用**创建当下不成立的事件/交叉条件**，阈值设在现价之外：对 QQQ 建两条 Study Alert，一条 `close crosses above` 现价上方某价位、一条 `close crosses below` 现价下方某价位（离现价留一点距离），`Notify with` 勾手机推送。
- **建完先确认两条状态都是 `Active`**（不是一建就 `Triggered`），再**彻底退出 TOS 桌面端**；盘中哪一方向先突破，看手机 App 来不来推送。来 = 脱机推送通；不来 = 只能开着桌面收。

**第 2 步（测脚本能不能挂进 Study Alert）**：
- 重开桌面端，拿一只票建 Study Alert：Study 选 `CD_Buy_Alert`、Plot 选 `CDbuy`、Trigger If = `TRUE`。
- 看能否点成 `Create`、建完状态是不是 `Active`（不是一建就变 `Triggered`）。过了 = 脚本兼容；报编译错 = `BarNumber()` 不支持，此路不通。

**第 3 步：按结果分流**

| 第 1 步 | 第 2 步 | 以后怎么做 |
|---|---|---|
| 通 | 过 | 用 Study Alert，按「每天流程」给新进趋势列表的票逐只挂 |
| 通 | 不过 | 改走 Scan 动态提醒 —— 需先把 CD buy 重写成扫描表达式（回来找我重写脚本） |
| 不通 | 任意 | Study Alert 只能开着桌面收；要真脱机，走 Scan 动态提醒或仓库自有常驻推送（见「边界」稳妥条） |

把第 1、2 步结果记下来，按表定死每天点哪、要不要重写脚本。

## 已验证 / 已知边界

**已严格验证**：CD buy 段落状态机 —— 全市场日线 636,309 根 / 5193 信号、本地 30m 66,127 根 / 726 信号，与 Python `cd_signals` 逐根 mismatch = 0。脚本里 `pyEMA` 自实现（首值取第一有效样本，IsNaN 守卫）规避了内置 EMA 种子差异。

**边界**：
- 信号用 `close[1]`（已收盘），当前 bar 只提醒，无盘中 repaint。
- **图表脚本里的 `Alert()` = 本地提醒（定论）**：官方 [Appendix A. Creating Local Alerts](https://toslc.thinkorswim.com/center/reference/thinkScript/tutorials/Appendices/Appendix-A---Creating-Local-Alerts) 直接定性为 Local Alert，通知方式只有 `Show in Message center` 和 `Play sound`，无推送（[studies-setup/alerts](https://toslc.thinkorswim.com/center/howToTos/thinkManual/charts/Using-Studies-and-Strategies/studies-setup/alerts)）。必须开软件、推不到手机。
- **MarketWatch → Study Alert = 能推手机，但脱机未获官方确认（待实测）**：官方只确认配置存 Schwab 服务器端、有 `Notify with`（邮件/短信/手机推送）、要求脚本 exactly one plot（[Study Alerts](https://toslc.thinkorswim.com/center/howToTos/thinkManual/MarketWatch/Alerts/studyalerts)、[Server-Side and Device-Stored Settings](https://toslc.thinkorswim.com/center/howToTos/thinkManual/Miscellaneous/Server-Side-and-Device-Stored-Settings)），**没有任何原文写明"关闭桌面端/登出后条件仍在服务器端计算触发"**；社区（Reddit r/thinkorswim、useThinkScript、第三方教程）普遍反馈可脱机推手机，甚至有"开着桌面端只弹电脑、关掉才推手机""盘前盘后 Price Alert 不触发而 Study Alert 触发"的实测，但均为社区经验、以自己实测为准。**测法见「上线前实测」第 1 步**。
- **Study Alert 的函数兼容性坑**：`CD_Buy_Alert` 大量用 `BarNumber()`（`CD_Buy_Alert.ts:52` 等），社区反馈部分 thinkScript 函数（如 `BarNumber()`）在 Study Alert 里不可用、Scanner 里可用——能否挂 `CD_Buy_Alert` 见「上线前实测」第 2 步，不通过改走 Scan 动态提醒。
- **写告警条件/代码的判据：条件必须是"事件"，不能是"状态"（防秒触发）**：Study Alert 触发一次即从 `Active` 变 `Triggered` 并**永久停止监控**。它判条件时取的是**当前最新一根 K 线的值**，所以：
  - **状态型条件**（当下就成立，如 `close > 0`、`RSI < 70`）→ 点 Create 瞬间就成立 → **秒触发、立刻停**，后面真出信号也不会再提醒；拿它做测试会得到假阴性（见「上线前实测」第 1 步）。
  - **事件型条件**（"从无到有"的那一根，如 `close crosses above X`、布尔 plot 从 false 变 true）→ 平时不成立，只在真发生那一刻触发，才是对的写法。
  - **这条同样约束以后写的脚本/告警代码**：任何 alert 条件都要问一句"创建当下这根 K 线就满足吗？"——满足就是状态型，必须改成事件型（交叉 / 前后两根比较 / 布尔跃迁）。`CD_Buy_Alert` 的 `cdBuy` 是段落状态机产出的布尔跃迁（只在抄底那一根为 true），属事件型，正常不会秒触发；但若 aggregation 周期没对齐或预热不足，仍可能异常，**建完一律确认状态是 `Active` 而非 `Triggered`**。
- **`Alert Book` 里显示 `Active` 不能当"已上云"判据**：官方没把 `Active` 定义为"交由服务器端监控"，它只表示规则已启用、尚未触发（对应 `Triggered`/`Canceled`）。"配置存云端" ≠ "条件在云端跑"。
- **要 100% 不依赖桌面端：Scan 动态提醒 / 仓库自有推送（稳妥）**：Scan 动态提醒（Stock Hacker 保存扫描后 `Alert when scan results change`）明确走服务器动态更新，社区口碑更好——可绑 watchlist **一次盯整个池**（Study Alert 只能逐只建）、脚本兼容性更好（支持 `BarNumber()` 等）、同样支持短信/邮件/推送；但它基于扫描条件，不能直接复用 `CD_Buy_Alert` 的段落状态机脚本，要重写成扫描表达式。完全脱机也可用仓库自己的常驻推送（自己拉 K 线算 `cd_signals` + `swing_pivots` → Discord）。
- **TOS alert 不支持 Webhook**、无法直接触发外部程序；要对接自动化或自定义推送，走 Schwab API 或仓库自己的外部脚本。
- 手机端 app 有 **Alerts（警示）** 菜单可收推送、watchlist 等与桌面同步，但官方文档**未明确支持在手机端自建自定义 thinkScript 的 Study Alert**；`CD_Buy_Alert` 一律在桌面端建好、勾 `Mobile push` 推到手机。
- 趋势列表是**动态快照**，只在跑脚本那天有效；不跑就不更新。
- 单标的 alert 是 TOS 产品限制，无法自动遍历 watchlist，每天得逐只挂（要完全免维护脱机，见上面「稳妥」那条）。
- 两套实现（TOS 的 CD buy + 仓库的趋势）分叉，任一侧公式改动必须同步另一侧。
- 回测依据：`agents/回测分析师.md --trend-pullback`（日线上升趋势 + 30m CD buy，10 日持有期望 +4.16%）。**正期望来自趋势过滤**，所以趋势列表必须每天更新，否则退化为负期望的裸 CD buy。

## 盘前盘后 / 夜盘（24-5）与延长时段

> 官方只确认了下面「事实」两条；其余是推导或社区经验，一律以实测为准，不当定论。

**官方事实**：
- 嘉信 24/5 交易覆盖 **1300+ 只热门股票与 ETF**（全部标普 500、纳指 100、道指 30 成分股 + 600+ ETF），盘前 7:00–9:25、盘后 16:05–20:00 ET，另有隔夜时段（具体起止以官方为准，[Schwab Extended Hours Trading](https://www.schwab.com/stocks/extended-hours-trading)、[Schwab HK 延长交易时段](https://www.schwab.com.hk/zh-hk/investment-products/extended-hours-trading)）。不在 24/5 名单的标的夜盘没有 K 线。
- Scan 动态提醒的 `Alert when scan results change` 可设通知频率（每次变化 / 每小时 / 每日 / 每周），加入 Alert book（[Stock Hacker 手册](https://toslc.thinkorswim.com/center/howToTos/thinkManual/Scan/Stock-Hacker)）。

**推导（非官方对 alert 的承诺）**：
- 日线/周线均线只在常规时段（9:30–16:00 ET）更新，盘前盘后夜盘不动 → 不会触发；只有日内周期（30m/1h/4h）且标的在 24/5 名单内、开启延长时段才可能触发。

**社区经验（口径不一，以实测为准，勿当定论）**：
- 扫描条件右侧若有 `EXT` 复选框、或图表设置 `Equities → Show Extended-Hours Trading session`：官方 [Stock Hacker 手册](https://toslc.thinkorswim.com/center/howToTos/thinkManual/Scan/Stock-Hacker)**未提及 `EXT` 复选框**，是否纳入延长时段计算以实测为准。
- 三种入口在延长时段的表现，社区说法互相矛盾：有说 Scan 动态提醒最稳、Study Alert 不稳定，也有说"盘前盘后 Price Alert 不触发而 Study Alert 触发"（见上面「边界」那条）——都属社区经验，别据此写死。

**两个实测要注意的坑**：
- 开启延长时段后，盘前盘后 / 夜盘 K 线参与均线计算，**均线数值会和只看常规时段不同**。
- 延长时段成交稀疏、容易出长影线打穿均线，**毛刺假信号多**（官方风险披露也提到延长时段波动更大、流动性更低）。

## 不在本脚本里

- 跨周期 5ATR pivot（移到仓库）
- 趋势判断（移到仓库）
- 退出/止盈（脚本只提醒，买卖由人按 SOP 决策）

---

# 附：数据源方案评估（Schwab API vs IBKR API）

> 2026-12-21 记录。**状态：仅评估，未实施、未写代码、未接任何凭证。**
> 背景：当前 TOS 方案的数据来自本地 kline（每天手动拉、速度慢）。用户在评估用一个及时的数据源替代，
> 让"仓库算信号 → 推通知"这条链可行。下面客观记录两个券商 API 的事实、前置和限制，不含推荐结论。

## 共同点

两者都只提供**数据**（行情 + 历史 K 线），**不提供"自定义指标/脚本信号"的 alert**：
- 要在 alert 里用 CD buy / 5ATR 趋势，必须自己拉 K 线、自己算公式、自己推通知。
- 这正是当前仓库已具备的能力（`indicators.cd_signals` / `swing_pivots` 已验证，推送走 Discord）。
- 所以两个方案本质都是"换个及时的数据源"，信号与推送逻辑不变。

## 方案一：Schwab Trader API

| 项 | 事实 |
|---|---|
| 架构 | 云端 REST + OAuth 2.0，**无本地网关进程** |
| 数据 | 实时 Level 1 报价 + 历史 OHLCV（股票/ETF/期权，多种周期）；券商账户持有者无 API 访问费、行情含在内 |
| 认证 | OAuth refresh token 自动刷新，不需每天手动登录 |
| 前置 | developer.schwab.com 注册 → 创建 App（Trader API - Individual）→ 审批 1~5 工作日 → 拿 App Key / App Secret |
| 回调 URL | `schwab-py` 用 `https://127.0.0.1:8182` |
| 客户端库 | `schwab-py`（非官方，封装 OAuth 与 token 刷新）；官方无 Python SDK |
| 未验证 | 历史 K 线端点（`/v1/marketdata/{symbol}/pricehistory`）单次返回根数上限、30m/60m 周期是否够算 CD buy（需 ≥150 根预热）——**需拿到凭证后实测** |

## 方案二：IBKR API

| 项 | 事实 |
|---|---|
| 架构 | 两套 API，**都要本地软件常驻** |
| TWS API | TCP socket 连 `127.0.0.1:7497`，必须本机运行 TWS 或 IB Gateway；官方不支持完全无 GUI 的 headless 登录 |
| Client Portal API | REST，但依赖本机 Client Portal Gateway + 浏览器认证；会话超时且每天重置，需周期性重新登录 |
| 数据 | 美股/ETF 实时行情免费（Cboe One + IEX，非合并盘口）；其它产品按交易所订阅计费 |
| 运维开销 | 需监控宿主进程、连接状态、每日重启、周期性重新认证 |
| 覆盖 | 品种比 Schwab 广（全球股票/期货/外汇/债券/加密），但本需求只用美股，用不上 |
| 客户端库 | `ib_async` / 官方 TWS API SDK |
| 未验证 | 本需求未实测其历史 K 线是否满足 150 根预热 |

## 关键差异（客观）

| 维度 | Schwab | IBKR |
|---|---|---|
| 本地软件常驻 | **不需要** | **需要**（TWS/Gateway 或 Client Portal Gateway） |
| 每日重新认证 | 不需要（OAuth 自动刷新） | 需要（会话每天重置） |
| 美股实时数据 | 含在内，无额外费 | 免费（Cboe One/IEX，非合并） |
| 申请门槛 | 开发者 App 审批 1~5 天 | 开 IBKR 账户 + 网关配置 |
| 品种覆盖 | 美股为主 | 全球多资产（本需求用不上） |

## 两者的共同未决项

1. 历史 K 线根数是否够算 CD buy（≥150 根预热）与 5ATR pivot——都要拿到凭证后实测。
2. 推送渠道复用现有 `notify_discord.py` 还是另选。
3. 运行时机：收盘后跑一次（策略是收盘确认、次日买，够用）vs 盘中定时（需要进程常驻）。
4. 两个方案都**尚未实施**；本记录不表示任何一个已完成或已验证可用。

## 相关链接

- Schwab Developer Portal：https://developer.schwab.com
- 创建 App：https://developer.schwab.com/user-guides/apis-and-apps/create-an-app
- IBKR API 文档：https://www.interactivebrokers.com/docs

## Schwab 方案怎么实现（设计稿，待确认后写代码）

### 数据流

```
Schwab API (云端REST,OAuth)
   ↓ 拉历史 K 线（日线/周线/30m/60m）
l2-compute/indicators.py（已验证公式）
   ↓ cd_signals + swing_pivots
趋势在 AND CD buy（信号）
   ↓ 去重 + 格式化
Discord 推送（复用 notify_discord.py）
```

### 关键设计决策（逐条定值）

1. **数据源**：Schwab 历史 K 线 `GET /v1/marketdata/{symbol}/pricehistory`
   - 参数：`periodType` + `period` + `frequencyType` + `frequency`（Schwab 有合法组合矩阵，必须对上，否则服务端拒绝）
   - 周期映射：日线 `periodType=year, frequencyType=daily`；周线 `frequencyType=weekly`；30m/60m `frequencyType=minute, frequency=30/60`
   - `needExtendedHoursData=false`（只用正常时段，和回测口径一致）
   - **复权**：Schwab 返回原始 OHLCV，**无 adj_close 字段**。要自己算复权因子（类似 `backtest.build_bars` 用 `adj_close/close`）——但 Schwab 不直接给 adj_close，这是个待解决点（见"未决"）
2. **信号计算**：直接调仓库已有公式，不重写
   - `indicators.cd_signals(closes, highs, lows)` → buy 序列
   - `indicators.swing_pivots(highs, lows, closes)` → 趋势（高点抬高且低点抬高，等值闭合）
   - 与 `--trend-pullback` 回测同源
3. **周期对齐**：趋势（高一级）按日期对齐到信号 bar（低一级）。**收盘后跑**时，日线/周线已收盘，无盘中对齐问题——这是选收盘后的核心理由。
4. **运行时机**：收盘后跑一次（策略是收盘确认、次日买，够用），不盘中。用系统定时任务（Windows 任务计划 / launchd）唤醒，机器那时开着即可。
5. **推送**：复用 `l3-analysis/trading_system/notify_discord.py` 的 `send()`，不重复造。
6. **去重**：每个"规则名+票+信号bar日期"只推一次，状态存本地（类似 `state/alerts.json` 的 seen，但独立、简单）。
7. **凭证安全**：App Key/Secret/refresh token 存 `.env` 或本地配置，**不进 git**。

### 文件结构（新增，不碰运行时）

| 文件 | 用途 |
|---|---|
| `agents/scripts/schwab_signal.py` | 主脚本：认证 → 拉数 → 算信号 → 推送 |
| `config/schwab.env`（gitignore） | App Key/Secret/refresh token |
| `state/schwab_signals.json`（gitignore） | 去重状态 |

### 实施顺序（拿到凭证后）

1. **前置验证**：拿 App 后先测 `pricehistory` 单次能返回多少根、30m/60m 够不够 150 根预热；测复权怎么处理。这两项不过，方案要调整。
2. 写认证模块（OAuth，`schwab-py` 的 `easy_client`）
3. 写拉数模块（4 个周期，按合法参数组合）
4. 写信号模块（复用 indicators，不改公式）
5. 写推送 + 去重模块
6. mock 推送验证（不真发假信号）
7. 接定时任务

### 未决项（动手前必须解决）

1. **复权**：Schwab 无 adj_close，除权日会造成假信号。要么找 Schwab 的复权机制，要么用价格跳变检测处理——**待实测确认**。
2. K 线根数上限是否够 150 根预热——**待实测**。
3. 推送渠道确认（Discord 现有频道够不够）。
4. 机器在收盘后是否开着（定时任务需要）。

### 明确不做

- 不进 L1/L2/L3 运行时链路（独立附属脚本）
- 不重写 CD / 5ATR 公式（只调 indicators）
- 不做盘中实时（策略不需要，且会引入对齐复杂度）
- 不在 TOS 上挂任何 alert（Schwab 方案完全替代 TOS 那条路）

---

## IBKR 方案怎么实现（设计稿，用户 2026-12-21 选此路，待确认后写代码）

> 用户决定：**盘中用 IBKR 实时数据看 alert（开盘时段网关开着），收盘后看本地 kline（本地数据够用）**。
> 接受 IBKR 本地网关常驻 + 每天登录的代价，换美股实时数据。状态：仅设计，未写代码、未开账户。

### 数据流

```
盘中（开盘时段）：
  IB Gateway / TWS 常驻（本机，每天登录一次）
     ↓ ib_async 连 127.0.0.1:7497
  IBKR 实时数据（美股/ETF 免费非合并，Cboe One + IEX）
     ↓ 拉 30m/1h/2h/4h 实时 K 线 + 日线/周线趋势
  l2-compute/indicators.py（已验证公式）算 CD buy + 5ATR 趋势
     ↓ 趋势在 AND CD buy
  Discord 推送（复用 notify_discord.py）

收盘后：
  本地 kline（l1-base/data/kline/，每天手动拉或已有）
     ↓ 同一套 indicators 公式
  补算当天信号 / 核对盘中 alert（用户"看本地"）
```

### 关键设计决策

1. **数据源**：IBKR TWS API（TCP socket），`ib_async` 客户端连本机 `127.0.0.1:7497`
   - 必须本机运行 IB Gateway（轻量）或 TWS；**每天登录一次**，交易时段保持运行
   - 数据订阅：免费项 `US Real-Time Non Consolidated Streaming Quotes (IBKR-PRO)`——**要主动订阅，否则默认延时**
   - 非合并数据（Cboe One + IEX，无 NYSE/NASDAQ 主板直接成交）
2. **数据精度风险（用户已知，决定"问题不大"）**：非合并数据的 K 线 High/Low 可能与合并数据（TradingView/富途）不同，5ATR 会受影响。
   - 官方 96.8% 指"报价在 NBBO 1% 内"（Lite FAQ），非 K 线精度保证
   - 应对：盘中 alert 出来后，收盘用本地（合并/富途）kline 复核；两边差异累积到影响判断时再评估
3. **信号计算**：直接调 `indicators.cd_signals` + `swing_pivots`，不重写（和回测同源）
4. **盘中/收盘双轨**：
   - 盘中：实时 K 线算信号，命中推 Discord（用户开盘时段看着）
   - 收盘后：本地 kline 重算一遍，作为核对/补漏
5. **推送**：复用 `notify_discord.py`，不重复造
6. **去重**：票 + 信号 bar 时间戳，避免同一根 K 线重复推
7. **凭证/配置**：IBKR 账户、网关端口、Discord 配置存本地 `.env`，不进 git

### 文件结构（新增，不碰运行时）

| 文件 | 用途 |
|---|---|
| `agents/scripts/ibkr_signal.py` | 主脚本：连网关 → 拉数 → 算信号 → 推送 |
| `agents/scripts/ibkr_replay.py` | 收盘后本地 kline 复核（复用同一套信号函数） |
| `config/ibkr.env`（gitignore） | 账户/网关配置 |
| `state/ibkr_signals.json`（gitignore） | 去重状态 |

### 实施顺序（开好 IBKR 账户 + 网关后）

1. 前置：开 IBKR 账户（Pro 才支持 API）、装 IB Gateway、订阅免费实时数据项、确认 `ib_async` 能连上
2. 写连接 + 拉数模块（6 个周期：30m/1h/2h/4h/daily/weekly）
3. 写信号模块（复用 indicators，不改公式）
4. 写推送 + 去重
5. mock 推送验证（不真发假信号）
6. 写收盘后复核脚本（本地 kline 同源公式）
7. 接手动启动（开盘时开网关 + 跑脚本）

### 未决项（动手前确认）

1. **账户类型**：IBKR Pro 才支持 API（Lite 不支持）——确认用户开的是 Pro
2. **历史 K 线根数**：IBKR 历史数据请求上限，够不够 CD buy 150 根预热 + 5ATR——待实测
3. 非合并数据 High/Low 与本地 kline 的实际差异——待实测（收盘复核时会自然暴露）
4. 推送渠道（Discord 现有频道够不够）
5. IB Gateway 每天登录：用户是否接受这个日常动作（用户已表态"部分愿意，开盘看"）

### 明确不做

- 不进 L1/L2/L3 运行时链路（独立附属脚本）
- 不重写 CD / 5ATR 公式（只调 indicators）
- 不用 IBKR 平台自带 alert（挂不了自定义信号，只做数据 + 自己算）
- 不在 TOS 上挂 alert（IBKR 方案替代 TOS 那条路）

---

## 仓库外独立 Rust 程序（用户 2026-12-21 选此形态）

> 用户决定：程序放**仓库外**，做成独立 Rust 小程序，不依赖 Python 环境、不进仓库。
> "仓库外"意味着不受仓库"一个能力一个 owner"约束——公式在 Rust 里独立实现，
> 这是有意的取舍，代价是公式正确性要靠对照验证保证（见下）。

### 为什么独立 / 代价

| 好处 | 代价 |
|---|---|
| 单个二进制，不装 Python、不碰仓库 | CD buy + 5ATR 公式要在 Rust 重写一遍（第三套实现） |
| 启动快、常驻轻、崩溃影响小 | 公式正确性必须靠"对照 Python 输出"验证，不能靠读代码 |
| 仓库保持干净，程序独立升级 | Python 侧公式改动不会自动同步到 Rust（需人工同步） |

用户接受这些代价，换取独立部署。

### 程序位置与结构

放仓库外，默认 `d:/ibkr-alert/`（用户可改）：

```
d:/ibkr-alert/
  Cargo.toml          # 依赖：rust-ibapi, tokio, reqwest, serde, chrono, dotenvy, anyhow
  src/main.rs         # 主循环：连网关 → 拉数 → 算信号 → 推送 → 去重
  src/cd.rs           # CD buy 状态机（翻译 indicators.cd_signals）
  src/pivot.rs        # 5ATR 摆动点 + 趋势（翻译 indicators.swing_pivots）
  src/notify.rs       # Discord webhook 推送（reqwest，不依赖 Python）
  .env                # IBKR 账户、网关地址、Discord webhook（不进 git）
  state.json          # 去重状态（票 + 信号 bar 时间戳）
  test_vectors/       # Python 导出的验证样本（见下）
```

### 数据接入

- 库：`wboayue/rust-ibapi`（MIT，非官方，活跃维护；支持 async + blocking，TWS/IB Gateway）
- 连接：`Client::connect("127.0.0.1:4002", client_id)`（IB Gateway 默认 4002，TWS 7497）
- 拉历史：`client.historical_data(...)` 拿各周期 OHLC
- 实时：可选 `realtime_bars`（Rust 侧算力足够，但盘中每根推要控制频率）
- 数据订阅：免费项 `US Real-Time Non Consolidated Streaming Quotes (IBKR-PRO)`，需主动订阅

### 公式移植（关键，必须验证）

Python 侧已验证的状态机逐行翻译成 Rust：

| Python owner | Rust 文件 | 移植内容 |
|---|---|---|
| `indicators.cd_signals` | `src/cd.rs` | EMA 递推 → D/A/M → 段落滚动（curLow/prevLow/prev2Low + DIF + 高侧）→ AAA/BBB/CCC/JJJ/buy |
| `indicators.swing_pivots` | `src/pivot.rs` | 5ATR 单向状态机（dir/ext/confirm）→ 最近两个高低点 → 趋势在（高点抬高且低点抬高，等值闭合） |

**验证方法（不验证不能用）**：
1. Python 侧导出测试向量：选几只票、几个周期，导出每根 bar 的 `D/A/M`、段落状态、`cdBuy`、pivot 序列、趋势状态到 JSON
2. Rust 侧读同一份输入（同一段 OHLC），算出同样字段，逐根比对
3. 全一致才算移植成功；不一致就定位到具体字段修

这一步是第三套实现唯一的可信来源——**没有对照验证，Rust 版的信号不可信**。

### 断线 / 重启 / 好几天没开（回补规则）

实时 alert 只负责"今天别漏"，历史交给离线复盘。分情况定死：

| 情况 | 行为 |
|---|---|
| 关几分钟到几小时，当天开机 | 启动时拉**当交易日开盘至今**的所有 K 线逐根补算；靠 `state.json` 去重，只补推"没推过"的信号 |
| 关好几天，当天开机 | **只补当天**，前几天的不推（过期信号轰炸没意义） |
| 想看前几天的信号 | 跑 `ibkr_replay.py` 指定日期范围，**离线算、写文件、不推 Discord**（是复盘，不是 alert） |
| 前几天本地 kline 也没数据 | 找不回，先同步数据（数据纪律：用户自己拉） |

**实现要点**：
- 回补窗口 = 当交易日开盘至今，不是固定 N 根（避免跨天漏/跨天多）
- `state.json` 必须在**推送成功后**才写"已推"——推送失败但标记已推 = 真丢
- 实时与离线复盘是两条独立路径，不共用推送逻辑（复盘不推）

**为什么这样定**：策略是"收盘确认、次日买"，延迟几秒到几分钟无所谓，延迟几天没意义。所以实时只管当天，历史靠复盘。

### 推送与去重

- 推送：Discord webhook（`reqwest` 直接 POST，不依赖 Python 的 `notify_discord.py`）
- 去重：`state.json` 存 `{票, 周期, 信号bar时间戳}`，同一根 K 线只推一次，保留 7 天
- 配置：`.env` 存 IBKR 账户/网关地址/Discord webhook，不进 git

### 运行方式

- 开盘时段：开 IB Gateway（每天登录一次）→ 启动 Rust 程序 → 盘中拉数算信号推 Discord
- 收盘后：用户看本地 kline（现有流程，不经过 Rust 程序）
- 程序不进仓库、不进 git、不依赖 Python

### 实施顺序

1. 前置：开 IBKR Pro 账户 + IB Gateway + 订阅免费实时项 + `rust-ibapi` 能连上拉到 K 线
2. Python 导出测试向量（CD buy + pivot 的中间值和最终结果）
3. 写 `src/cd.rs`，对照测试向量验证到全一致
4. 写 `src/pivot.rs`，对照验证到全一致
5. 写 `src/main.rs`（连接 + 拉数 + 调度）
6. 写 `src/notify.rs`（Discord webhook）+ 去重
7. 实测：盘中跑，信号和 Python 侧对一批票，确认一致

### 未决项（动手前）

1. IBKR Pro 账户是否已有（Lite 不支持 API）
2. 历史 K 线根数上限够不够 150 根预热
3. 测试向量导出的票和周期范围
4. Discord webhook 地址
5. 程序路径 `d:/ibkr-alert/` 是否 OK（用户可改）
6. 实时 vs 定时轮询：盘中拉实时 bar 还是每 N 秒轮询一次历史最新 bar（影响 API 频率和成本）

---

## Schwab 开发者注册进展（2026-12-21，用户正在走）

> 用户同时在注册 Schwab API（作为备选/对照路线）。记录当前进度，避免下次重复操作或忘在哪一步。
> 注意：主线仍是"仓库外独立 Rust + IBKR"（见上节）；Schwab 这条是并行注册，谁先通走谁。

### 已完成
1. 注册 developer.schwab.com 账号（用券商账户同邮箱）
2. 添加 **Individual Developer** 角色——已确认成功（Roles 表里显示 `Individual Developer`，Member Since 12/21/2026 17:53，有 Remove 按钮）
3. 申请 **Trader API - Individual** 产品访问权——已提交，页面显示：
   > "Your request for access to Trader API - Individual has been submitted. Please allow up to two business days for an Enterprise Administrator to review this request."
   状态：`Pending - Request Access`

### 待办（等审批）
- 官方口径：**最多两个工作日**审批（以页面原文为准，不是之前的 1-5 天）
- 审批通过后：文档解锁 → Dashboard 创建 App
- 建 App 时：勾选 **Accounts and Trading Production** + **Market Data Production** 两个产品；callback URL 填 `https://127.0.0.1:8182`；拿 App Key / App Secret
- Order Limit 设最大 120（实测记录建议）

### 已确认的口径
- 产品选 **Individual**（不是 Commercial）——个人用、连自己账户
- 时区：这阶段没遇到时区字段；建 App 时若出现，用户资料类填 UTC+8、市场/数据类填 UTC-5（美东冬令时）

### 下一步
等审批邮件/通知。审批通过后回来更新本节，再决定走 Schwab 还是 IBKR 作为实现路线。

---

## 回测结论更新（2026-12-21，影响"要不要做这个告警"）

> 详细口径与数字在 `agents/回测分析师.md`。本节只记结论，避免下次接手误以为信号已验证可用。

### 一、三连 CD 系列（日线）全部证伪
- 三连 CD buy（100 根内）+ 未站上 EMA50、跌深过滤、右侧确认、短打退出、触碰/突破 EMA50、不破 5ATR 前低——**所有变体均为负期望**，无一翻正。
- 最好的一档（`--cd3-support` 第三次不破前低，10 日 -0.15%）接近打平但仍负，中位/截尾明显为负。
- 结论：三连 CD 描述的是趋势状态，不是转折信号，**无 edge**。

### 二、趋势回调（顺大势逆小势）三档 alpha/beta 拆解

| 档 | 超额（策略−当日市场） | 性质 |
|---|---|---|
| 日线趋势 + **30m** CD buy | **+1.31%** | 有真超额，但 265 信号只在 13 个交易日，3 天贡献 110%——踩中行情成分重 |
| 日线趋势 + 60m CD buy | 弱正 | 样本少 |
| **周线趋势 + 日线 CD buy** | **-0.44%** | 无超额、跑输市场，收益靠个别票极端波动（109 天分散噪音） |

**结论：唯一有超额的是 30m 档，但它高度依赖少数几天 + 样本窗口短 + 幸存者偏差；不足以当可交易结论。日线档连超额都没有。**

### 三、对告警方案的影响
- 本目录的 `CD_Buy_Alert.ts` / watchlist 方案**技术上成立**（CD buy 严格等价已验证），但**策略本身没有被证明赚钱**。
- 所以告警实现（TOS / IBKR Rust / Schwab）的选择是工程问题，不依赖"策略是否验证成功"——先把工程跑通，信号有效性是独立问题。
- 用户已明确：不再继续调参（继续大概率过拟合）。若未来要重估，需更长窗口 / 多段独立行情验证 alpha 稳定性，而不是在本快照上换参数。

### 相关命令（回测 owner）
- `--cd-triple` / `--cd-triple-opt` / `--cd-touch` / `--cd-fib-retrace` / `--cd3-support`（三连 CD 系列）
- `--trend-pullback` / `--trend-pullback-weekly`（趋势回调两档）
- `--trend-pullback-check` / `--trend-pullback-weekly-check`（alpha/beta 拆解）
