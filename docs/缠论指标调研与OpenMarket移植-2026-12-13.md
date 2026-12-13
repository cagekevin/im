# 缠论指标调研与 OpenMarket 移植路径（2026-12-13）

> **性质**：调研资料，不含代码改动。所有工具名、限制、项目数据均来自实际抓取/扫描，非凭记忆。
>
> **数据源**：
> - OpenMarket MCP 能力：`https://mcp.openmarket.xyz/llms.txt`、`openmarket.xyz/learn/faq/*`
> - GitHub 仓库：GitHub Search API，18 组关键词，199 条唯一命中，README 深读 30 个
>
> **星标（★）为 2026-12-13 采集快照，会变动**；「最后更新」= 最近一次 push 日期。

---

## 0. 结论先行

| # | 结论 | 依据 |
|---|---|---|
| 1 | 缠论是开源最充分的「付费指标」之一，199 个活跃仓库，核心实现可直接拿 | GitHub 扫描 |
| 2 | TradingView 全链路缠论 Pine 源码公开可拿：`Ye-Yu-Mo/chanlun_pine`（GPL-3.0-only，2164 行 / 98 KB） | 仓库原始文件 |
| 3 | **MCP 装不了指标**：`openmarket` 的工具清单里没有脚本/指标安装接口，且本会话未挂载该 MCP | `llms.txt` 工具清单 |
| 4 | 但 OpenMarket 官方支持把 Pine 转成自己的指标：脚本编辑器 → `Convert from Pine`，转换后是 TypeScript/wrun | 官方 FAQ 原文 |
| 5 | 转换有 4 项舍弃：墙上时钟、全状态导出、历史回放、alertcondition 静态文案 | 用户实测截图 |
| 6 | 真正值钱的不是代码量，是**口径**（缺口成笔、特征序列标准化、中枢拓展/扩张、级别递归、未来函数） | 项目约定「数字必须跑出来」 |

**对用户场景的适配排序**（不是按 star）：

1. `Ye-Yu-Mo/chanlun_pine` —— 唯一能直接走 `Convert from Pine` 进 OpenMarket 的完整实现
2. `adsorgcn/chanlun-engine-skill` —— 面向 AI agent，信号带失效价位，最贴 MCP 路线
3. `Vespa314/chan.py` —— 最成熟的 Python 框架，可作为 L2 计算口径参考
4. `chanlunym666/chanlun-engine` —— Rust，注释明确强调无未来函数、口径自洽

---

## 1. OpenMarket MCP 能力调查

### 1.1 服务与认证

- MCP URL：`https://mcp.openmarket.xyz/`，Transport：Streamable HTTP
- 无交易别名：`https://mcp.openmarket.xyz/directory`、`https://mcp.openmarket.xyz/chatgpt`
- 认证：浏览器 OAuth 登录一次，选权限档：
  - `Read only`
  - `Read and control charts`
  - `Read, control charts and trade`
  - alerts / watchlists 默认勾选
- Token fallback（脚本 / CI）：`https://openmarket.xyz/chart/console/agents` 生成 agent token。**不要贴进聊天、不要提交仓库**。
- Scope：`mcp:read` / `mcp:chart` / `mcp:trade` / `mcp:alerts`
- 交易额外要求：即使有 `mcp:trade`，还需用户在浏览器 tab 里搜索 `Agent trading` 把 agent arm 起来；写操作带 `idempotency_key`（1–64 字符，`A-Z a-z 0-9 _ . : -`）。返回 `no_arm` 说明没 arm。

### 1.2 工具清单（按权限分组）

