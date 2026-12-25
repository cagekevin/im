---
title: 分紅派息統計
sidebar_position: 20
---

# 分紅派息統計

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/corporate-actions/dividend-statistics`

獲取指定正股或 ETF 的分紅派息統計摘要與歷年年度股息彙總，包括股息率 TTM、股息支付率 LFY（僅正股）、派息頻率、累計派息次數、最近一次派息詳情、下一次派息預告及按自然年降序排列的年度股息列表。無需實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，例：`US.NVDA`、`HK.00700`、`HK.02800`，最多 32 字節 |
| `annual_count` | integer | 查詢 | 否 | 返回的自然年年度股息條數，默認 `5`，範圍 1~30 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.NVDA/corporate-actions/dividend-statistics?annual_count=1" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `dividend_count` | integer | 歷史累計派息總次數；無派息記錄時為 `0` |
| `dividend_yield_ttm` | number | 股息率 TTM（百分數，如 `5.00` 表示 `5%`）；無數據時為 `0` |
| `payout_ratio_lfy` | number | 最近完整財年（LFY）股息支付率（百分數，僅正股返回，ETF 或無數據時為 `0`） |
| `distribution_frequency` | integer | 派息頻率（次/年）；無數據時為 `0` |
| `recent_dividend` | object | 最近一次派息詳情；標的從未派息時為 `null` |
| `recent_dividend.statement` | string | 派息方案說明，例：`Cash Dividend: 0.25 USD Per Share` |
| `recent_dividend.dividend_per_share` | string | 本次每股派息金額（十進制數字字符串，以 `currency` 計價）；缺失時省略 |
| `recent_dividend.currency` | string | 派息幣種，如 `USD`、`HKD`；缺失時省略 |
| `recent_dividend.record_date` | string | 股權登記日，與同一記錄的其他日期同源（正股通常為 `MM/dd/yyyy`，ETF 可能為 `MMM dd, yyyy`）；缺失時省略 |
| `recent_dividend.ex_date` | string | 除淨日（正股通常為 `MM/dd/yyyy`，ETF 可能為 `MMM dd, yyyy` 格式） |
| `recent_dividend.payable_date` | string | 派息日（正股通常為 `MM/dd/yyyy`，ETF 可能為 `MMM dd, yyyy` 格式） |
| `recent_dividend.pub_date` | string | 公告日（正股通常為 `MM/dd/yyyy`，ETF 可能為 `MMM dd, yyyy` 格式） |
| `recent_dividend.ex_date_timestamp` | integer | 除淨日，Unix 秒級時間戳 |
| `next_dividend` | object | 下一次派息預告；無已公告的未來派息時為 `null` |
| `next_dividend.statement` | string | 派息方案說明，例：`Cash Dividend: 0.25 USD Per Share` |
| `next_dividend.dividend_per_share` | string | 本次每股派息金額（十進制數字字符串，以 `currency` 計價）；缺失時省略 |
| `next_dividend.currency` | string | 派息幣種，如 `USD`、`HKD`；缺失時省略 |
| `next_dividend.record_date` | string | 股權登記日，與同一記錄的其他日期同源（正股通常為 `MM/dd/yyyy`，ETF 可能為 `MMM dd, yyyy`）；缺失時省略 |
| `next_dividend.ex_date` | string | 除淨日（正股通常為 `MM/dd/yyyy`，ETF 可能為 `MMM dd, yyyy` 格式） |
| `next_dividend.payable_date` | string | 派息日（正股通常為 `MM/dd/yyyy`，ETF 可能為 `MMM dd, yyyy` 格式） |
| `next_dividend.pub_date` | string | 公告日（正股通常為 `MM/dd/yyyy`，ETF 可能為 `MMM dd, yyyy` 格式） |
| `annual_dividends` | object[] | 歷年自然年股息彙總列表（按年份從新到舊）；無數據時為空數組 `[]` |
| `annual_dividends[].year` | string | 自然年年份，例：`2026` |
| `annual_dividends[].annual_dividend_per_share` | number | 該自然年每股股息合計（按 `currency` 幣種） |
| `annual_dividends[].annual_dividend_yield` | number | 該自然年股息率（百分數，如 `1.0` 表示 `1%`） |
| `annual_dividends[].currency` | string | 股息貨幣單位，例：`USD`、`HKD`、`CNY` |

`recent_dividend` 和 `next_dividend` 中的每股金額、幣種和股權登記日均可能缺失，尤其是 ETF。僅返回該次派息自身提供的數據；不補零，也不按除淨日匹配其他記錄推算金額。

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "annual_dividends": [
      {
        "annual_dividend_per_share": 1.00,
        "annual_dividend_yield": 0.0213,
        "currency": "USD",
        "year": "2026"
      }
    ],
    "distribution_frequency": 4,
    "dividend_count": 57,
    "dividend_yield_ttm": 0.41,
    "next_dividend": {
      "currency": "USD",
      "dividend_per_share": "0.25",
      "ex_date": "12/02/2026",
      "record_date": "12/03/2026",
      "payable_date": "12/23/2026",
      "pub_date": "11/18/2026",
      "statement": "Cash Dividend: 0.25 USD Per Share"
    },
    "payout_ratio_lfy": 0.82,
    "recent_dividend": {
      "currency": "USD",
      "dividend_per_share": "0.25",
      "ex_date": "09/10/2026",
      "record_date": "09/11/2026",
      "ex_date_timestamp": 1788969600,
      "payable_date": "10/01/2026",
      "pub_date": "08/27/2026",
      "statement": "Cash Dividend: 0.25 USD Per Share"
    }
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式非法或 `annual_count` 超出 1~30 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | 標的代碼不存在 |
| -8 | unsupported | 不支持的市場前綴 |
| -10 | no_data | 該標的暫無分紅統計數據 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 從未派息的標的（如部分成長股或指數）可能返回 `dividend_count: 0`、`recent_dividend: null` 與 `annual_dividends: []`，也可能返回 `-10 no_data`。
- 逐筆歷史派息記錄請用 `GET /api/v1.0/quote/{symbol}/corporate-actions/dividends`，全市場派息日曆請用 `GET /api/v1.0/quote/dividend-calendar`。
