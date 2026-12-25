---
title: MCP 概述
sidebar_position: 0
---

# MCP（模型上下文協議）

透過標準 MCP（Model Context Protocol）端點將 AI 助手連接至 富途 OpenAPI，使用自然語言查詢即時行情、檢索研究數據、管理自選與執行交易。

## 端點地址

```text
https://mcp.futunn.com/mcp
```

## 相容客戶端

支援 Claude Desktop、Claude Code、Cursor 等實作了標準遠端 HTTP MCP + OAuth 2.1 流程的客戶端。各客戶端配置方式見[快速接入](./quick-start)。

## 接入流程

1. 將上方 MCP 端點地址填入 AI 客戶端配置。
2. 按客戶端提示於瀏覽器完成 OAuth 2.1 授權並勾選所需權限範圍（見[認證與授權](./authentication)）。
3. 授權完成後即可直接呼叫[可用工具](./available-tools)。
