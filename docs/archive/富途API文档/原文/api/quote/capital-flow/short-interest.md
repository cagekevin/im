---
title: 空頭持倉
sidebar_position: 16
---

# 空頭持倉

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/short/interest`

獲取港股或美股的空頭持倉數據，按時間由新到舊排序。港股返回未平倉空頭股數、佔流通股比例與空倉平均成本，美股返回賣空股數、賣空比例、平均日成交量與回補天數。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼（僅支持 `HK.*` 與 `US.*` 正股/基金），如 `HK.00700`、`US.AAPL` |
| `count` | integer | 查詢 | 否 | 返回記錄條數，默認 `30`，範圍 `1~90` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/short/interest?count=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 空頭持倉記錄列表，按時間由新到舊排序 |
| `items[].timestamp` | integer | 數據時間戳（市場零點），Unix 毫秒時間戳 |
| `items[].timestamp_str` | string | 數據日期（按市場時區），格式 `YYYY-MM-DD` |
| `items[].aggregated_short` | integer | 未平倉空頭股數（僅 HK 返回） |
| `items[].aggregated_short_ratio` | number | 未平倉空頭佔流通股比例（百分數，如 `0.62` 表示 `0.62%`；僅 HK 返回） |
| `items[].close_price` | number | 當期收盤價，單位為標的市場計價貨幣 |
| `items[].last_close_price` | number | 上一交易日收盤價，單位為標的市場計價貨幣 |
| `items[].avg_cost` | number | 空倉平均成本（港幣；僅 HK 返回） |
| `items[].avg_daily_short_volume` | integer | 日均賣空成交量（股） |
| `items[].shares_short` | integer | 賣空股數（僅 US 返回） |
| `items[].short_percent` | number | 賣空比例（百分數，如 `0.992` 表示 `0.992%`；僅 US 返回） |
| `items[].avg_daily_share_volume` | integer | 平均日成交量（股；僅 US 返回） |
| `items[].days_to_cover` | number | 回補天數（僅 US 返回） |

## 響應示例

**港股示例**

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "timestamp": 1794499200000,
        "timestamp_str": "2026-11-13",
        "aggregated_short": 56894634,
        "aggregated_short_ratio": 0.62,
        "close_price": 386.6,
        "last_close_price": 398.8,
        "avg_cost": 386.599,
        "avg_daily_short_volume": 3513160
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
    "items": [
      {
        "timestamp": 1793332800000,
        "timestamp_str": "2026-10-30",
        "shares_short": 144791472,
        "short_percent": 0.992,
        "avg_daily_share_volume": 43085075,
        "days_to_cover": 3.36,
        "close_price": 344.368351045,
        "last_close_price": 348.645101596,
        "avg_daily_short_volume": 6720738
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
| -8 | unsupported | 所屬市場或證券品類不支持（僅支持 HK/US 正股與基金） |
| -10 | no_data | 合法標的但當前無空頭持倉數據 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 僅支持 HK 與 US 市場的正股、ETF 及 REIT；指數、窩輪、期權、期貨及非港美市場返回 `-8 unsupported`。
- 每日賣空成交數據請使用[每日賣空成交](./short-daily-volume)。
