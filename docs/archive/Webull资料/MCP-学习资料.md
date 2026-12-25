# Webull MCP（Agentic Trading）学习资料

> 抓取整理于 2026-12-25。**纯外部平台参考，不进 L1/L2/L3 运行时链路**，与同目录 `Script-Editor-学习资料.md`、`docs/archive/富途资料/` 同类。
> 官方资料来自 Webull OpenAPI 文档与官网新闻稿；资格/支持范围随时间扩张，以链接原文为准。

## 1. 是什么：官方两套 MCP

Webull 官方提供 **Cloud MCP** 和 **Local MCP** 两套，都是把 Webull OpenAPI 封装成 MCP 工具，让 AI 助手用自然语言查行情、看账户、拟单；不是第三方实现。

| | Cloud MCP | Local MCP |
|---|---|---|
| 托管 | Webull 云端全托管，免安装、免 API 凭证、免本地认证 | 本地 `uvx webull-openapi-mcp serve`，需 App Key/Secret |
| 接入 | OAuth 授权 Webull 账户，贴 MCP 地址 | 写进客户端 `mcp.json` 的 `env` |
| 地址 | `https://api.webull.com/mcp`（美区；港/日/澳/英/新各有 `api.webull.hk` 等对应文档） | 源码仓库 `webull-inc/webull-openapi-mcp` |
| 资格 | 按开户实体地区放开（美国 2026-09 先上，后续扩至其他区域），官方无公开自查清单 | 需该区域 OpenAPI 的 App Key/Secret（生产/沙箱） |
| 能力 | 行情、基本面、筛选器、账户持仓、观察列表、准备订单 | 同上，端点更全（K 线、资金流、财报、下单/改单/撤单等） |

共同点：**每笔下单都要用户单独确认**，不自动提交；支持只读模式、订单预览、随时一键断开。

## 2. 用户怎么操作 / 要装什么

### 2.1 Cloud MCP（零安装，优先试）
- **要装什么**：无。不装软件、不申请 API 密钥、不配 `mcp.json`。
- **操作**：
  1. 在 Claude / Grok / Perplexity 等内置 Webull 的平台直接选连接器，或把 MCP 地址贴进任意支持 MCP 的客户端；
  2. 点连接 → OAuth 登录 Webull → 在统一授权页勾选要开放的账户和功能分组（账户信息、行情、交易可分开授）；
  3. 开始用；每笔订单提交前单独确认，可选只读模式。

### 2.2 Local MCP（要装环境 + 申请凭据）
只在 Cloud 用不了（地区不支持）或需要更全端点/自定义风控时走这条。
- **要装什么**：Python 3.10+ 与 `uvx`（装 `uv` 即带）；一个 MCP 客户端（Cursor / Claude Desktop / Kiro / Claude Code / Codex 等）；去对应区域 `developer.webull.*` Dashboard 申请 **App Key + App Secret**（与富途 Ed25519 私钥不同，Webull 是 Key/Secret）。
- **配置示例**（客户端 `mcp.json`）：
  ```json
  {
    "mcpServers": {
      "webull": {
        "command": "uvx",
        "args": ["webull-openapi-mcp", "serve"],
        "env": {
          "WEBULL_APP_KEY": "your_app_key",
          "WEBULL_APP_SECRET": "your_app_secret",
          "WEBULL_REGION_ID": "us",
          "WEBULL_ENVIRONMENT": "prod"
        }
      }
    }
  }
  ```
  - `WEBULL_ENVIRONMENT`：`uat` 沙箱 / `prod` 生产，默认 `uat`；`WEBULL_REGION_ID` 默认 `us`。
  - 开了 2FA 再跑一次 `uvx webull-openapi-mcp auth`：Token 存本地、有效期 15 天、使用时自动刷新。
  - 重启客户端，问 "Get my account list" 能返回即通。
- **只读 / 风控参数**：
  - `WEBULL_TOOLSETS=account,market-data` → 禁用交易工具，只留账户与行情；
  - `WEBULL_MAX_ORDER_NOTIONAL_USD` / `WEBULL_MAX_ORDER_NOTIONAL_JPY`、`WEBULL_MAX_ORDER_QUANTITY`、`WEBULL_SYMBOL_WHITELIST` → 限额与标的白名单。
- **安全**：App Key/Secret 只写进 `mcp.json` 的 `env`，不要发聊天里。

