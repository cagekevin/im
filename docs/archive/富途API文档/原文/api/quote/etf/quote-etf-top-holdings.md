---
title: ETF 前十大重倉股
sidebar_position: 9
---

# ETF 前十大重倉股

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/etf/top-holdings`

獲取 ETF 的前十大重倉成分列表及持倉佔 ETF 淨值比例。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | ETF 代碼，格式 `MARKET.CODE`，如 `US.SPY`、`US.QQQ`、`HK.02800`，最長 32 字節 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.SPY/etf/top-holdings" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `update_time` | integer | 持倉披露更新時間，Unix 毫秒時間戳 |
| `items` | object[] | 前十大重倉成分列表 |
| `items[].code` | string | 成分股標的代碼，格式 `MARKET.CODE`；若為債券等無法匹配標準證券代碼的持倉，則為空字符串 `""` |
| `items[].holding_name` | string | 成分股或持倉資產名稱；缺失時為 `null` |
| `items[].holding_rate` | number | 持倉佔 ETF 淨值比例（百分數，如 `8.382` 表示 `8.382%`） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "update_time": 1795104000000,
    "items": [
      {
        "code": "US.AAPL",
        "holding_name": "Apple Inc",
        "holding_rate": 8.382
      },
      {
        "code": "US.MSFT",
        "holding_name": "Microsoft Corp",
        "holding_rate": 6.032
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 缺失或格式非法 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | 標的代碼不存在 |
| -10 | no_data | 該標的暫無 ETF 重倉持倉數據（如非 ETF 標的） |
| -11 | rate_limited | 請求頻率超出限制 |
