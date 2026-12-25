---
title: 美股盤前漲跌幅榜
sidebar_position: 16
---

# 美股盤前漲跌幅榜

<Badge type="info" text="GET" /> `/api/v1.0/quote/rank/us-pre-market`

獲取美股盤前漲跌幅排行榜（默認按盤前漲跌幅排序），返回盤前最新價、盤前漲跌幅、盤前漲跌額、盤前成交額、盤前成交量以及常規交易時段收盤價和漲跌數據。支持按價格區間、市值、市盈率篩選，通過 `page_flag` 與 `page_size` 分頁（`page_size` 默認 10，最大 200）。需登錄並具備美股行情權限（實時或延時權限）。美股盤後、夜盤與常規交易時段榜單請分別使用 `/api/v1.0/quote/rank/us-after-hours`、`/api/v1.0/quote/rank/us-overnight` 與 `/api/v1.0/quote/rank/top-movers`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `sort_dir` | string | 查詢 | 否 | 排序方向；`DESCENDING` 為漲幅榜（默認），`ASCENDING` 為跌幅榜 |
| `page_flag` | string | 查詢 | 否 | 分頁遊標；首頁不傳或傳空串，下一頁回傳上頁響應中的 `pagination.page_flag`，僅在 `pagination.completed` 為 `true` 時停止翻頁；最長 64 字符，默認 `""` |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 10，範圍 1~200 |
| `price_filter` | string | 查詢 | 否 | 價格篩選條件，默認 `ALL`（不限）：`LESS_THAN_1`（小於 1）、`BETWEEN_1_AND_10`（1 至 10）、`BETWEEN_10_AND_100`（10 至 100）、`GREATER_THAN_100`（大於 100）、`NEAR_52_WEEK_HIGH`（接近 52 周高點）、`NEAR_52_WEEK_LOW`（接近 52 周低點） |
| `market_cap_min` | number | 查詢 | 否 | 最小市值（美元），最小為 0，不傳不限制下限 |
| `market_cap_max` | number | 查詢 | 否 | 最大市值（美元），最小為 0，不傳不限制上限 |
| `pe_min` | number | 查詢 | 否 | 最小市盈率（PE），不傳不限制下限 |
| `pe_max` | number | 查詢 | 否 | 最大市盈率（PE），不傳不限制上限 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/rank/us-pre-market?page_size=1" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 排行榜股票列表；無數據時為空數組 |
| `items[].code` | string | 股票代碼，如 `US.NXAT` |
| `items[].name` | string | 股票名稱 |
| `items[].pre_market_price` | string | 盤前最新價（十進制數字字符串） |
| `items[].pre_market_change_ratio` | string | 盤前漲跌幅，百分數（十進制數字字符串，如 `"188.645"` 表示 `188.645%`） |
| `items[].pre_market_change_amount` | string | 盤前漲跌額（十進制數字字符串） |
| `items[].pre_market_turnover` | string | 盤前成交額（美元，十進制數字字符串） |
| `items[].pre_market_volume` | string | 盤前成交量（股，十進制數字字符串） |
| `items[].close_price` | string | 常規交易時段收盤價（十進制數字字符串） |
| `items[].change_ratio` | string | 常規交易時段漲跌幅，百分數（十進制數字字符串） |
| `items[].change_amount` | string | 常規交易時段漲跌額（十進制數字字符串） |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `completed` | boolean | 是否已到末頁；僅在為 `true` 時停止翻頁 |
| `page_flag` | string | 下一頁分頁遊標；`completed` 為 `false` 時回傳給下一次請求的 `page_flag`，末頁為空串 |
| `total` | integer | 符合篩選條件的總條數 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "code": "US.NXAT",
        "name": "Nexus Advanced Technologies",
        "pre_market_price": "0.6457",
        "pre_market_change_ratio": "188.645",
        "pre_market_change_amount": "0.422",
        "pre_market_turnover": "96577652.951",
        "pre_market_volume": "169965919",
        "close_price": "0.548",
        "change_ratio": "144.970943228",
        "change_amount": "0.3243"
      }
    ]
  },
  "pagination": {
    "completed": false,
    "page_flag": "10",
    "total": 18258
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數不合法，例如 `page_size` 超出 1~200 或枚舉值錯誤 |
| -5 | internal_error | 內部處理異常 |
| -9 | permission_denied | 未登錄或缺少美股行情權限 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數等待後再請求 |
