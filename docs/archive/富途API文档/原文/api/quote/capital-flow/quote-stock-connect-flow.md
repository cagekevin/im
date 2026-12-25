---
title: "個股滬深港通資金流"
sidebar_position: 7
---

# 個股滬深港通資金流

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/stock-connect/flow`

獲取單隻標的最近一日、一週、一月、一季的滬深港通淨流入及通道內排名，金額單位為元。港股返回南向資金，A 股返回北向資金；非滬深港通標的返回各週期空對象 `{}`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `HK.00700`、`SH.600519` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/stock-connect/flow" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `latest_daily_data` | boolean | 是否已更新至最新一日數據 |
| `day` | object | 最近一日淨流入；無數據時為空對象 `{}` |
| `day.shares` | integer | 淨流入股數 |
| `day.amount` | string | 淨流入金額，單位元（十進制數字字符串） |
| `day.rank` | integer | 通道內淨流入排名（缺失或為 0 時省略） |
| `week` | object | 最近一週淨流入；無數據時為空對象 `{}` |
| `week.shares` | integer | 淨流入股數 |
| `week.amount` | string | 淨流入金額，單位元（十進制數字字符串） |
| `week.rank` | integer | 通道內淨流入排名（缺失或為 0 時省略） |
| `month` | object | 最近一月淨流入；無數據時為空對象 `{}` |
| `month.shares` | integer | 淨流入股數 |
| `month.amount` | string | 淨流入金額，單位元（十進制數字字符串） |
| `month.rank` | integer | 通道內淨流入排名（缺失或為 0 時省略） |
| `quarter` | object | 最近一季淨流入；無數據時為空對象 `{}` |
| `quarter.shares` | integer | 淨流入股數 |
| `quarter.amount` | string | 淨流入金額，單位元（十進制數字字符串） |
| `quarter.rank` | integer | 通道內淨流入排名（缺失或為 0 時省略） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "latest_daily_data": true,
    "day": {
      "shares": 2317616,
      "amount": "794637178.639",
      "rank": 1
    },
    "week": {
      "shares": 8855335,
      "amount": "3147263440.081",
      "rank": 1
    },
    "month": {
      "shares": 5144922,
      "amount": "1529351447.231",
      "rank": 8
    },
    "quarter": {
      "shares": 21510536,
      "amount": "8608110079.574",
      "rank": 3
    }
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式不合法（需為 `MARKET.CODE` 格式） |
| -7 | invalid_symbol | 標的代碼不存在 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |
| -13 | quota_unavailable | 限頻服務暫不可用 |

## 說明

- 獲取逐日持股數量與持股比例時間序列請使用[滬深港通持股歷史](./quote-stock-connect-hold-ratio)。
