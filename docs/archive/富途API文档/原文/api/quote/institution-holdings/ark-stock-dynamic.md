---
title: ARK 個股交易動態摘要
sidebar_position: 18
---

# ARK 個股交易動態摘要

<Badge type="info" text="GET" /> `/api/v1.0/quote/{code}/ark-stock-dynamic`

獲取單隻標的的 ARK 交易動態摘要，包含動態類型（連續同向交易、近期交易、最近一筆或無動態）、交易次數、淨交易股數、最近交易日（美東）及頭像鏈接。每日持倉曲線請使用 `/api/v1.0/quote/{code}/ark-stock-detail-daily`，主動交易明細請使用 `/api/v1.0/quote/ark-active-transaction-query`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `code` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`（如 `US.TSLA`），最長 32 字符 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.TSLA/ark-stock-dynamic" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `dynamic_type` | string | 交易動態類型：`CONTINUOUS_SAME_DIRECTION`（連續同向交易）、`RECENT_TRANSACTION`（近期交易）、`LAST_TRANSACTION`（最近一筆交易）、`NO_DYNAMIC`（無動態）、`UNKNOWN`（未知） |
| `transaction_count` | integer | 統計窗口內交易次數；無動態時為 `0` |
| `net_shares` | string | 淨交易股數，十進制整數字符串（正數為淨買入，負數為淨賣出，無動態時為 `"0"`） |
| `last_transaction_date` | string | 最近交易日期，格式 `YYYY-MM-DD`（美東時區）；無交易動態時為空串 `""` |
| `avatar_url` | string | 機構頭像圖片 URL；為空時省略 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "dynamic_type": "LAST_TRANSACTION",
    "transaction_count": 1,
    "net_shares": "48352",
    "last_transaction_date": "2026-09-28",
    "avatar_url": "https://static.futunn.com/upload/000/img_v3_0210k_e9fbe33f-37dd-4e9a-89c1-ef36912aac9g-2ba56a85040d9c82f29e78421ff5bed9.png?_t=1778653349000"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數不合法，例如 `code` 不是 `MARKET.CODE` 格式 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | `code` 標的代碼不存在 |
| -11 | rate_limited | 請求頻率超出限制，按 `Retry-After` 秒數等待後再請求 |
