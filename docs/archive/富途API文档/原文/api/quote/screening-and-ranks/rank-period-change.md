---
title: 多週期漲跌幅榜
sidebar_position: 11
---

# 多週期漲跌幅榜

<Badge type="info" text="GET" /> `/api/v1.0/quote/rank/period-change`

獲取多週期漲跌幅排行榜，按所選統計週期（`period_type`）漲跌幅排序，同時返回 5 分鐘、5 日、10 日、20 日、60 日、120 日、250 日、年初至今（YTD）多週期漲跌幅及最新價、成交額、成交量、市值、PE/PB、換手率、量比和振幅。默認過濾條件為最新價不低於 1、市值不低於 10000000、統計週期漲跌幅絕對值不超過 100000%。支持 `HK`、`US`、`SH`、`SZ`、`SG`、`JP`、`AU`、`CA`、`MY` 市場（`SH` 與 `SZ` 均對應 A 股市場），需登錄並具備對應市場行情權限（美股支持實時或延時權限，其他市場需實時行情權限）。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `market` | string | 查詢 | 是 | 市場代碼：`HK`、`US`、`SH`、`SZ`、`SG`、`JP`、`AU`、`CA`、`MY` |
| `period_type` | string | 查詢 | 否 | 排序統計週期，默認 `5DAY`；可選 `5MIN`、`1DAY`、`5DAY`、`20DAY`、`60DAY`、`120DAY`、`250DAY`、`YTD` |
| `sort_dir` | string | 查詢 | 否 | 排序方向；`DESCENDING` 為漲幅榜（默認），`ASCENDING` 為跌幅榜 |
| `page_flag` | string | 查詢 | 否 | 分頁遊標；首頁不傳或傳空串，下一頁回傳上頁響應中的 `pagination.page_flag`，僅在 `pagination.completed` 為 `true` 時停止翻頁；最長 64 字符，默認 `""` |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 10，範圍 1~200 |
| `price_filter` | string | 查詢 | 否 | 價格篩選條件，默認 `ALL`（不限）：`LESS_THAN_1`（小於 1）、`BETWEEN_1_AND_10`（1 至 10）、`BETWEEN_10_AND_100`（10 至 100）、`GREATER_THAN_100`（大於 100）、`NEAR_52_WEEK_HIGH`（接近 52 周高點）、`NEAR_52_WEEK_LOW`（接近 52 周低點） |
| `market_cap_min` | number | 查詢 | 否 | 最小市值（按上市幣種計價），最小為 0；不傳默認過濾市值不少於 `10000000` |
| `market_cap_max` | number | 查詢 | 否 | 最大市值（按上市幣種計價），最小為 0，不傳不限制上限 |
| `pe_min` | number | 查詢 | 否 | 最小市盈率（PE），不傳不限制下限 |
| `pe_max` | number | 查詢 | 否 | 最大市盈率（PE），不傳不限制上限 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/rank/period-change?market=HK&page_size=1" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 排行榜股票列表；無數據時為空數組 |
| `items[].code` | string | 股票代碼，如 `HK.08418` |
| `items[].name` | string | 股票名稱 |
| `items[].cur_price` | string | 最新價（十進制數字字符串） |
| `items[].change_ratio` | string | 今日（1 日）漲跌幅，百分數（十進制數字字符串，如 `"-0.781"` 表示 `-0.781%`）；各週期漲跌幅見 `change_rate_*` |
| `items[].turnover` | string | 成交額（按標的幣種計價，十進制數字字符串） |
| `items[].volume` | string | 成交量（股，十進制數字字符串） |
| `items[].market_cap` | number | 總市值（按標的幣種計價） |
| `items[].change_rate_5min` | number | 5 分鐘漲跌幅，百分數 |
| `items[].change_rate_5d` | number | 5 日漲跌幅，百分數 |
| `items[].change_rate_10d` | number | 10 日漲跌幅，百分數 |
| `items[].change_rate_20d` | number | 20 日漲跌幅，百分數 |
| `items[].change_rate_60d` | number | 60 日漲跌幅，百分數 |
| `items[].change_rate_120d` | number | 120 日漲跌幅，百分數 |
| `items[].change_rate_250d` | number | 250 日漲跌幅，百分數 |
| `items[].change_rate_ytd` | number | 年初至今（YTD）漲跌幅，百分數 |
| `items[].pe_ttm` | number | 滾動市盈率（PE TTM） |
| `items[].pb` | number | 市淨率（PB） |
| `items[].turnover_ratio` | string | 換手率，百分數（十進制數字字符串） |
| `items[].volume_ratio` | string | 量比（十進制數字字符串） |
| `items[].amplitude` | number | 振幅，百分數 |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `completed` | boolean | 是否已到末頁；僅在為 `true` 時停止翻頁 |
| `page_flag` | string | 下一頁分頁遊標；`completed` 為 `false` 時回傳給下一次請求的 `page_flag`，末頁為空串 |
| `total` | integer | 符合篩選條件的總條數 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "code": "HK.08418",
        "name": "傲迪玛汽车",
        "cur_price": "1.27",
        "change_ratio": "-0.781",
        "turnover": "20150",
        "volume": "16000",
        "market_cap": 1079500000,
        "change_rate_5min": 0,
        "change_rate_5d": 82.733,
        "change_rate_10d": 120.869,
        "change_rate_20d": 141.904,
        "change_rate_60d": 126.785,
        "change_rate_120d": 53.012,
        "change_rate_250d": 188.636,
        "change_rate_ytd": 108.196,
        "pe_ttm": 317.5,
        "pb": 26.45833,
        "turnover_ratio": "0.001",
        "volume_ratio": "0.168",
        "amplitude": 4.687
      }
    ]
  },
  "pagination": {
    "completed": false,
    "page_flag": "10",
    "total": 1306
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如 `market` 不在允許範圍內或 `page_size` 超出 1~200 |
| -5 | backend_biz_error / internal_error | 查詢服務返回業務錯誤或內部異常 |
| -9 | permission_denied | 未登錄或缺少請求市場的行情權限 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數等待後再請求 |