| 权限 | 工具 |
|---|---|
| 只读 `mcp:read` | `chart_status`、`chart_list`、`chart_refresh`、`chart_read`、`chart_screenshot`、`markets`、`metric_get`、`points`、`metric_screen`、`market_screen`、`enum`、`symbol_resolve` |
| 控图 `+mcp:chart` | `chart_workspace_select`、`chart_symbol`、`chart_grid`、`chart_create`（`scratch: true` 建草稿）、`chart_keep` |
| 告警/自选 `+mcp:alerts` | `alert_create/list/update/pause/resume/delete/history`、`watchlist_list/get/create/update/delete`、`watchlist_add_symbols`、`watchlist_remove_symbols` |
| 交易 `+mcp:trade` | `order_place/cancel/modify`、`account_positions/orders/balance/fills`、`market_quote` |
| feed / 定时 | `create_watch`、`feed_check`、`feed_append`、relay `relay.openmarket.xyz/api/v2/feeds/@//rows` |

**注意：全清单没有指标/脚本的创建、编辑、安装工具。**

### 1.3 按图表 ID 连接的固定流程

```
chart_workspace_select({ workspaceId: "<用户给的ID>" })
chart_status({})
chart_refresh({})
```

之后向用户确认当前 symbol / timeframe / indicators；**先提一个小改动征求同意，再动手**。没有给 ID 时不要猜，先 `chart_list` 问用户。`active workspace` 是「该 key 下最后一个 agent 用过的」，不是固定的。

### 1.4 硬限制

- `chart_read`：每 key 60 次/分钟，`bars` 最多 300；需要图表 tab 开在所选 workspace，否则返回 `no_tab`（改用无需 tab 的 `metric_get` / `points` / `markets`）。
- 无 tab 数据：Free 10 weight/分钟；K线历史 Plus 364 天、Free 719 小时；2026-10-12 前签发的 key 167 小时直到重连。
- 并发：每 key 最多 4 个 data calls，多了返回 `data_busy`。限流按 `retryAfterMs` 退避，不要固定 sleep。
- scratch chart：最后使用后 48 小时过期，最长 30 天，`chart_keep` 转永久。
- `chart_symbol` 只有返回 `state loaded` 才算真的显示数据；`directory_unavailable` 时用 `markets` + `symbolFilter` 找 listing。

---

## 2. 定时推送 / 外部 Hook / Discord 的真相

### 2.1 `llms.txt` 原文要点

```text
Push at least once per the feed's declared cadence, each row stamped with
the slot it measured. A re-send of a slot replaces its reading. A feed that
goes quiet is reported to the user once. A run that fails pushes nothing,
never a zero; send an ok column when partial results are possible.
Push key: the user runs om feed key at a terminal; never ask for it in chat.
```

各客户端的推送方式：

| 客户端 | 调度 | 推送 |
|---|---|---|
| Grok Bot | routine，最快 5 分钟 | 调 `feed_append`，name `agent.`，无需 key |
| Claude Code cloud task | 最快 hourly，建议 `:07` | POST `relay.openmarket.xyz/api/v2/feeds/@//rows`，body `{"rows":[[stamp, v1, ...]]}`，stamp 为 epoch 秒；push key 作为 network secret |
| Hermes / OpenClaw | cron，`--no-agent` | POST 同一地址，push key 从环境变量读 |

### 2.2 关键澄清

- **方向是「你的脚本 → OpenMarket」推数据**，不是 OpenMarket 推到你填的地址。
- **没有 `Discord` / `webhook` / “外部 Hook” 这些字样**。原文里通知送达只有一句：`alerts fire in the user's OpenMarket notifications (toast, optional email), whether or not a chart is open.`
- 固定端点 `relay.openmarket.xyz/...` 是 OpenMarket 的接收地址，不需要用户提供地址。
- `om address` 那句指 OpenMarket 侧的 feed 规则，用 `create_watch` / `feed_check` 改，且要用户同意后。

### 2.3 用户截图里的「网络钩子」是什么

截图显示的是一个 App 的通知设置：通知方式选了「弹窗」+「网络钩子」，发送目标为「自定义 URL...」，占位符 `https://your-webhook-url.com`。

