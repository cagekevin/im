---
title: 個股分析師評級
sidebar_position: 56
---

# 個股分析師評級

<Badge type="info" text="GET" /> `/api/v1.0/quote/{code}/research/stock-ratings`

獲取單個標的的分析師評級明細列表，包含分析師 UID、姓名、星級評分、評級、目標價與建議日期，支持遊標分頁，單頁最多返回 20 條。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `code` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，例如 `US.AAPL` |
| `page_flag` | string | 查詢 | 否 | 翻頁遊標，默認為空串；首頁不傳或傳空串，續頁原樣回傳上一頁 `pagination.page_flag`，最多 64 字節 |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 `10`，範圍 1~20 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.AAPL/research/stock-ratings?page_size=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 分析師評級記錄列表；無數據時為空數組 |
| `items[].analyst_uid` | string | 分析師唯一 ID；缺失時為空串 |
| `items[].analyst_name` | string | 分析師姓名；缺失時為空串 |
| `items[].stars` | number | 分析師星級評分（1~5 星）；缺失時為 `0` |
| `items[].rating` | integer | 分析師評級：`1`=Sell（賣出）、`2`=Hold（持有）、`3`=Buy（買入）；缺失時為 `0` |
| `items[].target_price` | string | 目標價，按報告幣種計價的實際價格字符串；無目標價時為 `"0"` |
| `items[].recommendation_date` | string | 評級建議日期，按標的市場時區格式化（`YYYY-MM-DD`）；缺失或為 0 時為空串 |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `completed` | boolean | 是否已到末頁；僅當為 `true` 時停止翻頁 |
| `page_flag` | string | 下一頁遊標；`completed` 為 `false` 時原樣回傳給下一次請求的 `page_flag` 參數，末頁為空串 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "analyst_name": "Samik Chatterjee",
        "analyst_uid": "37727e14b2f740d81740d32169c2fae37838ba2e",
        "rating": 3,
        "recommendation_date": "2026-11-19",
        "stars": 5,
        "target_price": "355"
      },
      {
        "analyst_name": "Erik Woodring",
        "analyst_uid": "274edc25071a488da615b922984c1cb2b346493a",
        "rating": 3,
        "recommendation_date": "2026-11-03",
        "stars": 4.9,
        "target_price": "350"
      }
    ]
  },
  "pagination": {
    "completed": false,
    "page_flag": "2"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `code` 格式非法、`page_flag` 超過 64 字節或 `page_size` 超出 1~20 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時（如傳入非數字 `page_flag`） |
| -7 | invalid_symbol | 標的代碼不存在 |
| -11 | rate_limited | 請求頻率超出限制 |
