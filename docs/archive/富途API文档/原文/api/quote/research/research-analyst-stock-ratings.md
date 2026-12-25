---
title: 分析師個股歷史評級
sidebar_position: 52
---

# 分析師個股歷史評級

<Badge type="info" text="GET" /> `/api/v1.0/quote/{code}/research/analyst-ratings`

獲取指定分析師對單個標的的歷史評級列表（包含評級、目標價與建議日期），默認返回最新 10 條。無需實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `code` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `US.AAPL` |
| `analyst_uid` | string | 查詢 | 是 | 分析師 UID |
| `count` | integer | 查詢 | 否 | 返回條數，默認 `10`，範圍 1~20 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.AAPL/research/analyst-ratings?analyst_uid=37727e14b2f740d81740d32169c2fae37838ba2e&count=10" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 歷史評級列表；暫無評級時為空數組 `[]` |
| `items[].rating` | integer | 分析師評級：`1`=賣出（Sell）、`2`=持有（Hold）、`3`=買入（Buy） |
| `items[].target_price` | string | 目標價（按報告幣種計價的數字字符串，如 `"355"`）；無目標價時為 `"0"` |
| `items[].recommendation_date` | string | 評級建議日期，格式 `YYYY-MM-DD`（按標的所在市場時區格式化）；未提供時為空串 `""` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "rating": 3,
        "recommendation_date": "2026-11-19",
        "target_price": "355"
      },
      {
        "rating": 3,
        "recommendation_date": "2026-11-15",
        "target_price": "0"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `code` 格式不符合 `MARKET.CODE`、`analyst_uid` 缺失或 `count` 超出 1~20 |
| -5 | backend_biz_error / internal_error | 無法識別的 `analyst_uid`（`backend_biz_error`）或服務調用超時 |
| -7 | invalid_symbol | 標的代碼在證券庫中不存在 |
| -11 | rate_limited | 請求頻率超出限制 |