- 这是**另一个 App 的通知设置**，不是 `llms.txt` 里的 relay 推送，两者方向相反、地址不同。
- 技术上可以填 Discord 的传入 webhook URL（`https://discord.com/api/webhooks/...`），但 Discord 要求 JSON 带 `content` / `embeds`；若 App 发的是自己的告警 JSON，Discord 会返回 400。
- 先填 `webhook.site` 之类看实际 body，再决定是否直连。
- **Discord webhook URL 是频道发帖钥匙，不要贴进聊天或仓库**。

---

## 3. 缠论开源项目调研

### 3.1 关键词矩阵（实测有效，可复用）

探针阶段发现：中文锚点 `缠论` 的 `in:name=0`，高星仓库名字多不含「缠论」——是**身份漂移**，不能只搜中文名。`chanlun` 才是健康锚点（`in:name=294`）。

| 子方向 | 有效关键词 |
|---|---|
| 锚点 | `缠论`、`chanlun`、`chanlun in:name`、`chan theory` |
| 领域判别词（探针 harvest） | `中枢`、`分型`、`线段`、`买卖`、`卖点`、`缠中说禅`、`量化` |
| 话题 | `topic:chanlun`、`topic:czsc`、`topic:chan-theory`、`topic:chan-lun` |
| 精准 | `chan.py`、`chanlun-pro` |

扫描参数：`--sort updated --since 2024-01-01`，长尾优先。18 组中 7 组命中被截断（可 `--pages 2` 加深），1 组 `缠论 in:name` total=0（已由 `chanlun in:name` 替代），2 组遇 403 限流（脚本指数退避后成功）。

### 3.2 生态概览

199 条唯一仓库；语言分布：Python 106（53.3%）、无语言/文档 33、HTML 21、JavaScript 10、TypeScript 9、Rust 7、C++ 2。深读 30 份 README，打分收窄到 22 条。

### 3.3 精选清单（按用户场景适配度排序，非按 star）

