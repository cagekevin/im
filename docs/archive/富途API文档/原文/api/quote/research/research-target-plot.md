---
title: 個股目標價曲線
sidebar_position: 57
---

# 個股目標價曲線

<Badge type="info" text="GET" /> `/api/v1.0/quote/{code}/research/target-plot`

獲取單個標的近 1~24 個月的一致目標價與收盤價歷史時間序列，收盤價與目標價均為實際價格字符串。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `code` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，例如 `US.AAPL` |
| `months` | integer | 查詢 | 否 | 查詢時間跨度（月），默認 `4`，範圍 1~24 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.AAPL/research/target-plot?months=4" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 目標價與收盤價時間序列；無數據時為空數組 |
| `items[].timestamp` | integer | 點位時間，Unix 微秒時間戳 |
| `items[].close_price` | string | 該日實際收盤價字符串；缺失時為 `"0"` |
| `items[].target_price` | string | 該日一致目標價字符串；無目標價點位時為 `"0"` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "close_price": "302.928",
        "target_price": "329.391",
        "timestamp": 1785729600000000
      },
      {
        "close_price": "308.878",
        "target_price": "0",
        "timestamp": 1785816000000000
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `code` 格式非法或 `months` 超出 1~24 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | 標的代碼不存在 |
| -11 | rate_limited | 請求頻率超出限制 |
