---
title: ETF 歷史資產規模
sidebar_position: 6
---

# ETF 歷史資產規模

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/etf/net-assets`

獲取 ETF 或基金的歷史資產淨值規模（AUM）時間序列及較上期變動率。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | ETF 代碼，格式 `MARKET.CODE`，如 `US.SPY`、`HK.02800`，最長 32 字節 |
| `count` | integer | 查詢 | 否 | 返回記錄條數，默認 `20`，範圍 `1–100` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.SPY/etf/net-assets?count=20" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `currency` | string | 資產規模貨幣代碼（ISO 4217，如 `USD`、`HKD`）；缺失時為 `null` |
| `items` | object[] | 歷史資產規模時間序列列表 |
| `items[].timestamp` | integer | 統計日期時間戳，Unix 毫秒 |
| `items[].assets_value` | string | 資產淨值規模金額，單位為 `currency` 對應基礎貨幣（如元/美元，十進制數字字符串） |
| `items[].change_rate` | number | 較上期資產規模變動率（百分數，如 `-8.767` 表示 `-8.767%`） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "currency": "USD",
    "items": [
      {
        "assets_value": "727003885626",
        "change_rate": -8.767,
        "timestamp": 1795104000000
      },
      {
        "assets_value": "796865207466",
        "change_rate": -1.526,
        "timestamp": 1793289600000
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式非法或 `count` 超出 `1–100` 範圍 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | 標的代碼不存在 |
| -10 | no_data | 該標的暫無 ETF 資產規模數據（如非 ETF 標的） |
| -11 | rate_limited | 請求頻率超出限制 |
