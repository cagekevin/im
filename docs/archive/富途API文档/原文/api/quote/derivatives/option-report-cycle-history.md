---
title: "期權歷史財報週期明細"
sidebar_position: 31
---

# 期權歷史財報週期明細

<Badge type="info" text="GET" /> `/api/v1.0/quote/{code}/option-report-cycle-history`

查詢指定期權標的在當前及歷次財報週期的數據明細，包含財報發佈時間與時段、財報日開高低價、財報日前後單日收盤價序列（按交易日偏移 `delta`）、整體與最近到期日 IV Crush、預測波動百分比（最新值與最高值）及預測波動價格幅度（最新值與最高值）。僅支援 `US` 與 `HK` 市場；需登錄且具備對應市場實時行情權限。若需同時獲取週期單日 IV/HV 序列與聚合視圖，可調用[財報週期期權分析](./quote-option-earnings-report-cycle)。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `code` | string | 路徑 | 是 | 期權標的代碼，格式為 `MARKET.CODE`，如 `US.TSLA`、`US.AAPL`、`HK.00700`，最長 64 字節 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.TSLA/option-report-cycle-history" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `code` | string | 期權標的代碼，如 `US.TSLA` |
| `items` | object[] | 當前及歷次財報週期明細列表（按財報日從近到遠）；無數據時為空陣列 `[]` |
| `items[].earnings_quarter` | string | 財報季度，如 `2026Q1` |
| `items[].pub_time` | integer | 財報發佈時間戳，Unix 微秒 |
| `items[].pub_type` | string | 發佈時段：`PRE_MARKET`（盤前）、`AFTER_HOURS`（盤後）、`REGULAR`（常規時段） |
| `items[].is_current_report_cycle` | boolean | 是否為當前財報週期 |
| `items[].open_price` | string | 財報日開盤價（十進制字串） |
| `items[].high_price` | string | 財報日最高價（十進制字串） |
| `items[].low_price` | string | 財報日最低價（十進制字串） |
| `items[].iv_crush` | string | 標的整體 IV Crush（百分數字串，如 `-0.367` 表示 `-0.367%`） |
| `items[].strike_date_iv_crush` | string | 最近到期日鏈 IV Crush（百分數字串，如 `-0.452` 表示 `-0.452%`） |
| `items[].expected_move_newest_ratio` | string | 預測波動百分比最新值（百分數字串，如 `2.489` 表示 `2.489%`；無數據時省略） |
| `items[].expected_move_highest_ratio` | string | 預測波動百分比最高值（百分數字串，如 `8.082` 表示 `8.082%`；無數據時省略） |
| `items[].expected_move_newest_amount` | string | 預測波動價格幅度最新值（標的幣種十進制字串，如 `9.8125`；無數據時省略） |
| `items[].expected_move_highest_amount` | string | 預測波動價格幅度最高值（標的幣種十進制字串，如 `30.3175`；無數據時省略） |
| `items[].close_prices` | object[] | 財報日前後單日收盤價序列；無數據時為空陣列 |
| `items[].close_prices[].delta` | integer | 相對財報日的交易日偏移量：`0` 為財報日當天，`-1` 為前 1 個交易日，`1` 為後 1 個交易日 |
| `items[].close_prices[].close_price` | string | 該交易日收盤價（十進制字串） |

## 響應示例

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "code": "US.TSLA",
    "items": [
      {
        "earnings_quarter": "2026Q1",
        "pub_time": 1784206800000000,
        "pub_type": "PRE_MARKET",
        "is_current_report_cycle": false,
        "open_price": "381.686866285",
        "high_price": "384.566420572",
        "low_price": "374.847924856",
        "iv_crush": "-0.367",
        "strike_date_iv_crush": "-0.452",
        "expected_move_newest_ratio": "2.489",
        "expected_move_highest_ratio": "8.082",
        "expected_move_newest_amount": "9.8125",
        "expected_move_highest_amount": "30.3175",
        "close_prices": [
          {
            "delta": -1,
            "close_price": "383.739521537"
          },
          {
            "delta": 0,
            "close_price": "380.431925397"
          },
          {
            "delta": 1,
            "close_price": "370.48968053"
          }
        ]
      }
    ]
  }
}
```

## 錯誤碼

失敗響應（`code != 0`）會在頂層附加 `trace_id`（`code=0` 時省略）。

| code | 說明 |
| --- | --- |
| -3 | 參數缺失或格式非法，例如 `code` 非 `MARKET.CODE` 格式 |
| -5 | 下游統計服務調用失敗 |
| -7 | 傳入的 `code` 在證券庫中不存在 |
| -8 | 標的不屬於 `US` / `HK` 市場 |
| -9 | 未登錄或未開通對應市場實時行情權限 |
| -11 | 請求過於頻繁，按 `Retry-After` 秒數等待後再請求 |
