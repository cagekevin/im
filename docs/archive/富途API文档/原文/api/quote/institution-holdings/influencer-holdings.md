---
title: 知名人士持倉
sidebar_position: 19
---

# 知名人士持倉

<Badge type="info" text="GET" /> `/api/v1.0/quote/influencer/holdings`

獲取指定知名人士的正股持倉概況，包含標的代碼與名稱、預估持股數、最近一次變動股數與日期（美東）、組合佔比及預估持倉市值（美元），支持關鍵詞篩選、排序和遊標分頁，每頁最多 200 條。持倉買賣披露明細請使用 `/api/v1.0/quote/influencer/holding-change`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `influencer` | string | 查詢 | 是 | 知名人士，可選：`PELOSI`（佩洛西）、`JOSH_GOTTHEIMER`、`MARJORIE_TAYLOR_GREENE`、`GIL_CISNEROS`、`DONALD_TRUMP`（特朗普） |
| `keyword` | string | 查詢 | 否 | 代碼或名稱關鍵詞，最長 64 個 UTF-8 字節 |
| `sort_field` | string | 查詢 | 否 | 排序字段，默認 `PERCENT_OF_PORTFOLIO`；可選 `PERCENT_OF_PORTFOLIO`（組合佔比）、`SHARES`（預估持股數）、`CHANGE_SHARES`（最近變動股數）、`DATE`（最近變動日期）、`AMOUNT`（預估持倉市值） |
| `sort_dir` | string | 查詢 | 否 | 排序方向，默認 `DESCENDING`（降序）；可選 `ASCENDING`（升序） |
| `page_flag` | string | 查詢 | 否 | 分頁遊標（整數偏移量字符串），最長 64 字符；首頁不傳或傳空串，下一頁回傳上頁響應中的 `pagination.page_flag`，當 `pagination.completed` 為 `true` 時停止翻頁 |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 20，範圍 1~200 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/influencer/holdings?influencer=PELOSI&page_size=20" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

成功時 `code=0`、`message="success"`，結果位於 `data`；失敗時返回負數 `code`、`message` 與 `trace_id`。以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 持倉記錄列表；無數據時為空數組 |
| `items[].code` | string | 標的代碼，格式 `MARKET.CODE`（如 `US.NVDA`） |
| `items[].name` | string | 標的名稱 |
| `items[].est_shares` | string | 預估持股數，十進制數字字符串；無數據時為 `"0"` |
| `items[].last_change_est_shares` | string | 最近一次變動預估股數，十進制數字字符串（負數為減持）；無數據時為 `"0"` |
| `items[].last_change_date` | string | 最近一次變動日期，格式 `YYYY-MM-DD`（美東時區）；無數據時為空串 `""` |
| `items[].percent_of_portfolio` | number | 佔組合市值比例，百分數（如 `28.862` 表示 `28.862%`）；無數據時為 `0` |
| `items[].est_position_value` | string | 預估持倉市值，單位美元，十進制數字字符串；無數據時為 `"0"` |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `completed` | boolean | 是否已到末頁；僅在為 `true` 時停止翻頁 |
| `page_flag` | string | 下一頁分頁遊標（整數偏移量字符串）；`completed` 為 `false` 時回傳給下一次請求的 `page_flag`，末頁為空串 |

## 響應示例

成功響應：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "items": [
      {
        "code": "US.NVDA",
        "name": "英伟达",
        "est_shares": "50000",
        "last_change_est_shares": "10000",
        "last_change_date": "2026-06-24",
        "percent_of_portfolio": 28.862,
        "est_position_value": "6500000"
      }
    ]
  },
  "pagination": {
    "completed": true,
    "page_flag": ""
  }
}
```

失敗響應：

```json
{
  "code": -3,
  "message": "parameter 'influencer' has invalid value 'INVALID', allowed: [PELOSI, JOSH_GOTTHEIMER, MARJORIE_TAYLOR_GREENE, GIL_CISNEROS, DONALD_TRUMP]",
  "trace_id": ""
}
```

## 錯誤碼

| code | 說明 |
| --- | --- |
| -3 | 參數缺失或不合法，例如缺少或傳入無效 `influencer`、`page_size` 超出 1~200 |
| -5 | 數據服務調用異常，或傳入非整數 `page_flag` |
| -11 | 請求過於頻繁，按 `Retry-After` 秒數等待後再請求 |
| -13 | 限頻服務暫不可用 |
