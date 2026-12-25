---
title: ARK 個股持倉明細表
sidebar_position: 17
---

# ARK 個股持倉明細表

<Badge type="info" text="GET" /> `/api/v1.0/quote/{code}/ark-stock-detail-table`

按表格形態獲取單隻標的在 ARK 基金中的每日持倉明細，返回字段與日序列接口相同，支持按日期、持倉變動、持倉市值、佔比或持倉股數排序，並支持整數偏移量遊標分頁（`page_size` 默認 20、最大 60）。按交易日截止時間戳翻頁的日序列圖表形態請使用 `/api/v1.0/quote/{code}/ark-stock-detail-daily`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `code` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`（如 `US.TSLA`），最長 32 字符 |
| `fund` | string | 查詢 | 否 | 過濾單隻 ARK ETF 代碼，格式 `MARKET.CODE`（如 `US.ARKK`），最長 32 字符；不傳或為空時返回全部 ARK 基金合計 |
| `sort_field` | string | 查詢 | 否 | 排序字段，默認 `DATE`；可選 `DATE`（交易日期）、`SHARES_CHANGE`（持倉股數變動）、`MARKET_VALUE`（持倉市值）、`WEIGHT`（ETF 持倉佔比）、`SHARES`（持倉股數） |
| `sort_dir` | string | 查詢 | 否 | 排序方向，默認 `DESCENDING`（降序）；可選 `ASCENDING`（升序） |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 20，範圍 1~60 |
| `page_flag` | string | 查詢 | 否 | 分頁遊標（整數偏移量字符串），最長 20 字符；首頁不傳或傳空串，下一頁回傳上頁響應中的 `pagination.page_flag`，當 `pagination.completed` 為 `true` 時停止翻頁 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.TSLA/ark-stock-detail-table?page_size=20" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 個股持倉明細列表；無數據時為空數組 |
| `items[].date` | string | 交易日，格式 `YYYY-MM-DD`（按 UTC 轉換；非美股市場可能與當地交易日相差 1 天） |
| `items[].shares` | string | 持倉數量（股），十進制整數字符串；無持倉的交易日省略 |
| `items[].weight` | number | 持倉佔比，百分數（如 `11.07` 表示 `11.07%`）；無持倉的交易日省略 |
| `items[].shares_change` | string | 持倉數量變動（股），十進制整數字符串（正數為增持，負數為減持）；無持倉的交易日省略 |
| `items[].value_change` | string | 交易市值，單位美元，十進制數字字符串；無持倉的交易日省略 |
| `items[].price_close` | number | 標的當日收盤價（按標的交易幣種計價）；無行情時省略 |
| `items[].market_value` | string | 持倉市值，單位美元，十進制數字字符串；無持倉的交易日省略 |
| `update_time` | integer | 數據披露時間，Unix 微秒時間戳（對應美東零點）；完全無數據記錄時省略 |
| `update_date` | string | 數據披露日期，格式 `YYYY-MM-DD`（美東時區）；完全無數據記錄時省略 |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `completed` | boolean | 是否已到末頁；僅在為 `true` 時停止翻頁 |
| `page_flag` | string | 下一頁分頁遊標（整數偏移量字符串）；`completed` 為 `false` 時回傳給下一次請求的 `page_flag`，末頁為空串 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "date": "2026-11-19",
        "shares": "8135284",
        "weight": 11.07,
        "shares_change": "2058843",
        "value_change": "770851407.63",
        "price_close": 374.41,
        "market_value": "3047868679.71"
      },
      {
        "date": "2026-11-18",
        "shares": "6076441",
        "weight": 10.31,
        "shares_change": "765405",
        "value_change": "293701206.6",
        "price_close": 383.72,
        "market_value": "2325958759.39"
      }
    ],
    "update_time": 1795150800000000,
    "update_date": "2026-11-20"
  },
  "pagination": {
    "completed": false,
    "page_flag": "20"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數不合法，例如 `code` 或 `fund` 不是 `MARKET.CODE` 格式、枚舉值非法或 `page_size` 超出 1~60 |
| -5 | backend_biz_error / internal_error | 服務調用異常，或傳入非整數 `page_flag` |
| -7 | invalid_symbol | `code` 或 `fund` 標的代碼不存在 |
| -11 | rate_limited | 請求頻率超出限制，按 `Retry-After` 秒數等待後再請求 |
