---
title: 期權標的排行
sidebar_position: 24
---

# 期權標的排行

<Badge type="info" text="GET" /> `/api/v1.0/quote/option-underlying-rank`

查詢期權標的排行列表，支持 `US_SECURITY`、`US_INDEX`、`HK_SECURITY`、`HK_INDEX` 四個市場，默認按期權總成交量（`VOLUME`）降序排列，`page_size` 默認 50、最大 200，支持通過 `trading_date` 查詢歷史榜單。返回標的代碼、名稱、期權總成交與總持倉、Put/Call 量倉比、隱含與歷史波動率及其變化、標的價格漲跌幅與市值；需登錄且具備對應市場期權實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `option_market` | string | 查詢 | 是 | 期權市場：`US_SECURITY`（美股股票）、`US_INDEX`（美股指數）、`HK_SECURITY`（港股股票）、`HK_INDEX`（港股指數） |
| `sort_type` | string | 查詢 | 否 | 排序字段，默認 `VOLUME`；可選 `VOLUME`、`VOLUME_RATIO`、`OPEN_INTEREST`、`OPEN_INTEREST_RATIO`、`PRICE`、`PRICE_CHANGE`、`IV`、`IV_CHANGE`、`HV`、`HV_CHANGE`、`IV_RANK`、`IV_PERCENTILE`、`MARKET_CAP` |
| `is_asc` | boolean | 查詢 | 否 | 是否升序排列，默認 `false`（降序） |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 50，範圍 1~200 |
| `page_flag` | string | 查詢 | 否 | 翻頁遊標；首頁不傳或傳空串，下一頁回傳上一頁響應中的 `pagination.page_flag`，最長 64 字節 |
| `trading_date` | string | 查詢 | 否 | 交易日，格式 `yyyy-MM-dd`（時區隨目標市場）；不傳則返回最新榜單 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/option-underlying-rank?option_market=US_SECURITY&page_size=1" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `ranks` | object[] | 期權標的排行列表；無數據時為空數組 |
| `ranks[].code` | string | 標的代碼，如 `US.SPY` |
| `ranks[].name` | string | 標的名稱；無數據時為 `null` |
| `ranks[].total_volume` | string | 期權總成交量（張，十進制數字字符串） |
| `ranks[].total_open_interest` | string | 期權總持倉量（張，十進制數字字符串） |
| `ranks[].volume_ratio` | string | Put/Call 成交量比，百分數口徑（十進制數字字符串，如 `"147.933"` 表示 `147.933%`） |
| `ranks[].open_interest_ratio` | string | Put/Call 持倉量比，百分數口徑（十進制數字字符串，如 `"162.852"` 表示 `162.852%`）；無數據時省略 |
| `ranks[].iv` | number | 隱含波動率（IV），百分數；無數據時省略 |
| `ranks[].iv_rank` | number | IV Rank，百分數；無數據時省略 |
| `ranks[].iv_percentile` | number | IV Percentile，百分數；無數據時省略 |
| `ranks[].price` | string | 標的最新價（十進制數字字符串） |
| `ranks[].change_rate` | number | 標的漲跌幅，百分數 |
| `ranks[].iv_change` | number | IV 日變化值，百分數；無數據時省略 |
| `ranks[].hv` | number | 歷史波動率（HV），百分數；無數據時省略 |
| `ranks[].hv_change` | number | HV 日變化值，百分數；無數據時省略 |
| `ranks[].market_cap` | number | 市值（按標的幣種計價）；指數等無市值標的省略 |
| `trading_date` | string | 榜單更新日期，格式 `YYYY-MM-DD`（UTC）；無數據時省略 |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `completed` | boolean | 是否已到末頁；僅在為 `true` 時停止翻頁 |
| `page_flag` | string | 下一頁遊標；`completed` 為 `false` 時回傳為下一次請求的 `page_flag`，末頁為空串 |
| `total` | integer | 命中標的總數 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "ranks": [
      {
        "code": "US.SPY",
        "name": "SPDR S&P 500 ETF",
        "total_volume": "18584258",
        "total_open_interest": "19375951",
        "volume_ratio": "147.933",
        "open_interest_ratio": "162.852",
        "iv": 35.313,
        "iv_rank": 100,
        "iv_percentile": 100,
        "price": "689.81",
        "change_rate": -3.640325757469932,
        "iv_change": 21.776,
        "hv": 25.364,
        "hv_change": 10.753,
        "market_cap": 739808888437.96
      }
    ],
    "trading_date": "2026-11-21"
  },
  "pagination": {
    "page_flag": "10",
    "completed": false,
    "total": 6013
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如 `page_size` 超出範圍或 `trading_date` 非合法日期 |
| -9 | permission_denied | 未登錄或未開通對應市場期權實時行情權限 |
| -10 | no_data | 指定條件下無排行數據 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數等待後再請求 |
