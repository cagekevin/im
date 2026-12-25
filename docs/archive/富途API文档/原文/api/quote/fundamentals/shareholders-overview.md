---
title: 股東概況
sidebar_position: 21
---

# 股東概況

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/shareholders/overview`

獲取公司股東持股概況，返回前 N 大股東、按持有人類型聚合的持股佔比以及可用持倉報告期列表。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `HK.00700`、`US.AAPL` |
| `period_id` | integer | 查詢 | 否 | 持倉報告期 ID，默認 `0`（最新一期），範圍 `0~1000`；歷史期 ID 可從 `holding_period` 獲取 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/shareholders/overview" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `main_holder` | object[] | 前 N 大股東列表（含 `"Other"` 彙總項）；無數據時為空數組 |
| `main_holder[].static_date` | integer | 統計日期，Unix 秒級時間戳 |
| `main_holder[].static_date_str` | string | 統計日期字符串，格式 `yyyy-MM-dd`（UTC） |
| `main_holder[].name` | string | 股東名稱（`"Other"` 表示其餘股東彙總） |
| `main_holder[].holder_pct` | number | 持股比例（百分數，如 `23.11899` 表示 `23.11899%`） |
| `main_holder[].holder_id` | integer | 股東 ID；`"Other"` 彙總項固定為 `null` |
| `holder_type` | object[] | 按持有人類型統計的持股佔比列表；無數據時為空數組 |
| `holder_type[].static_date` | integer | 統計日期，Unix 秒級時間戳 |
| `holder_type[].static_date_str` | string | 統計日期字符串，格式 `yyyy-MM-dd`（UTC） |
| `holder_type[].name` | string | 持有人類型名稱（英文，如 `VC/PE Fund`、`Mutual Fund`、`Other`） |
| `holder_type[].holder_pct` | number | 該類型持有人合計持股比例（百分數，如 `23.20071` 表示 `23.20071%`） |
| `holder_type[].holder_id` | integer | 股東 ID；按類型聚合時通常為 `null` |
| `holding_period` | object[] | 可用持倉報告期列表，按 `period_id` 降序排列；無數據時為空數組 |
| `holding_period[].period_id` | integer | 持倉報告期 ID，可用於本接口或[股東明細](./shareholders-holder-detail)的 `period_id` 參數 |
| `holding_period[].period_text` | string | 報告期文本，格式 `YYYY/QN`，如 `2026/Q4` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "main_holder": [
      {
        "static_date": 1795414178,
        "static_date_str": "2026-11-23",
        "name": "Prosus Ventures",
        "holder_pct": 23.11899,
        "holder_id": 337488017
      },
      {
        "static_date": 1795414178,
        "static_date_str": "2026-11-23",
        "name": "Other",
        "holder_pct": 62.04492,
        "holder_id": null
      }
    ],
    "holder_type": [
      {
        "static_date": 1795414178,
        "static_date_str": "2026-11-23",
        "name": "VC/PE Fund",
        "holder_pct": 23.20071,
        "holder_id": null
      },
      {
        "static_date": 1795414178,
        "static_date_str": "2026-11-23",
        "name": "Mutual Fund",
        "holder_pct": 21.62076,
        "holder_id": null
      }
    ],
    "holding_period": [
      {
        "period_id": 92,
        "period_text": "2026/Q4"
      },
      {
        "period_id": 91,
        "period_text": "2026/Q3"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式錯誤或 `period_id` 超出 `0~1000` 範圍 |
| -7 | invalid_symbol | 標的代碼不存在或未在證券庫中匹配到 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 支持 HK、US、SG、JP、CA、AU、KR、BMS 市場的正股；A 股（SH/SZ/BJ）及 ETF、指數、窩輪、期權等返回三個空數組。
- 無論 `period_id` 是否為 `0`，響應均會返回 `holding_period` 列表。
- 注意 `static_date` 為 Unix 秒級時間戳，而股東明細、持股變動等接口中的日期時間戳為毫秒級。
