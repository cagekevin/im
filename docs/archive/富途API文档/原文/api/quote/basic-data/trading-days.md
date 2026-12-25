---
title: 交易日曆
sidebar_position: 2
---

# 交易日曆

<Badge type="info" text="GET" /> `/api/v1.0/quote/trading-days`

獲取指定市場在 `[start, end]` 日期區間內的交易日曆（含端點），已自動過濾全天休市、週末及特殊休市假日。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `market` | string | 查詢 | 是 | 市場前綴，支持 `HK`、`US`、`SH`、`SZ`、`BJ`、`SG`、`JP`、`CA`、`AU`、`KR`、`JP_FUTURE`、`SG_FUTURE`、`BMD`、`FX`；常用前綴見[命名詞典](../naming-dictionary#market) |
| `start` | string | 查詢 | 是 | 起始日期（含，市場當地日曆），格式 `yyyy-MM-dd`，如 `2025-12-22` |
| `end` | string | 查詢 | 是 | 結束日期（含，市場當地日曆），格式 `yyyy-MM-dd`，如 `2025-12-26`；必須大於或等於 `start` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/trading-days?market=HK&start=2025-12-22&end=2025-12-26" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `trading_days` | object[] | 區間內的交易日列表（已過濾全天休市、週末及特殊假日） |
| `trading_days[].time` | string | 交易日期，格式 `yyyy-MM-dd`（市場當地日曆） |
| `trading_days[].trade_date_type` | string | 交易日類型，取值見下表（`WHOLE`、`MORNING`、`AFTERNOON`） |
| `trading_days[].trade_second` | integer | 當日總交易秒數（單位：秒），可用於識別半日市（如港股平安夜為 `9000` 秒） |

**trade_date_type 取值**

| 取值 | 說明 |
| --- | --- |
| `WHOLE` | 全天交易 |
| `MORNING` | 僅上午交易（下午休市） |
| `AFTERNOON` | 僅下午交易（上午休市） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "trading_days": [
      {
        "time": "2025-12-22",
        "trade_date_type": "WHOLE",
        "trade_second": 19800
      },
      {
        "time": "2025-12-23",
        "trade_date_type": "WHOLE",
        "trade_second": 19800
      },
      {
        "time": "2025-12-24",
        "trade_date_type": "MORNING",
        "trade_second": 9000
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如 `market` 不在枚舉內、日期格式非 `yyyy-MM-dd` 或 `start > end` |
| -5 | backend_biz_error / internal_error | 服務端異常或請求超時 |
| -11 | rate_limited | 請求超過限頻策略 |