## 3. 怎么判断自己合不合资格

**官方没有资格自查入口或准入门槛清单**（无资产/开户时长/账户等级要求；[Agentic 页面](https://www.webull.com/agentic)只讲流程，[澳洲 FAQ](https://www.webull.com.au/help/faq/2064)把资格标准指向开发者文档）。**唯一判据是实际连一次**：

1. 在支持平台点 Webull 连接器，或贴 `https://api.webull.com/mcp`；
2. 走 OAuth 登录 → 看是否出现授权页（选账户、勾功能分组）；
3. 能进授权页并读到账户/行情 = 合资格；登录被拒或提示地区/账户不支持 = 不合。

实际由两件事决定，都不用猜：
- **开户的 Webull 实体所在地区**（美/港/日/澳/英/新放开进度不同）；
- **具体产品权限**：期权、保证金、期货受账户自身权限约束，没开通的连上也不能交易。

Cloud 连不上时退路是 Local MCP，但要该区域 OpenAPI 的 App Key/Secret，同样取决于账户所属实体是否开放 API。

## 4. 支持平台与端点范围

- **支持 AI 平台**（[Agentic 页面](https://www.webull.com/agentic)）：ChatGPT、Claude、Grok、Perplexity、Cursor、Codex、Kiro、Zed、Cherry Studio，以及任意 MCP-compatible 客户端；本地部署特别提到 Claude Code、Cursor、Codex。
- **Cloud MCP 当下平台**（[2026-09-29 新闻稿](https://www.webull.com/news/15661785982567424)）：Claude、Perplexity、Grok，ChatGPT 当时待平台批准；澳区文档现列 ChatGPT、Claude、Perplexity、Grok。
- **Cloud MCP 功能**：实时与历史行情（股票/ETF/期权/期货/加密/事件合约）、基本面与披露文件、市场筛选器、账户余额/持仓/订单历史、观察列表、准备订单。
- **Local MCP 端点**（详见官方 [Local MCP 文档](https://developer.webull.co.jp/apis/docs/ai-friendly-resources/local_mcp)）：账户与订单查询、下单/改单/预览（股票/期权/期货/加密/事件）、股票 ETF 行情榜单（`get_stock_bars`、`get_stock_capital_flow`、`get_stock_filings` 等）、公司基本面财务、期货/加密/事件合约/基金行情、观察列表管理。

## 5. 别和这些混

| 名称 | 是什么 | 与 MCP 关系 |
|---|---|---|
| **MCP ≠ 自定义指标** | 自定义指标走网页版 Script Editor（见 `Script-Editor-学习资料.md`） | 两套 MCP 都没有"写/编译自定义指标"的工具，MCP 管行情、账户、交易 |
| **MCP ≠ Agent Skills** | `webull-inc/webull-openapi-skills`，本地 Python 脚本，基于官方 Python SDK，AI 助手调 shell 执行 | 不是 MCP 协议；"install and ask"，无需协议设置 |
| **Local MCP ≠ 旧仓库名** | 官方源码有 `webull-inc/webull-mcp-servers`（HK 文档）与 `webull-inc/webull-openapi-mcp`（JP 文档）两个名字，配置以 `uvx webull-openapi-mcp serve` 为准 | 同名不同区域文档指向的仓库名有差异，实际以当前官方文档命令为准 |

## 6. 相关链接汇总

- 官方 Agentic 总页：https://www.webull.com/agentic
- Cloud MCP 新闻稿（2026-09-29）：https://www.webull.com/news/15661785982567424
- Cloud MCP 文档（美区）：https://developer.webull.com/apis/docs/AI-friendly-Resources/mcp/
- Cloud MCP 文档（港区）：https://developer.webull.hk/apis/docs/AI-friendly-Resources/mcp
- Cloud MCP 文档（澳区）：https://developer.webull.com.au/apis/docs/ai-friendly-resources/mcp
- Local MCP 文档（日区）：https://developer.webull.co.jp/apis/docs/ai-friendly-resources/local_mcp
- Local MCP 源码：https://github.com/webull-inc/webull-openapi-mcp
- Agent Skills 文档：https://developer.webull.hk/apis/zh-hant/docs/AI-friendly-Resources/skills
- 澳洲 FAQ（资格标准指向开发者文档）：https://www.webull.com.au/help/faq/2064
