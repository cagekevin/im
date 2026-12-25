---
title: 維度評級摘要
sidebar_position: 44
---

# 維度評級摘要

<Badge type="info" text="GET" /> `/api/v1.0/quote/research/dimension-summary`

按機構或分析師維度分頁查詢其在美股或加拿大市場覆蓋標的近一年的歷史評級明細；每隻標的的多條歷史評級會展開寫入 `items`。無需實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `dimension` | string | 查詢 | 否 | 查詢維度，默認 `INSTITUTION`（機構），可選 `ANALYST`（分析師） |
| `uid` | string | 查詢 | 是 | 機構 UID 或分析師 UID（與 `dimension` 對應） |
| `market` | string | 查詢 | 否 | 市場篩選，默認 `US`，可選 `US`、`CA` |
| `page_flag` | string | 查詢 | 否 | 翻頁遊標，首頁留空或傳空串 `""`，後續回傳上一頁響應中的 `pagination.page_flag`，最長 64 字節 |
| `page_size` | integer | 查詢 | 否 | 每頁按標的計數的條數，默認 `10`，範圍 1~20；由於單隻標的近一年的多條評級會展開寫入 `items`，返回 `items` 條數可能大於 `page_size` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/research/dimension-summary?dimension=INSTITUTION&uid=d0e296b4-c2e4-4fad-837c-cd79aaed2e8e&market=US&page_size=5" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 展開後的近一年曆史評級列表；無數據時為空數組 `[]` |
| `items[].code` | string | 標的代碼，格式 `MARKET.CODE`，如 `US.HLMAF` |
| `items[].rating` | integer | 分析師或機構評級：`1`=賣出（Sell）、`2`=持有（Hold）、`3`=買入（Buy） |
| `items[].target_price` | string | 目標價（按報告幣種計價的數字字符串，如 `"67.92"`）；無目標價時為 `"0"` |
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
        "code": "US.HLMAF",
        "rating": 3,
        "recommendation_date": "2026-11-20",
        "target_price": "67.92"
      },
      {
        "code": "US.HLMAF",
        "rating": 3,
        "recommendation_date": "2026-11-03",
        "target_price": "67.78"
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

## 說明

- `page_size` 與翻頁偏移量均按覆蓋標的數統計；同一只標的在近一年內若有多次評級調整，會展開為多條 `items` 記錄（同一 `code` 可能連續出現多次）。若只需每個標的的最新一條評級，請使用 `GET /api/v1.0/quote/research/dimension-summary-v2`。
