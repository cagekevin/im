---
title: 評級機構評級列表
sidebar_position: 60
---

# 評級機構評級列表

<Badge type="info" text="GET" /> `/api/v1.0/quote/research/institution-ratings`

獲取指定評級機構在美股或加拿大市場發佈的最新股票評級列表（包含標的代碼、評級、目標價與建議日期），默認返回最新 10 條。無需實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `institution_uid` | string | 查詢 | 是 | 機構 UID |
| `market` | string | 查詢 | 否 | 市場篩選，默認 `US`，可選 `US`、`CA` |
| `count` | integer | 查詢 | 否 | 返回條數，默認 `10`，範圍 1~20 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/research/institution-ratings?institution_uid=d0e296b4-c2e4-4fad-837c-cd79aaed2e8e&market=US&count=10" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 機構評級列表；無數據時為空數組 `[]` |
| `items[].code` | string | 標的代碼，格式 `MARKET.CODE`，如 `US.LYSCF` |
| `items[].rating` | integer | 機構評級：`1`=賣出（Sell）、`2`=持有（Hold）、`3`=買入（Buy） |
| `items[].target_price` | string | 目標價（按報告幣種計價的數字字符串，如 `"12.02"`）；無目標價時為 `"0"` |
| `items[].recommendation_date` | string | 評級建議日期，格式 `YYYY-MM-DD`（按 `market` 對應市場時區格式化）；未提供時為空串 `""` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "code": "US.LYSCF",
        "rating": 3,
        "recommendation_date": "2026-11-20",
        "target_price": "12.02"
      },
      {
        "code": "US.HLMAF",
        "rating": 3,
        "recommendation_date": "2026-11-20",
        "target_price": "67.92"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `institution_uid` 缺失、`market` 不在 `US`/`CA` 內或 `count` 超出 1~20 |
| -5 | backend_biz_error / internal_error | 無法識別的 `institution_uid`（`backend_biz_error`）或服務調用超時 |
| -11 | rate_limited | 請求頻率超出限制 |
