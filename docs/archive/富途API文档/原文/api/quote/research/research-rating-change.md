---
title: 分析師評級變動列表
sidebar_position: 49
---

# 分析師評級變動列表

<Badge type="info" text="GET" /> `/api/v1.0/quote/research/rating-change`

獲取美股或加拿大股票的分析師評級變動列表，支持按上調（`UPGRADE`）、下調（`DOWNGRADE`）或首次評級（`NEW_RATING`）篩選，返回標的、本期與上次評級、目標價、機構信息及建議日期，支持遊標分頁，單頁最多返回 20 條。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `market` | string | 查詢 | 否 | 目標市場，默認 `US`；可選值：`US`、`CA` |
| `change_type` | string | 查詢 | 否 | 變動類型，默認 `UPGRADE`；可選值：`UPGRADE`（評級上調）、`DOWNGRADE`（評級下調）、`NEW_RATING`（首次評級） |
| `page_flag` | string | 查詢 | 否 | 翻頁遊標，默認為空串；首頁不傳或傳空串，續頁原樣回傳上一頁 `pagination.page_flag`，最多 64 字節 |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 `10`，範圍 1~20 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/research/rating-change?market=US&change_type=UPGRADE&page_size=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 評級變動記錄列表；無數據時為空數組 |
| `items[].code` | string | 標的代碼，格式 `MARKET.CODE`，例如 `US.AMZN` |
| `items[].name` | string | 標的名稱；優先返回簡體中文名稱，缺失時回退英文名稱 |
| `items[].rating` | integer | 本期評級：`1`=Sell（賣出）、`2`=Hold（持有）、`3`=Buy（買入） |
| `items[].last_rating` | integer | 上次評級：`1`=Sell（賣出）、`2`=Hold（持有）、`3`=Buy（買入）；`NEW_RATING` 或無上次評級時省略 |
| `items[].target_price` | string | 本期目標價，按報告幣種計價的實際價格字符串；無目標價時省略 |
| `items[].last_target_price` | string | 上次目標價，按報告幣種計價的實際價格字符串；`NEW_RATING` 或無上次目標價時省略 |
| `items[].change_type` | string | 變動類型：`UPGRADE`（上調）、`DOWNGRADE`（下調）、`NEW_RATING`（首次評級）、`UNKNOWN`（未知） |
| `items[].institution_name` | string | 機構名稱；無機構信息時為 `null` |
| `items[].institution_uid` | string | 機構唯一 ID；無機構信息時為 `null` |
| `items[].recommendation_date` | string | 本期建議日期（按請求 `market` 所在市場時區，格式 `YYYY-MM-DD`）；無日期時為空串或省略 |
| `items[].last_recommendation_date` | string | 上次建議日期（按請求 `market` 所在市場時區，格式 `YYYY-MM-DD`）；`NEW_RATING` 或無上次日期時省略，為 0 時返回空串 |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `total` | integer | 符合篩選條件的總記錄數 |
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
        "change_type": "UPGRADE",
        "code": "US.AMZN",
        "institution_name": "Oppenheimer",
        "institution_uid": "f066c627-1492-4d3b-9350-76eb98dd3df3",
        "last_rating": 3,
        "last_recommendation_date": "2026-10-30",
        "last_target_price": "285",
        "name": "亚马逊",
        "rating": 3,
        "recommendation_date": "2026-11-20",
        "target_price": "310"
      },
      {
        "change_type": "UPGRADE",
        "code": "US.WMT",
        "institution_name": "Jefferies",
        "institution_uid": "a6c0f666-d188-487b-be83-a53b2235ca95",
        "last_rating": 3,
        "last_recommendation_date": "2026-09-11",
        "last_target_price": "120",
        "name": "沃尔玛",
        "rating": 3,
        "recommendation_date": "2026-11-20",
        "target_price": "145"
      }
    ]
  },
  "pagination": {
    "completed": false,
    "page_flag": "2",
    "total": 4927
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `market` 或 `change_type` 不在允許枚舉內、`page_flag` 超過 64 字節或 `page_size` 超出 1~20 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時（如傳入非數字 `page_flag`） |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 目標價上調或下調且評級檔位不變時，也會出現在 `UPGRADE` 或 `DOWNGRADE` 結果中。
- 當 `change_type=NEW_RATING` 或單條記錄缺少上次價格/日期時，`last_rating`、`last_target_price` 與 `last_recommendation_date` 對應字段會省略。
