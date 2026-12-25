---
title: 最新機構評級列表
sidebar_position: 48
---

# 最新機構評級列表

<Badge type="info" text="GET" /> `/api/v1.0/quote/research/latest-ratings`

獲取美股或加拿大股票的最新機構評級列表，包含標的代碼、評級、目標價、機構 UID、機構名稱與建議日期，支持遊標分頁，單頁最多返回 20 條。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `market` | string | 查詢 | 否 | 目標市場，默認 `US`；可選值：`US`、`CA` |
| `page_flag` | string | 查詢 | 否 | 翻頁遊標，默認為空串；首頁不傳或傳空串，續頁原樣回傳上一頁 `pagination.page_flag`，最多 64 字節 |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 `10`，範圍 1~20 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/research/latest-ratings?market=US&page_size=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 最新機構評級記錄列表；無數據時為空數組 |
| `items[].code` | string | 標的代碼，格式 `MARKET.CODE`，例如 `US.MGPPF` |
| `items[].rating` | integer | 機構評級：`1`=Sell（賣出）、`2`=Hold（持有）、`3`=Buy（買入） |
| `items[].target_price` | string | 目標價，按報告幣種計價的實際價格字符串；無目標價時為 `"0"` |
| `items[].institution_uid` | string | 機構唯一 ID；無機構信息時為 `null` |
| `items[].institution_name` | string | 機構名稱；無機構信息時為 `null` |
| `items[].recommendation_date` | string | 建議日期，按請求 `market` 對應市場時區格式化（`YYYY-MM-DD`）；缺失時為空串 |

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
        "code": "US.MGPPF",
        "institution_name": "Citi",
        "institution_uid": "d0923fc9-8546-4cf4-ba65-dd3a6a4283a7",
        "rating": 3,
        "recommendation_date": "2026-11-23",
        "target_price": "19.17"
      },
      {
        "code": "US.CAZGF",
        "institution_name": "Morgan Stanley",
        "institution_uid": "9a29ac93-221c-4c1a-ba1a-bbbbf57a5ca6",
        "rating": 3,
        "recommendation_date": "2026-11-23",
        "target_price": "3.32"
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
| -3 | invalid_parameter | `market` 不在 `US`/`CA` 枚舉內、`page_flag` 超過 64 字節或 `page_size` 超出 1~20 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時（如傳入非數字 `page_flag`） |
| -11 | rate_limited | 請求頻率超出限制 |
