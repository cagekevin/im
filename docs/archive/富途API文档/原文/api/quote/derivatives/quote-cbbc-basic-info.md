---
title: 牛熊證街貨概覽
sidebar_position: 32
---

# 牛熊證街貨概覽

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/cbbc/basic-info`

獲取港股正股（個股或指數）對應的牛熊證街貨概覽，返回最近若干交易日的收市價、牛證/熊證總街貨量及可用回收價粒度列表。價格與粒度均已還原為實際貨幣單位（港股正股為港元），無需實時行情權限；按回收價區間分佈的街貨明細請查詢 `GET /api/v1.0/quote/{symbol}/cbbc/distribution`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 港股正股代碼，格式 `MARKET.CODE`，如 `HK.00700`、`HK.800000`（最多 32 字符） |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/cbbc/basic-info" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `currency` | string | 正股報價貨幣（如 `HKD`）；部分指數正股無報價貨幣時省略 |
| `items` | object[] | 最近若干交易日的牛熊證街貨概覽列表（按交易日倒序排列）；無數據時為空數組 `[]` |
| `items[].timestamp` | integer | 交易日 0 點時間戳，Unix 秒（香港當地時區 00:00:00） |
| `items[].close_price` | string | 當日正股收市價（十進制字符串，已還原，如 `"344"`） |
| `items[].prev_close_price` | string | 前一交易日正股收市價（十進制字符串，已還原）；無數據時省略 |
| `items[].bull_outstanding` | integer | 牛證總街貨量 |
| `items[].bear_outstanding` | integer | 熊證總街貨量 |
| `items[].intervals` | string[] | 可用回收價粒度列表（已還原為實際價格數值字符串，如 `["2", "5", "10"]`） |
| `items[].default_interval` | string | 默認回收價粒度（已還原）；無可用粒度時省略 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "currency": "HKD",
    "items": [
      {
        "bear_outstanding": 281274,
        "bull_outstanding": 603119,
        "close_price": "344",
        "default_interval": "5",
        "intervals": [
          "2",
          "5",
          "10"
        ],
        "prev_close_price": "348.4",
        "timestamp": 1795104000
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式不合法、超過 32 字符或請求參數錯誤 |
| -5 | backend_biz_error / internal_error | 非港股正股、標的無牛熊證數據，或服務調用異常、超時 |
| -7 | invalid_symbol | 標的在證券庫中不存在 |
| -11 | rate_limited | 請求頻率超出限制 |
