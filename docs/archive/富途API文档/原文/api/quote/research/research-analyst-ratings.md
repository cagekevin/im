---
title: 分析師評級列表
sidebar_position: 59
---

# 分析師評級列表

<Badge type="info" text="GET" /> `/api/v1.0/quote/research/analyst-ratings`

分頁查詢指定分析師在美股或加拿大市場發佈的股票評級列表（包含標的代碼、評級、目標價與建議日期）。無需實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `analyst_uid` | string | 查詢 | 是 | 分析師 UID |
| `market` | string | 查詢 | 否 | 市場篩選，默認 `US`，可選 `US`、`CA` |
| `page_flag` | string | 查詢 | 否 | 翻頁遊標，首頁留空或傳空串 `""`，後續回傳上一頁響應中的 `pagination.page_flag`，最長 64 字節 |
| `page_size` | integer | 查詢 | 否 | 單頁返回條數，默認 `10`，範圍 1~20 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/research/analyst-ratings?analyst_uid=660058eb1bf216c257059970135b4425b3e770d7&market=US&page_size=10" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 評級記錄列表；無數據時為空數組 `[]` |
| `items[].code` | string | 標的代碼，格式 `MARKET.CODE`，如 `US.NVDA` |
| `items[].rating` | integer | 分析師評級：`1`=賣出（Sell）、`2`=持有（Hold）、`3`=買入（Buy） |
| `items[].target_price` | string | 目標價（按報告幣種計價的數字字符串，如 `"200"`）；無目標價時為 `"0"` |
| `items[].recommendation_date` | string | 評級建議日期，格式 `YYYY-MM-DD`（按 `market` 對應市場時區格式化）；未提供時為空串 `""` |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `completed` | boolean | 是否已到末頁；僅在為 `true` 時停止翻頁 |
| `page_flag` | string | 下一頁遊標；`completed` 為 `false` 時回傳為下一次請求的 `page_flag`，末頁為空串 `""` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "code": "US.NVDA",
        "rating": 2,
        "recommendation_date": "2026-11-17",
        "target_price": "200"
      },
      {
        "code": "US.LRCX",
        "rating": 3,
        "recommendation_date": "2026-11-17",
        "target_price": "350"
      }
    ]
  },
  "pagination": {
    "completed": false,
    "page_flag": "10"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `analyst_uid` 缺失、`market` 不在 `US`/`CA` 內、`page_size` 超出 1~20 或 `page_flag` 超過 64 字節 |
| -5 | backend_biz_error / internal_error | 無法識別的 `analyst_uid`（`backend_biz_error`）、非數字 `page_flag`（`internal_error`）或服務調用超時 |
| -11 | rate_limited | 請求頻率超出限制 |
