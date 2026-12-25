---
title: 快速接入
sidebar_position: 1
---

# 快速接入

本指南幫助您在幾分鐘內將富途 MCP 接入您的 AI 客戶端。

## 前置條件

確保您的 AI 客戶端支持 MCP 協議

## 端點地址

```
https://mcp.futunn.com/mcp
```

## 接入配置

### Claude Code

在終端中運行以下命令即可完成配置：

```bash
claude mcp add futu-mcp \
  --transport http \
  https://mcp.futunn.com/mcp
```

### Claude Desktop

將以下內容添加到 Claude Desktop 配置文件（`claude_desktop_config.json`）：

```json
{
  "mcpServers": {
    "futu-mcp": {
        "url": "https://mcp.futunn.com/mcp"
    }
  }
}
```

### Cursor

將以下內容添加到 Cursor MCP 配置文件（`.cursor/mcp.json`）：

```json
{
  "mcpServers": {
     "futu-mcp": {
        "url": "https://mcp.futunn.com/mcp"
    }
  }
}
```

### 其他 MCP 客戶端

任何支持 `http` 傳輸方式的 MCP 客戶端均可接入，只需將端點地址 `https://mcp.futunn.com/mcp` 配置到對應客戶端即可。

## 首次連接

配置完成後，當您第一次發起與富途相關的查詢時：

1. AI 客戶端會自動打開瀏覽器跳轉到富途 OAuth 授權頁面
2. 登錄並授權您需要的權限範圍
3. 授權成功後，客戶端保存令牌並開始調用 API
4. 後續會話會自動複用已保存的令牌，無需重複授權

> **提示：** 配置完成後，您可以嘗試輸入「幫我查一下騰訊的實時股價」來驗證連接是否正常。
