---
title: 財報日曆
sidebar_position: 13
---

# 財報日曆

<Badge type="info" text="GET" /> `/api/v1.0/quote/earnings-calendar`

按市場與日期範圍查詢財報發佈日曆，返回標的、發佈日期與時間戳、發佈時段、財報期、EPS/營收/EBIT 實際值與預測值及發佈狀態。需登錄且具備目標市場的實時行情權限。個股財報序列請用 `quote.financials_*`；期權財報機會請用 `quote.option_earnings_screener`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `market` | string | 查詢 | 是 | 市場代碼：`HK`、`US`、`SH`、`SZ`、`CN`、`SG`、`JP`、`AU`、`CA`、`MY`；`SH`、`SZ`、`CN` 均映射為 A 股 |
| `begin_date` | string | 查詢 | 否 | 開始日期，格式 `yyyy-MM-dd`（按目標市場時區）；不傳默認當天 |
| `end_date` | string | 查詢 | 否 | 結束日期，格式 `yyyy-MM-dd`（含當日，按目標市場時區）；不傳則僅查詢 `begin_date` 當天，與 `begin_date` 間隔不超過 7 天 |
| `sort_type` | string | 查詢 | 否 | 排序方式：`HOT`（熱門，默認）、`MARKET_CAP`（歷史市值）、`OPTION_VOLUME`（期權成交量）、`IV`、`IV_RANK`、`IV_PERCENTILE`、`RT_MARKET_CAP`（實時市值） |
| `count` | integer | 查詢 | 否 | 每個財報日最多返回條數，默認 `100`，支持 `1`~`1000` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/earnings-calendar?market=US&begin_date=2026-11-23&end_date=2026-11-29&count=20" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 按財報日展開的財報安排列表；無數據時為空數組 |
| `items[].code` | string | 標的代碼，如 `US.HPE` |
| `items[].name` | string | 標的名稱 |
| `items[].earnings_date` | string | 財報發佈日期，格式 `yyyy-MM-dd`（按目標市場時區；上游未提供日期文本時按發佈時間 UTC 日期回退） |
| `items[].earnings_timestamp` | integer | 財報發佈時間，Unix 微秒時間戳（僅確定日期時通常對應當日零點） |
| `items[].pub_type` | string | 發佈時段：`BEFORE`（盤前）、`AFTER`（盤後）、`REGULAR`（當日未區分盤前/盤後或常規時段） |
| `items[].period_text` | string | 財報期文本，如 `2026Q4`；未提供時可能為 `null` |
| `items[].eps_actual` | number | 每股收益（EPS）實際值；未發佈或缺失時為 `0` |
| `items[].eps_predict` | number | 每股收益（EPS）一致預期值；無預測時為 `0` |
| `items[].revenue_actual` | number | 營收實際值，單位為財報披露幣種原值（未縮放）；未發佈或缺失時為 `0` |
| `items[].revenue_predict` | number | 營收一致預期值，單位為財報披露幣種原值（未縮放）；無預測時為 `0` |
| `items[].ebit_actual` | number | 息稅前利潤（EBIT）實際值，單位為財報披露幣種原值（未縮放）；未發佈或缺失時為 `0` |
| `items[].ebit_predict` | number | 息稅前利潤（EBIT）一致預期值，單位為財報披露幣種原值（未縮放）；無預測時為 `0` |
| `items[].option_volume` | string | 期權成交量數字字符串；不可用時省略 |
| `items[].iv` | number | 隱含波動率（IV），百分數；不可用時省略 |
| `items[].iv_rank` | number | 隱含波動率排名（IV Rank），百分數；不可用時省略 |
| `items[].iv_percentile` | number | 隱含波動率百分位（IV Percentile），百分數；不可用時省略 |
| `items[].market_cap` | number | 實時市值；不可用時省略 |
| `items[].price` | string | 最新價數字字符串；不可用時省略 |
| `items[].published` | boolean | 財報是否已發佈（`true` 已發佈，`false` 待發布） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "code": "US.HPE",
        "name": "慧与科技",
        "earnings_date": "2026-11-23",
        "earnings_timestamp": 1795467600000000,
        "pub_type": "AFTER",
        "period_text": "2026Q4",
        "eps_actual": 0,
        "eps_predict": 1.0717,
        "revenue_actual": 0,
        "revenue_predict": 14425411720,
        "ebit_actual": 0,
        "ebit_predict": 2290381330,
        "published": false
      },
      {
        "code": "US.ZM",
        "name": "Zoom通讯",
        "earnings_date": "2026-11-23",
        "earnings_timestamp": 1795467600000000,
        "pub_type": "AFTER",
        "period_text": "2027Q3",
        "eps_actual": 0,
        "eps_predict": 0.8905,
        "revenue_actual": 0,
        "revenue_predict": 1278977610,
        "ebit_actual": 0,
        "ebit_predict": 513581240,
        "published": false
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如 `market` 不在枚舉內、日期跨度超過 7 天、`end_date` 早於 `begin_date` 或 `count` 超出範圍 |
| -5 | backend_biz_error / internal_error | 服務端業務錯誤或內部調用異常 |
| -9 | permission_denied | 未登錄或缺少目標市場實時行情權限 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | quota_unavailable | 限頻服務暫不可用 |

## 說明

- `begin_date` 與 `end_date` 間隔不得超過 7 天，且 `end_date` 不得早於 `begin_date`；兩參數均省略時默認查詢請求市場時區的當天。
- `SH`、`SZ` 與 `CN` 均映射為 A 股（返回 `SH.` / `SZ.` 前綴）；`MY` 返回馬來西亞標的（`BMS.` 前綴）。
- `option_volume`、`iv`、`iv_rank`、`iv_percentile`、`market_cap`、`price` 僅在服務端提供對應行情與期權數據時返回，未提供時省略該鍵。
