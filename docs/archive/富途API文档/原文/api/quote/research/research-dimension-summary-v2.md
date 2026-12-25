---
title: 維度最新評級摘要
sidebar_position: 45
---

# 維度最新評級摘要

<Badge type="info" text="GET" /> `/api/v1.0/quote/research/dimension-summary-v2`

按機構或分析師維度分頁查詢其在美股或加拿大市場覆蓋標的的最新評級摘要（每個標的僅返回最新一條評級，包含給出評級的分析師 UID）。無需實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `dimension` | string | 查詢 | 否 | 查詢維度，默認 `INSTITUTION`（機構），可選 `ANALYST`（分析師） |
| `uid` | string | 查詢 | 是 | 機構 UID 或分析師 UID（與 `dimension` 對應） |
| `market` | string | 查詢 | 否 | 市場篩選，默認 `US`，可選 `US`、`CA` |
| `page_flag` | string | 查詢 | 否 | 翻頁遊標，首頁留空或傳空串 `""`，後續回傳上一頁響應中的 `pagination.page_flag`，最長 64 字節 |
| `page_size` | integer | 查詢 | 否 | 單頁返回條數（每個標的一條），默認 `10`，範圍 1~20 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/research/dimension-summary-v2?dimension=INSTITUTION&uid=d0e296b4-c2e4-4fad-837c-cd79aaed2e8e&market=US&page_size=5" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 最新評級摘要列表（每個標的一條）；無數據時為空數組 `[]` |
| `items[].code` | string | 標的代碼，格式 `MARKET.CODE`，如 `US.HLMAF` |
| `items[].rating` | integer | 分析師或機構評級：`1`=賣出（Sell）、`2`=持有（Hold）、`3`=買入（Buy）；未提供時為 `0` |
| `items[].target_price` | string | 目標價（按報告幣種計價的數字字符串，如 `"67.92"`）；無目標價時為 `"0"` |
| `items[].analyst_uid` | string | 給出該評級的分析師 UID；未提供時為空串 `""` |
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
        "analyst_uid": "e19c9f218af9820fd964864b748c3fc7d551f22f",
        "code": "US.HLMAF",
        "rating": 3,
        "recommendation_date": "2026-11-20",
        "target_price": "67.92"
      },
      {
        "analyst_uid": "2e3da8bcff952188747fbaedf8af2630cf3181f1",
        "code": "US.LYSCF",
        "rating": 3,
        "recommendation_date": "2026-11-20",
        "target_price": "12.02"
      }
    ]
  },
  "pagination": {
    "completed": false,
    "page_flag": "5"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `uid` 缺失、`dimension` 或 `market` 不在允許枚舉內、`page_size` 超出 1~20 或 `page_flag` 超過 64 字節 |
| -5 | backend_biz_error / internal_error | 無法識別的 `uid`（`backend_biz_error`）、非數字 `page_flag`（`internal_error`）或服務調用超時 |
| -11 | rate_limited | 請求頻率超出限制 |
