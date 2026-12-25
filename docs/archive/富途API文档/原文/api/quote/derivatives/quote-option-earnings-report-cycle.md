---
title: 財報週期期權分析
sidebar_position: 14
---

# 財報週期期權分析

<Badge type="info" text="GET" /> `/api/v1.0/quote/{code}/option-earnings-report-cycle`

獲取指定標的在當前及歷次財報週期的期權預期波動（Expected Move）、財報前後單日 IV/HV 與收盤價時間序列，以及歷次財報 IV Crush 與當日高低開表現。僅支持 `US` 與 `HK` 市場；需登錄且具備對應市場實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `code` | string | 路徑 | 是 | 期權標的代碼，格式為 `MARKET.CODE`，如 `US.TSLA`、`US.AAPL`、`HK.00700`，最長 64 字節 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.AAPL/option-earnings-report-cycle" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `expected_moves` | object[] | 各財報週期的期權預測波動列表（按財報日從近到遠）；無數據時為空數組 |
| `expected_moves[].earnings_quarter` | string | 財報季度，如 `2026Q4`；無數據時為 `null` |
| `expected_moves[].pub_time` | integer | 財報發佈時間戳，Unix 秒 |
| `expected_moves[].pub_type` | string | 發佈時段：`PRE_MARKET`（盤前）、`AFTER_HOURS`（盤後）、`REGULAR`（盤中或當日） |
| `expected_moves[].expected_move_ratio_newest` | number | 預測波動百分比最新值，百分數（如 `4.242` 表示 `4.242%`） |
| `expected_moves[].expected_move_ratio_highest` | number | 預測波動百分比最高值，百分數 |
| `expected_moves[].close_price` | number | 財報對應交易日收盤價；無數據時省略 |
| `expected_moves[].last_close_price` | number | 前一交易日收盤價；無數據時省略 |
| `history_details` | object[] | 歷次財報週期 IV Crush 與股價波動明細列表；無數據時為空數組 |
| `history_details[].earnings_quarter` | string | 財報季度；無數據時為 `null` |
| `history_details[].pub_time` | integer | 財報發佈時間戳，Unix 秒 |
| `history_details[].is_current_report_cycle` | boolean | 是否為當前最新財報週期 |
| `history_details[].iv_crush` | number | 標的整體 IV Crush，百分數；尚未公佈或無數據時省略 |
| `history_details[].strike_date_iv_crush` | number | 最近到期日鏈 IV Crush，百分數；尚未公佈或無數據時省略 |
| `history_details[].expected_move_ratio_newest` | number | 預測波動百分比，百分數；無數據時省略 |
| `history_details[].open_price` | number | 財報日開盤價；無數據時省略 |
| `history_details[].high_price` | number | 財報日最高價；無數據時省略 |
| `history_details[].low_price` | number | 財報日最低價；無數據時省略 |
| `cycle_quotes` | object[] | 各財報週期前後單日 IV/HV 與股價時間序列；無數據時為空數組 |
| `cycle_quotes[].earnings_quarter` | string | 財報季度；無數據時為 `null` |
| `cycle_quotes[].pub_trading_day_index` | integer | 財報發佈交易日在 `items` 中的索引下標（從 0 開始） |
| `cycle_quotes[].items` | object[] | 財報前後各交易日的 IV/HV 與收盤價明細列表 |
| `cycle_quotes[].items[].trading_day` | string | 交易日，格式 `YYYY-MM-DD`（按標的市場時區） |
| `cycle_quotes[].items[].iv` | number | 隱含波動率（IV），百分數 |
| `cycle_quotes[].items[].hv` | number | 歷史波動率（HV），百分數 |
| `cycle_quotes[].items[].close_price` | number | 收盤價 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "expected_moves": [
      {
        "earnings_quarter": "2026Q4",
        "pub_time": 1793653200,
        "pub_type": "AFTER_HOURS",
        "expected_move_ratio_newest": 4.242,
        "expected_move_ratio_highest": 4.528,
        "close_price": 331.648015877,
        "last_close_price": 338.063141704
      }
    ],
    "history_details": [
      {
        "earnings_quarter": "2026Q4",
        "pub_time": 1793653200,
        "is_current_report_cycle": false,
        "iv_crush": 6.06,
        "strike_date_iv_crush": 40.929,
        "expected_move_ratio_newest": 4.242,
        "open_price": 325.332814129,
        "high_price": 334.246041913,
        "low_price": 325.083003933
      }
    ],
    "cycle_quotes": [
      {
        "earnings_quarter": "2026Q4",
        "pub_trading_day_index": 5,
        "items": [
          {
            "trading_day": "2026-10-26",
            "iv": 28.844,
            "hv": 16.541,
            "close_price": 343.648897681
          }
        ]
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如 `code` 格式非 `MARKET.CODE` |
| -7 | invalid_symbol | 傳入的 `code` 不存在 |
| -8 | unsupported | 標的不屬於 `US` / `HK` 市場 |
| -9 | permission_denied | 未登錄或未開通對應市場實時行情權限 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數等待後再請求 |
