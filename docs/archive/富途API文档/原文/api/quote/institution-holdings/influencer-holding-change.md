---
title: 知名人士持倉變動
sidebar_position: 20
---

# 知名人士持倉變動

<Badge type="info" text="GET" /> `/api/v1.0/quote/influencer/holding-change`

獲取指定知名人士的持倉買賣披露明細，包含標的代碼與名稱、買賣方向、披露金額區間、交易描述、證券類型、變動比例、調整日期與通知日期（美東），支持按標的與買賣方向篩選、排序及遊標分頁，每頁最多 100 條。正股持倉概況請使用 `/api/v1.0/quote/influencer/holdings`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `influencer` | string | 查詢 | 是 | 知名人士，可選：`PELOSI`（佩洛西）、`JOSH_GOTTHEIMER`、`MARJORIE_TAYLOR_GREENE`、`GIL_CISNEROS`、`DONALD_TRUMP`（特朗普） |
| `symbol` | string | 查詢 | 否 | 過濾單隻標的，格式 `MARKET.CODE`（如 `US.NVDA`），最長 32 字符；不傳時不限標的 |
| `direction` | string | 查詢 | 否 | 買賣方向篩選，可選 `BUY`（買入）、`SELL`（賣出）；不傳不過濾 |
| `sort_field` | string | 查詢 | 否 | 排序字段，默認 `DATE`；可選 `DATE`（調整日期）、`AMOUNT`（披露金額）、`PERCENT_OF_PORTFOLIO`（組合佔比）、`SHARES`（持股數）、`CHANGE_SHARES`（變動股數） |
| `sort_dir` | string | 查詢 | 否 | 排序方向，默認 `DESCENDING`（降序）；可選 `ASCENDING`（升序） |
| `page_flag` | string | 查詢 | 否 | 分頁遊標（整數偏移量字符串），最長 64 字符；首頁不傳或傳空串，下一頁回傳上頁響應中的 `pagination.page_flag`，當 `pagination.completed` 為 `true` 時停止翻頁 |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 20，範圍 1~100 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/influencer/holding-change?influencer=PELOSI&page_size=20" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

成功時 `code=0`、`message="success"`，結果位於 `data`；失敗時返回負數 `code`、`message` 與 `trace_id`。以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 持倉變動披露記錄列表；無數據時為空數組 |
| `items[].code` | string | 標的代碼，格式 `MARKET.CODE`（如 `US.NVDA`）；無法匹配標的主數據時為空串 `""` |
| `items[].name` | string | 標的名稱；無法匹配標的主數據時為空串 `""` |
| `items[].direction` | string | 買賣方向：`BUY`（買入）或 `SELL`（賣出） |
| `items[].change_content` | string | 披露金額區間（如 `"$500,001 - $1,000,000"`）；無數據時為 `null` |
| `items[].description` | string | 交易描述文本（英文）；無數據時為空串 `""` |
| `items[].stock_type` | string | 證券類型：`STOCK`（股票）、`OPTION`（期權）、`ETF`（基金）、`BOND`（債券） |
| `items[].change_ratio` | number | 變動比例，百分數（`1` 表示 `1%`）；無數據時為 `0` |
| `items[].date` | string | 調整日期，格式 `YYYY-MM-DD`（美東時區）；無數據時為空串 `""` |
| `items[].notify_date` | string | 通知日期，格式 `YYYY-MM-DD`（美東時區）；無數據時為空串 `""` |
| `timezone` | string | 數據所屬 IANA 時區標識（如 `"America/New_York"`）；無數據時為 `null` |
| `background_image` | string | 背景圖 URL；無數據時省略 |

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
        "direction": "BUY",
        "change_content": "$500,001 - $1,000,000",
        "description": "Purchased 50 call options with a strike price of $120",
        "stock_type": "OPTION",
        "change_ratio": 1.25,
        "date": "2026-06-24",
        "notify_date": "2026-07-02"
      }
    ],
    "timezone": "America/New_York"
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
  "code": -7,
  "message": "symbol not found in security cache",
  "trace_id": ""
}
```

## 錯誤碼

| code | 說明 |
| --- | --- |
| -3 | 參數缺失或不合法，例如缺少或傳入無效 `influencer`、`symbol` 格式錯誤、或 `page_size` 超出 1~100 |
| -5 | 數據服務調用異常，或傳入非整數 `page_flag` |
| -7 | `symbol` 標的代碼不存在 |
| -11 | 請求過於頻繁，按 `Retry-After` 秒數等待後再請求 |
| -13 | 限頻服務暫不可用 |
