# 富途 OpenAPI 官方文档存档（全套逐字原文）

> 抓取于 2026-12-25。**纯外部平台参考，不进 L1/L2/L3 运行时链路**，与 `docs/archive/富途资料/`、`docs/archive/Webull资料/` 同类。
> `原文/` 下是按官方 `llms.txt` 镜像下载的 **325 篇 `.md` 逐字原文**（1.39 MB），零转写、零遗漏，以它为准。

## 官方入口与机器可读索引

- 文档站概览：https://open.futunn.com/zh-hk/api/overview/
- 文档索引：https://open.futunn.com/zh-hk/llms.txt （已下载到本目录 `llms.txt`）
- 接口规范：https://open.futunn.com/zh-hk/openapi.yaml
- 官方 MCP：`https://mcp.futunn.com/mcp`

## 目录结构（原文/）

按 URL 路径镜像，共 325 篇：

| 路径 | 内容 |
|---|---|
| `原文/api/overview/` | 入门：`index.md`、`getting-started.md`（快速开始/两种认证）、`api-authority.md`（行情权限与额度）、`rate-limit.md`（接口限频）、`api-fee.md`、`llms.md` |
| `原文/api/quote/realtime/` | `stock-quote.md`（实时报价）、`market-snapshot.md`、`order-book.md`、`cur-kline.md`、`rt-data.md`、`rt-ticker.md` |
| `原文/api/quote/basic-data/` | `history-kline.md`（历史 K 线）、`permissions.md`（查询行情权限）、`stock-basicinfo.md` 等 |
| `原文/api/quote/` + 各子目录 | 行情推送、期权衍生品、ETF、资金、板块、财务、研报、宏观、榜单等 |
| `原文/api/trading/`、`crypto_trading/`、`sim-trade/` | 交易、账户持仓、订单、成交、推送、模拟交易 |
| `原文/mcp-docs/`、`api-reference.md`、`changelog.md`、`dashboard.md` | MCP、接口参考、更新日志、控制台 |

常用几篇直达：
- 快速开始（OAuth 2.1 + PKCE / 传统 API Key 两种认证）：`原文/api/overview/getting-started.md`
- 行情权限与额度（免费/收费、历史 K 线额度 7 天滚动）：`原文/api/overview/api-authority.md`
- 接口限频（`-11/-12/-13` 识别）：`原文/api/overview/rate-limit.md`
- 实时报价（`POST /api/v1.0/quote/stock-quote`，含盘前盘后夜盘）：`原文/api/quote/realtime/stock-quote.md`
- 历史 K 线：`原文/api/quote/basic-data/history-kline.md`

## 与仓库的关系（速查，判据不重复）

- 仓库 `l1-base/futu-rest/` 走的就是这套 REST（`https://webapi.futunn.com`），当前用**方式二（AppKey + Ed25519）**，只接了 history-kline / fundamentals / watchlist。
- **OAuth 不是新通道**：与 AppKey 同一 Host、同一套接口，额度/限频共用、与认证方式无关。
- 关键口径（详见 `rules/数据规范.md`）：美股股票/ETF 实时行情推广期免费 LV3；历史 K 线额度 7 天滚动、每新标的占 1、同标的不同周期不重复累计，`-12` 连续重试不释放额度。

> 注：本目录曾有几份手工转写版（快速开始.md、接口限频.md、权限与额度.md、实时报价-stock-quote.md、概览.md），现已被 `原文/` 逐字原文取代；删除待用户确认，暂留时**一律以 `原文/` 为准**。
