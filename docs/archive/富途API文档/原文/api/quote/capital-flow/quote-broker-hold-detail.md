---
title: 經紀商曆史持股
sidebar_position: 11
---

# 經紀商曆史持股

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/broker-hold-detail`

獲取指定港股單家 CCASS 經紀商的每日持股數量、持股佔比、淨增減股數、佔比變動及對應交易日股票開盤價與收盤價時間序列。僅支持港股（`HK.*`）。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 港股代碼，格式 `MARKET.CODE`，最多 32 字節，僅支持港股（如 `HK.00700`） |
| `broker_code` | string | 查詢 | 是 | CCASS 經紀商代碼，最多 32 字節，如 `C00019`（滙豐）、`A00003`（滬港通）、`A00004`（深港通） |
| `count` | integer | 查詢 | 否 | 返回歷史交易日條數，默認 30，範圍 1~90 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/broker-hold-detail?broker_code=C00019&count=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `broker_code` | string | 請求的 CCASS 經紀商代碼；缺失時為 `null` |
| `items` | object[] | 每日持股明細列表（按交易日倒序）；無數據時為空數組 |
| `items[].timestamp` | integer | 交易日 Unix 毫秒時間戳 |
| `items[].date` | string | 交易日，格式 `YYYY-MM-DD`（香港時區） |
| `items[].hold_shares` | string | 當日持股數量（股，十進制整數字符串） |
| `items[].hold_ratio` | number | 當日持股佔比，百分數（如 `32.39` 表示 `32.39%`） |
| `items[].hold_shares_change` | string | 較上一交易日淨增減股數（十進制整數字符串，正為增持，負為減持） |
| `items[].hold_ratio_change` | number | 較上一交易日持股佔比變動，百分點 |
| `items[].close_price` | number | 當日股票收盤價（港元） |
| `items[].open_price` | number | 當日股票開盤價（港元） |
| `items[].last_close_price` | number | 前一交易日股票收盤價（港元） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "broker_code": "C00019",
    "items": [
      {
        "close_price": 344,
        "date": "2026-11-20",
        "hold_ratio": 32.39,
        "hold_ratio_change": -0.01,
        "hold_shares": "2945428748",
        "hold_shares_change": "-1027751",
        "last_close_price": 348.4,
        "open_price": 341,
        "timestamp": 1795104000000
      },
      {
        "close_price": 348.4,
        "date": "2026-11-19",
        "hold_ratio": 32.4,
        "hold_ratio_change": 0.01,
        "hold_shares": "2946456499",
        "hold_shares_change": "1199595",
        "last_close_price": 372.8,
        "open_price": 361.8,
        "timestamp": 1795017600000
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 缺少 `broker_code`、`symbol` 格式不合法，或 `count` 超出 1~90 |
| -7 | invalid_symbol | `symbol` 對應的標的不存在 |
| -8 | unsupported | 非港股市場（僅支持 `HK.*`） |
| -10 | no_data | 該標的無 CCASS 經紀商曆史持股數據（如指數） |
| -5 | backend_biz_error / internal_error | 後端服務或處理異常 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- `broker_code` 可從 [CCASS 持股比例分佈](./quote-broker-hold-ratio) 或 [十大經紀商（歷史）](./top-brokers-history) 獲取。
