---
title: 分析師財務預測
sidebar_position: 10
---

# 分析師財務預測

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/financials/estimate`

獲取個股歷史與未來多期的分析師一致財務預測（Consensus Mean）及實際公佈值。支持切換預測指標（`EPS_GAAP`、`REVENUE`、`EBIT`、`NET_INCOME_GAAP`）與報告週期（`AUTO`、`QUARTERLY`、`SEMI_ANNUAL`、`ANNUAL`）。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `US.AAPL`、`HK.00700` |
| `estimate_type` | string | 查詢 | 否 | 預測財務指標類型，默認 `EPS_GAAP`：`EPS_GAAP`（每股收益）、`REVENUE`（總收入）、`EBIT`（息稅前利潤）、`NET_INCOME_GAAP`（淨利潤） |
| `period_type` | string | 查詢 | 否 | 預測週期類型，默認 `AUTO`（自動按有數據週期返回，優先級為單季報 > 半年報 > 年報）：`AUTO`、`QUARTERLY`、`SEMI_ANNUAL`、`ANNUAL` |
| `hist_count` | integer | 查詢 | 否 | 返回的歷史預測期數，默認 `8`，範圍 `1~20` |
| `fut_count` | integer | 查詢 | 否 | 返回的未來預測期數，默認 `4`，範圍 `1~20` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.AAPL/financials/estimate?estimate_type=EPS_GAAP&period_type=QUARTERLY&hist_count=1&fut_count=1" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `period_type` | string | 實際返回的預測週期類型：`QUARTERLY`、`SEMI_ANNUAL`、`ANNUAL`、`UNKNOWN` |
| `currency` | string | 統計貨幣代碼（ISO 4217），如 `USD`、`HKD`、`CNY`；無預測數據時省略 |
| `historical_estimates` | object[] | 歷史各期實際值與分析師一致預測列表 |
| `historical_estimates[].fiscal_year` | integer | 財年，如 `2026` |
| `historical_estimates[].fiscal_quarter` | integer | 財季（`1~4`；半年度報告期通常為 `2` 或 `4`，年報為 `4`） |
| `historical_estimates[].period_str` | string | 週期字符串，如 `2026/Q4`、`2026/H1`、`2025/FY`；缺省時為 `null` |
| `historical_estimates[].actual_value` | string | 實際公佈值（十進制數字字符串）；無數據時省略 |
| `historical_estimates[].consensus_mean` | string | 分析師一致預測均值（十進制數字字符串）；無數據時省略 |
| `historical_estimates[].num_analysts` | integer | 參與預測的分析師人數 |
| `historical_estimates[].currency` | string | 單條記錄貨幣單位；未單獨下發時省略 |
| `future_estimates` | object[] | 未來各期分析師一致預測列表 |
| `future_estimates[].fiscal_year` | integer | 財年，如 `2027` |
| `future_estimates[].fiscal_quarter` | integer | 財季（`1~4`；半年度報告期通常為 `2` 或 `4`，年報為 `4`） |
| `future_estimates[].period_str` | string | 週期字符串，如 `2027/Q1`、`2026/FY`；缺省時為 `null` |
| `future_estimates[].actual_value` | string | 實際公佈值（十進制數字字符串）；未到披露期時省略 |
| `future_estimates[].consensus_mean` | string | 分析師一致預測均值（十進制數字字符串） |
| `future_estimates[].num_analysts` | integer | 參與預測的分析師人數 |
| `future_estimates[].currency` | string | 單條記錄貨幣單位；未單獨下發時省略 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "currency": "USD",
    "future_estimates": [
      {
        "consensus_mean": "2.9117",
        "fiscal_quarter": 1,
        "fiscal_year": 2027,
        "num_analysts": 25,
        "period_str": "2027/Q1"
      }
    ],
    "historical_estimates": [
      {
        "actual_value": "2.1",
        "consensus_mean": "1.9848",
        "fiscal_quarter": 4,
        "fiscal_year": 2026,
        "num_analysts": 27,
        "period_str": "2026/Q4"
      }
    ],
    "period_type": "QUARTERLY"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式非法、`estimate_type`/`period_type` 不在枚舉範圍內，或 `hist_count`/`fut_count` 超出 `1~20` |
| -7 | invalid_symbol | 標的代碼不存在或未在證券庫中匹配到 |
| -8 | unsupported | 不支持的市場前綴 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 支持市場：HK / US / SH / SZ / SG / JP / CA / AU 等主流股市正股。
- 當指定週期或標的無分析師預測數據時（如 ETF、指數、期貨或未覆蓋週期），接口返回 `ret_code=0`，`historical_estimates` 與 `future_estimates` 均為空數組 `[]` 並省略 `currency`。
