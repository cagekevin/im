---
title: 財報期權機會標的列表
sidebar_position: 17
---

# 財報期權機會標的列表

<Badge type="info" text="GET" /> `/api/v1.0/quote/option-earnings-screener`

返回臨近或覆蓋財報期的期權標的篩選列表，包含標的行情、隱含/歷史波動率、財報發佈時段、歷史 IV Crush 與預期波動。僅支持 `US_SECURITY` 與 `HK_SECURITY`，`page_size` 默認 50、最大 500；需登錄且具備對應市場期權實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `option_market` | string | 查詢 | 是 | 期權市場：`US_SECURITY`（美股股票）、`HK_SECURITY`（港股股票） |
| `sort_type` | string | 查詢 | 否 | 排序字段，默認 `EARNINGS_DATE`；可選 `EARNINGS_DATE`、`VOLUME`、`IV`、`MARKET_CAP`、`CHANGE_RATE`、`IV_RANK` |
| `is_asc` | boolean | 查詢 | 否 | 是否升序排列，默認 `true`（最近財報在前） |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 50，範圍 1~500 |
| `page_flag` | string | 查詢 | 否 | 翻頁遊標；首頁不傳或傳空串，下一頁回傳上一頁響應中的 `pagination.page_flag`，最長 64 字節 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/option-earnings-screener?option_market=US_SECURITY&page_size=1" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 財報期權機會標的列表；無數據時為空數組 |
| `items[].code` | string | 標的代碼，如 `US.BIDU` |
| `items[].name` | string | 標的名稱 |
| `items[].price` | string | 標的最新價（十進制數字字符串） |
| `items[].change_rate` | number | 標的漲跌幅，百分數（如 `-6.749` 表示 `-6.749%`） |
| `items[].market_cap` | number | 總市值（按標的幣種計價） |
| `items[].iv` | number | 隱含波動率（IV），百分數 |
| `items[].iv_rank` | number | IV Rank，百分數；無數據時省略 |
| `items[].iv_percentile` | number | IV Percentile，百分數；無數據時省略 |
| `items[].hv` | number | 歷史波動率（HV），百分數 |
| `items[].volume` | string | 期權成交量（張，十進制數字字符串） |
| `items[].open_interest` | string | 期權持倉量（張，十進制數字字符串） |
| `items[].earnings_timestamp` | integer | 財報發佈時間戳，Unix 微秒；無數據時省略 |
| `items[].earnings_quarter` | string | 財年季度，如 `2026Q3`；無數據時為 `null` |
| `items[].earnings_pub_type` | string | 財報發佈時段：`BEFORE`（盤前）、`AFTER`（盤後）、`REGULAR`（盤中或當日）；無數據時省略 |
| `items[].last_report_iv_crush` | number | 上次財報 IV Crush，百分數；無數據時省略 |
| `items[].history_report_iv_crush` | number | 歷史財報平均 IV Crush，百分數；無數據時省略 |
| `items[].last_report_chg_rate` | number | 上次財報日漲跌幅，百分數；無數據時省略 |
| `items[].history_report_chg_rate` | number | 歷史財報日平均漲跌幅，百分數；無數據時省略 |
| `items[].estimate_eps_yoy` | number | 預測 EPS 同比增長率，百分數；無數據時省略 |
| `items[].estimate_revenue_yoy` | number | 預測營收同比增長率，百分數；無數據時省略 |
| `items[].expected_move_ratio` | string | 預期波動幅度，百分數（十進制數字字符串，如 `"6.417"` 表示 `6.417%`）；無數據時省略 |
| `update_timestamp` | integer | 列表更新時間戳，Unix 微秒 |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `completed` | boolean | 是否已到末頁；僅在為 `true` 時停止翻頁 |
| `page_flag` | string | 下一頁遊標；`completed` 為 `false` 時回傳為下一次請求的 `page_flag`，末頁為空串 |
| `total` | integer | 命中標的記錄總數 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "code": "US.BIDU",
        "name": "Baidu",
        "price": "61.9",
        "change_rate": -6.749,
        "market_cap": 21150932075.3,
        "iv": 56.029,
        "iv_rank": 66.971,
        "iv_percentile": 89.682,
        "hv": 42.302,
        "volume": "37219",
        "open_interest": "376748",
        "earnings_timestamp": 1794805200000000,
        "earnings_quarter": "2026Q3",
        "earnings_pub_type": "BEFORE",
        "last_report_iv_crush": 1.465,
        "history_report_iv_crush": 5.179,
        "last_report_chg_rate": -5.374,
        "history_report_chg_rate": 6.377,
        "estimate_eps_yoy": 114.201,
        "estimate_revenue_yoy": -1.746,
        "expected_move_ratio": "6.417"
      }
    ],
    "update_timestamp": 1795408184000000
  },
  "pagination": {
    "page_flag": "10",
    "completed": false,
    "total": 5523
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如 `option_market` 或 `page_size` 超出範圍 |
| -9 | permission_denied | 未登錄或未開通對應市場期權實時行情權限 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數等待後再請求 |
