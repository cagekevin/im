---
title: 機構個股歷史評級
sidebar_position: 54
---

# 機構個股歷史評級

<Badge type="info" text="GET" /> `/api/v1.0/quote/{code}/research/institution-ratings`

獲取指定評級機構對單個標的的歷史評級列表（包含評級、目標價與建議日期），默認返回最新 10 條。無需實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `code` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `US.AAPL` |
| `institution_uid` | string | 查詢 | 是 | 機構 UID |
| `count` | integer | 查詢 | 否 | 返回條數，默認 `10`，範圍 1~20 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.AAPL/research/institution-ratings?institution_uid=7890753d-5482-4311-a7af-8d5feed39f3e&count=10" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 歷史評級列表；暫無評級時為空數組 `[]` |
| `items[].rating` | integer | 機構評級：`1`=賣出（Sell）、`2`=持有（Hold）、`3`=買入（Buy） |
| `items[].target_price` | string | 目標價（按報告幣種計價的數字字符串，如 `"370"`）；無目標價時為 `"0"` |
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
        "recommendation_date": "2026-11-09",
        "target_price": "0"
      },
      {
        "rating": 3,
        "recommendation_date": "2026-11-04",
        "target_price": "370"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `code` 格式不符合 `MARKET.CODE`、`institution_uid` 缺失或 `count` 超出 1~20 |
| -5 | backend_biz_error / internal_error | 無法識別的 `institution_uid`（`backend_biz_error`）或服務調用超時 |
| -7 | invalid_symbol | 標的代碼在證券庫中不存在 |
| -11 | rate_limited | 請求頻率超出限制 |
