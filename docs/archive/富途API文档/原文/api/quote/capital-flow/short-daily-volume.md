---
title: 每日賣空成交
sidebar_position: 15
---

# 每日賣空成交

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/short/daily-volume`

獲取港股或美股可賣空標的的每日賣空交易數據，按時間由新到舊排序。港股返回成交維度明細與頂層累計空頭持倉字段，美股返回分交易所賣空股數與賣空佔比。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼（僅支持 `HK.*` 與 `US.*` 可賣空證券），如 `HK.00700`、`US.AAPL` |
| `count` | integer | 查詢 | 否 | 返回記錄條數，默認 `30`，範圍 `1~90` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/short/daily-volume?count=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `market` | string | 市場標識，固定返回 `"HK"` 或 `"US"` |
| `aggregated_short` | integer | 累計空頭持倉股數（僅 HK 返回） |
| `aggregated_short_ratio` | number | 累計空頭佔流通股比例（百分數，如 `0.62` 表示 `0.62%`；僅 HK 返回） |
| `new_time` | string | 累計空頭數據更新日期，格式 `dd/MM/yyyy`（僅 HK 返回；缺省時為 `null`） |
| `items` | object[] | 每日賣空成交明細列表，按時間由新到舊排序 |
| `items[].timestamp` | integer | 數據時間，Unix 毫秒時間戳 |
| `items[].timestamp_str` | string | 數據日期（按市場時區），格式 `YYYY-MM-DD` |
| `items[].shares_traded` | integer | 當日總成交股數（僅 HK 返回） |
| `items[].turnover` | number | 當日總成交金額（港幣；僅 HK 返回） |
| `items[].short_sell_shares_traded` | integer | 當日賣空股數（僅 HK 返回） |
| `items[].short_sell_turnover` | number | 當日賣空成交額（港幣；僅 HK 返回） |
| `items[].open_price` | number | 當日開盤價（港幣；僅 HK 返回） |
| `items[].close_price` | number | 當日收盤價，單位為標的市場計價貨幣 |
| `items[].last_close_price` | number | 上一交易日收盤價，單位為標的市場計價貨幣 |
| `items[].daily_trade_avg_ratio` | number | 當日賣空成交均比（百分數，如 `14.59` 表示 `14.59%`） |
| `items[].total_shares_short` | integer | 當日總賣空股數（僅 US 返回） |
| `items[].nasdaq_shares_short` | integer | 納斯達克賣空股數（僅 US 返回） |
| `items[].nyse_shares_short` | integer | 紐交所賣空股數（僅 US 返回） |
| `items[].short_percent` | number | 賣空佔比（百分數，如 `15.103` 表示 `15.103%`；僅 US 返回） |
| `items[].volume` | integer | 當日總成交量（股；僅 US 返回） |

## 響應示例

**港股示例**

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "market": "HK",
    "aggregated_short": 56894634,
    "aggregated_short_ratio": 0.62,
    "new_time": "13/11/2026",
    "items": [
      {
        "timestamp": 1795363200000,
        "timestamp_str": "2026-11-23",
        "shares_traded": 19037190,
        "turnover": 6395959548.48,
        "short_sell_shares_traded": 1957100,
        "short_sell_turnover": 657993820,
        "open_price": 335,
        "close_price": 334.8,
        "last_close_price": 344,
        "daily_trade_avg_ratio": 14.59
      }
    ]
  }
}
```

**美股示例**

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "market": "US",
    "items": [
      {
        "timestamp": 1795150800000,
        "timestamp_str": "2026-11-20",
        "total_shares_short": 12187196,
        "nasdaq_shares_short": 8841415,
        "nyse_shares_short": 3345781,
        "short_percent": 15.103,
        "volume": 80692545,
        "close_price": 342.56,
        "last_close_price": 349.21,
        "daily_trade_avg_ratio": 14.86
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式非法或 `count` 超出 `1~90` 範圍 |
| -7 | invalid_symbol | 標的代碼不存在或未在證券庫中匹配到 |
| -8 | unsupported | 所屬市場或證券品類不支持（僅支持 HK/US 可賣空證券） |
| -10 | no_data | 合法標的但當前無每日賣空數據 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 僅支持 HK 與 US 市場的可賣空正股、ETF 及 REIT；A 股、指數、窩輪、期權、期貨等返回 `-8 unsupported`。
- 港股空頭持倉與美股月度空頭持倉報告請使用[空頭持倉](./short-interest)。
