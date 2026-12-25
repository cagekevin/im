---
title: 財報價格歷史
sidebar_position: 6
---

# 財報價格歷史

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/financials/earnings-price-history`

獲取股票在歷次財報披露日及前後偏移日的股價表現，包括期權隱含預期波動、財報後 IV 收縮、財報對應交易日 OHLC 與成交量，以及以披露日為中心的每日收盤價序列。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `HK.00700`、`US.AAPL` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/financials/earnings-price-history" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `records` | object[] | 按財報披露期與偏移日展開的股價歷史記錄 |
| `records[].fiscal_year` | integer | 財年，如 `2026` |
| `records[].financial_type` | integer | 財報期類型代碼：`1`=Q1、`2`=Q2、`3`=Q3、`4`=Q4、`5`=Q6 累計、`6`=Q9 累計、`7`=年報 |
| `records[].period_text` | string | 財報期文本，如 `2026/Q3` |
| `records[].is_current` | boolean | 是否當前最新一期；部分標的未下發時省略 |
| `records[].pub_trading_day` | integer | 披露交易日，Unix 毫秒時間戳 |
| `records[].pub_trading_day_str` | string | 披露交易日（市場時區日期串），格式 `YYYY-MM-DD` |
| `records[].pub_time` | integer | 披露時間，Unix 秒級時間戳 |
| `records[].pub_time_str` | string | 披露時間（市場時區日期時間串），格式 `YYYY-MM-DD HH:mm:ss` |
| `records[].pub_type` | integer | 披露時點類型：`0`=當天（未識別盤前/盤後）、`1`=盤前、`2`=盤後 |
| `records[].predict_vola_ratio_newest` | number | 最新預期波動率（百分數，期權隱含）；無期權數據時省略 |
| `records[].predict_vola_ratio_highest` | number | 最高預期波動率（百分數，期權隱含）；無期權數據時省略 |
| `records[].predict_vola_val_newest` | number | 最新預期波動價格（計價貨幣單位）；無期權數據時省略 |
| `records[].predict_vola_val_highest` | number | 最高預期波動價格（計價貨幣單位）；無期權數據時省略 |
| `records[].option_iv_crush` | number | 財報後隱含波動率收縮值（百分點）；無期權數據時省略 |
| `records[].option_strike_date_iv_crush` | number | 財報到期日隱含波動率收縮值（百分點）；無期權數據時省略 |
| `records[].trading_day` | integer | 財報對應交易日，Unix 毫秒時間戳 |
| `records[].trading_day_str` | string | 財報對應交易日（市場時區日期串），格式 `YYYY-MM-DD` |
| `records[].open_price` | number | 財報對應交易日開盤價 |
| `records[].close_price` | number | 財報對應交易日收盤價 |
| `records[].highest_price` | number | 財報對應交易日最高價 |
| `records[].lowest_price` | number | 財報對應交易日最低價 |
| `records[].last_close_price` | number | 財報對應交易日昨收價 |
| `records[].volume` | integer | 財報對應交易日成交量（股） |
| `records[].schedule_delta` | integer | 相對披露日的偏移天數（負數表示披露前，正數表示披露後，`0` 表示披露當日） |
| `records[].schedule_close_price` | number | 對應偏移日的收盤價 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "records": [
      {
        "close_price": 348.4,
        "financial_type": 3,
        "fiscal_year": 2026,
        "highest_price": 365,
        "is_current": true,
        "last_close_price": 372.8,
        "lowest_price": 345,
        "open_price": 361.8,
        "option_iv_crush": -1.051,
        "option_strike_date_iv_crush": -13.322,
        "period_text": "2026/Q3",
        "predict_vola_ratio_highest": 4.513,
        "predict_vola_ratio_newest": 4.513,
        "predict_vola_val_highest": 17.565,
        "predict_vola_val_newest": 17.565,
        "pub_time": 1794931200,
        "pub_time_str": "2026-11-18 00:00:00",
        "pub_trading_day": 1794931200000,
        "pub_trading_day_str": "2026-11-18",
        "pub_type": 0,
        "schedule_close_price": 377.6,
        "schedule_delta": -15,
        "trading_day": 1795017600000,
        "trading_day_str": "2026-11-19",
        "volume": 76426269
      },
      {
        "close_price": 348.4,
        "financial_type": 3,
        "fiscal_year": 2026,
        "highest_price": 365,
        "is_current": true,
        "last_close_price": 372.8,
        "lowest_price": 345,
        "open_price": 361.8,
        "option_iv_crush": -1.051,
        "option_strike_date_iv_crush": -13.322,
        "period_text": "2026/Q3",
        "predict_vola_ratio_highest": 4.513,
        "predict_vola_ratio_newest": 4.513,
        "predict_vola_val_highest": 17.565,
        "predict_vola_val_newest": 17.565,
        "pub_time": 1794931200,
        "pub_time_str": "2026-11-18 00:00:00",
        "pub_trading_day": 1794931200000,
        "pub_trading_day_str": "2026-11-18",
        "pub_type": 0,
        "schedule_close_price": 383.6,
        "schedule_delta": -14,
        "trading_day": 1795017600000,
        "trading_day_str": "2026-11-19",
        "volume": 76426269
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 缺失或格式非法 |
| -7 | invalid_symbol | 標的代碼不存在或未在證券庫中匹配到 |
| -8 | unsupported | 市場不在支持範圍內（例如 KR、BJ） |
| -10 | no_data | 合法標的但無財報日股價歷史數據（如 ETF、指數、未覆蓋正股） |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 支持市場：HK / US / SH / SZ / JP / SG / MY / BMS / CA / AU；其它市場返回 `-8 unsupported`。
- 返回全量歷史財報披露日序列，不可按日期範圍篩選；逐日 OHLC 與波動率走勢請使用[財報價格走勢](./earnings-price-move)。
- 注意時間單位：`pub_trading_day` 與 `trading_day` 為毫秒時間戳，`pub_time` 為秒級時間戳。
