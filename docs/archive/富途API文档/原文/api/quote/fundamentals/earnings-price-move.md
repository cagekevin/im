---
title: 財報價格走勢
sidebar_position: 5
---

# 財報價格走勢

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/financials/earnings-price-move`

獲取以財報披露日為中心、跨多個財報期的逐日行情與期權波動率序列，以及近 N 期財報日平均漲跌幅彙總。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `HK.00700`、`US.AAPL` |
| `count` | integer | 查詢 | 否 | 返回最近 N 個財報期的數據，默認 `10`，最大 `50` |
| `overview_count` | integer | 查詢 | 否 | `overview` 彙總統計的財報期數，默認 `8`，最大 `50`；實際生效值取 `min(overview_count, count)` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/financials/earnings-price-move?count=5" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `records` | object[] | 跨財報期的逐日行情序列；合法標的但無數據時返回空數組 `[]` |
| `records[].fiscal_year` | integer | 財年，如 `2026` |
| `records[].financial_type` | integer | 財報期類型代碼：`1`=Q1、`2`=Q2、`3`=Q3、`4`=Q4、`5`=Q6 累計、`6`=Q9 累計、`7`=年報 |
| `records[].period_text` | string | 財報期文本，如 `2026/Q3` |
| `records[].pub_trading_day` | integer | 披露交易日，Unix 秒級時間戳 |
| `records[].pub_trading_day_str` | string | 披露交易日（市場時區日期串），格式 `YYYY-MM-DD` |
| `records[].pub_type` | integer | 披露時點類型：`0`=當天（未識別盤前/盤後）、`1`=盤前、`2`=盤後 |
| `records[].price_info_index` | integer | 披露日在該財報期子序列中的位置索引（即 `day_offset=0` 的位置） |
| `records[].day_offset` | integer | 相對披露日的偏移天數（`0`=披露當日，負數=披露前，正數=披露後） |
| `records[].trading_day` | integer | 當前行交易日，Unix 秒級時間戳 |
| `records[].trading_day_str` | string | 當前行交易日（市場時區日期串），格式 `YYYY-MM-DD` |
| `records[].open_price` | number | 開盤價 |
| `records[].close_price` | number | 收盤價 |
| `records[].highest_price` | number | 最高價 |
| `records[].lowest_price` | number | 最低價 |
| `records[].last_close_price` | number | 昨收價 |
| `records[].option_iv` | number | 期權隱含波動率（百分數）；無期權數據時省略 |
| `records[].option_hv` | number | 期權歷史波動率（百分數）；無期權數據時省略 |
| `records[].volume` | integer | 當日成交量（股） |
| `records[].volume_precision` | integer | 成交量精度 `n`，真實成交量等於 `volume / 10^n`（通常為 `0`） |
| `overview_recent_period_count` | integer | 彙總實際統計的近幾個財報期數；無數據時省略 |
| `overview_avg_earnings_day_change_pct` | number | 近 N 個財報期的財報日平均漲跌幅（百分數，如 `0.8485` 表示 `+0.8485%`）；無數據時省略 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "overview_avg_earnings_day_change_pct": 0.8485,
    "overview_recent_period_count": 4,
    "records": [
      {
        "close_price": 409.6,
        "day_offset": -5,
        "financial_type": 3,
        "fiscal_year": 2026,
        "highest_price": 415,
        "last_close_price": 417.8,
        "lowest_price": 406.2,
        "open_price": 414.2,
        "option_hv": 36.948,
        "option_iv": 34.2,
        "period_text": "2026/Q3",
        "price_info_index": 5,
        "pub_trading_day": 1794931200,
        "pub_trading_day_str": "2026-11-18",
        "pub_type": 0,
        "trading_day": 1794326400,
        "trading_day_str": "2026-11-11",
        "volume": 21153177,
        "volume_precision": 0
      },
      {
        "close_price": 398.8,
        "day_offset": -4,
        "financial_type": 3,
        "fiscal_year": 2026,
        "highest_price": 405.8,
        "last_close_price": 409.6,
        "lowest_price": 395.8,
        "open_price": 404,
        "option_hv": 37.931,
        "option_iv": 36.678,
        "period_text": "2026/Q3",
        "price_info_index": 5,
        "pub_trading_day": 1794931200,
        "pub_trading_day_str": "2026-11-18",
        "pub_type": 0,
        "trading_day": 1794412800,
        "trading_day_str": "2026-11-12",
        "volume": 25844607,
        "volume_precision": 0
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式非法，或 `count` / `overview_count` 超出 `50` |
| -7 | invalid_symbol | 標的代碼不存在或未在證券庫中匹配到 |
| -8 | unsupported | 非正股品類（如期權、期貨、外匯）或不支持的市場前綴 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 支持市場：HK / US / SH / SZ / JP / SG / CA / AU / KR / MY（`BMS.*`）。
- 僅適用正股類標的：期貨、期權、外匯等返回 `-8 unsupported`；ETF、指數及無財報行情的正股（如 `BJ.*`）返回 `ret_code=0` 且 `records` 為空數組 `[]`。
- 與[財報價格歷史](./earnings-price-history)不同，本接口的 `pub_trading_day` 與 `trading_day` 為秒級時間戳。