| # | 项目 | ★ | 语言/License | 能干嘛 |
|---|---|---|---|---|
| 1 | [`Ye-Yu-Mo/chanlun_pine`](https://github.com/Ye-Yu-Mo/chanlun_pine) | 157 | Pine v6 / GPL-3.0 | TradingView 全链路：包含处理→分型→笔→中枢→背驰→三类买卖点→实时预判+止损+信号评分；**唯一可直接走 OpenMarket `Convert from Pine` 的完整实现** |
| 2 | [`adsorgcn/chanlun-engine-skill`](https://github.com/adsorgcn/chanlun-engine-skill) | 22 | Python / MIT | AI agent skill：自动画笔段中枢、标三类买卖点与背驰，每个信号带失效价位；适配 Claude Code / Codex / OpenClaw |
| 3 | [`Vespa314/chan.py`](https://github.com/Vespa314/chan.py) | 2462 | Python / MIT | 开放式缠论框架：形态学+动力学买卖点、多级别联立、区间套、可视化、策略与交易系统对接；**L2 计算口径参考首选** |
| 4 | [`chanlunym666/chanlun-engine`](https://github.com/chanlunym666/chanlun-engine) | 85 | Rust / MIT | 通达信 64 位 / MT4 32 位主图+选股，五级递归；README 明确「回测证明口径自洽稳定，不证明是唯一正确表达」 |
| 5 | [`waditu/czsc`](https://github.com/waditu/czsc) | 6697 | Rust / 自定义 | 缠中说禅技术分析，`WeightBacktest` 回测 + 多数据源适配器；星标最高 |
| 6 | [`yijixiuxin/chanlun-pro`](https://github.com/yijixiuxin/chanlun-pro) | 1130 | Python / Apache-2.0 | 缠论量化分析，采集时前一天仍有更新 |
| 7 | [`YuYuKunKun/chanlun.py`](https://github.com/YuYuKunKun/chanlun.py) | 172 | Python / MIT | 笔/线段/中枢识别 + TradingView 风格前端 + Backtrader 回测 |
| 8 | [`artistliao/ZenTheory`](https://github.com/artistliao/ZenTheory) | 100 | C++ / Apache-2.0 | 分型、笔、线段、中枢、走势类型、一二三类买卖点；作者用一年半业余时间开发测试 |
| 9 | [`chan2zen/rust-chan`](https://github.com/chan2zen/rust-chan) | 364 | Rust / MIT | Rust 实现缠论的通达信插件 |
| 10 | [`qhgary/zen_plugin_apps`](https://github.com/qhgary/zen_plugin_apps) | 51 | JS(实为 Rust) / 未标 | 「禅中看缠」纯 Rust 零依赖：特征序列标准化、跳空第二特征序列、中枢拓展扩张、逐根无回改；**但 README 写明机器码授权，公开≠免费** |
| 11 | [`traddo/mychan`](https://github.com/traddo/mychan) | 12 | - / Apache-2.0 | 缠析：K线到笔段中枢逐级分解，支持通达信/MT4/自备 CSV 三种数据源，跨平台 |
| 12 | [`liverpooler001/chanlun-pro-replica`](https://github.com/liverpooler001/chanlun-pro-replica) | 15 | - / 无许可 | chanlun-pro PyArmor 黑盒逐位复刻；**许可状态不清，勿商用** |

### 3.4 风险项目（已识别，未剔除但标注）

- `haigechanlun/chanlun_auto_trading` ★136：宣称年化 85%、夏普突出，「欢迎订阅信号和实盘测试」——收益数字不可信。
- `neil-pan-s/one-quant-doc` ★619：TradingView 脚本 + 缠论 AI，README 只有一句话，无验证。
- 复刻/破解类项目（如 `chanlun-pro-replica`）：不协助绕过授权。

---

## 4. Pine → OpenMarket 移植

### 4.1 官方两条路（来自 FAQ 原文）

1. **Convert from Pine**：图表脚本编辑器 → `New indicator` → 选 `Convert from Pine` starter → 粘贴 Pine → 转成 OpenMarket 指标（TypeScript/wrun）。
2. **AI 移植**：编辑器里点 `Copy for LLM`，它会把代码、wrun 构建规则、kit API 和所有编译错误打包给助手；连了 MCP 的助手可读 `openmarket.xyz/wrun/llms.txt`。

官方没写「一键自动转换」，是 starter + AI 移植两步。发布前要在**同一市场、同一周期**跟原指标核对数值。

- TradingView 的布局、图表设置、画线**不能导入**；能带过来的是自选列表和 Pine 指标。
- 已知不兼容：`varip`、libraries（每个指标只能单文件）。实测 `chanlun_core.pine` 两者都没用。
- 手机 App 没有脚本编辑器，要在网页/桌面端创建后再从「Mine」加到图。

### 4.2 `chanlun_core.pine` 概况

- 路径：`https://raw.githubusercontent.com/Ye-Yu-Mo/chanlun_pine/main/chanlun_core.pine`
- 版本头：`//@version=6`，`// 缠论核心 v1.2.1 (2026-11-27)`，`GPL-3.0-only`，版权归 Ye-Yu-Mo
- 规模：98,200 字节 / 2164 行
- 声明：`indicator("缠论 - 分型与笔 [Chanlun Core]", "缠论核心", overlay=true, max_labels_count=500, ...)`
- 结构：ENUMS（TrendDirection / FractalType / StrokeDirection）→ UDT（MergedBar / Fractal / Stroke / Center）→ `mergeTwoBars()` → 分型识别 → 笔/线段/中枢 → 买卖点/背驰 → 绘图/调试

### 4.3 转换后保留 / 舍弃（用户实测截图）

**保留**：2 个原始高低点、合并背景、中枢表格、分型/笔/中枢盒子与线、买卖点与背驰标记、30 个可配置项（含默认值/范围/说明/选项）。

**舍弃 4 项**：

| 舍弃项 | 影响 | 评估 |
|---|---|---|
| `timenow` / 墙上时钟状态 | 用图表 K 线时间替代；「距上次信号多久」实时面板没了 | 小，纯辅助 |
| `full chanlun_pine` 全状态导出 | 只暴露底层函数和中枢状态表，不导出 v1.2.1 全部内部状态 | 中；看图无感，要接外部程序则不够 |
| 历史回放 / 吃内存的数组 | 只算最新一根，不重放保存每根历史状态 | **最大**；当前结构没问题，历史复盘/回测缺数据 |
| `alertcondition` 静态消息 | 没转，要用 OpenMarket 告警规则重建 | 中，告警文本要手写 |

对比已在 TradingView 用 `QQQ/USD, 1d` 做过数值核对。

### 4.4 「X合」标记的含义

打开「显示包含处理过程」调试开关后出现，是诊断信息，**不是买卖信号**。

- 缠论第一步是 K 线包含处理：相邻两 K 有包含关系时按方向合并成一根逻辑 K。
  - 向上趋势：取 `高高 + 低高`
  - 向下趋势：取 `低低 + 高低`
- `mergedCount` 记录一根逻辑 K 由几根原始 K 合并而来。所以 `2合` = 2 根原始 K 并 1 根，`4合` = 4 根并 1 根。
- 源码位置：`str.format("{0}合", mergedCnt)`，画在合并组的最后一根原始 K 上，橙色背景 + 小标签。
- 关闭调试开关即隐藏，不影响正常看图。
- 影响「笔最少 K 线数（含分型）」设置：脚本按**合并后** K 线数算笔间距，禅师原文要求 ≥5。合并越多，凑一笔需要的原始 K 越多。

---

## 5. 风险与注意事项

1. **MCP 装不了指标**：工具清单里没有脚本安装接口。要装只能人工在脚本编辑器粘贴。本会话也未挂载 `openmarket` MCP（只有 `concat`），无法调用任何 OpenMarket 工具。
2. **不要贴密钥**：agent token、push key、Discord webhook URL 都是钥匙，不进聊天、不进仓库。
3. **授权边界**：不协助破解付费指标或绕过机器码授权。`zen_plugin_apps` 公开但带授权机制；`chanlun-pro-replica` 许可不清。
4. **许可证**：`chanlun_pine` 是 GPL-3.0-only，移植版若分发需保留同许可证；个人自用无碍。
5. **口径 > 代码**：不同「付费指标」卖的是口径差异。拼凑实现会让同一概念多处定义——违反本项目「防分叉」约定。若要接入本项目计算，归属与通道需先走设计三问。
6. **数字要跑出来**：任何指标结果必须用真实数据逐根核对，不能用想出来的数、不能填 0/mock。

---

## 6. 下一步（待用户确认，未执行）

- [ ] 若要在 OpenMarket 看图：把 `chanlun_core.pine` 粘进 `Convert from Pine`，转换后逐项核对保留/舍弃是否可接受。
- [ ] 若要补第 3 项舍弃（历史回放）：需改 wrun 代码，属代码改动，先交设计三问再动手。
- [ ] 若要接入本项目 L2 计算：先定 owner / 通道 / 字段增删，确认后再写。
- [ ] 若要把本调研文档加入 `docs/README.md` 路由表：用户明确要求时再做。

---

### 更新与复现

仓库数据由 `scan.mjs`（18 组关键词）→ `readme.mjs`（深读 30 个）→ `rank.mjs`（打分 22 条）→ `report.mjs` 生成，原始数据留在 `/tmp/chanlun-scout/`（会话临时目录，重启可能丢失）。关键词矩阵见同目录 `kw.json`。未鉴权搜索 API 限流约 10 次/分钟，脚本已做指数退避；设 `GITHUB_TOKEN` 更稳。
