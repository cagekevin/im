---
title: 盤中領漲/領跌榜
sidebar_position: 13
---

# 盤中領漲/領跌榜

<Badge type="info" text="GET" /> `/api/v1.0/quote/rank/top-movers`

獲取常規交易時段盤中領漲/領跌排行榜（按最新價漲跌幅排序），`DESCENDING` 為領漲榜（默認），`ASCENDING` 為領跌榜；支持 `HK`、`US`、`SH`、`SZ`、`SG`、`JP`、`AU`、`CA`、`MY` 市場。美股盤前、盤後與夜盤榜單請分別使用 `/api/v1.0/quote/rank/us-pre-market`、`/api/v1.0/quote/rank/us-after-hours` 與 `/api/v1.0/quote/rank/us-overnight`。需登錄並具備對應市場行情權限（美股支持實時或延時權限，其他市場需實時行情權限）。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `market` | string | 查詢 | 是 | 市場代碼：`HK`、`US`、`SH`、`SZ`、`SG`、`JP`、`AU`、`CA`、`MY` |
| `sort_dir` | string | 查詢 | 否 | 排序方向；`DESCENDING` 為領漲榜（默認），`ASCENDING` 為領跌榜 |
| `page_flag` | string | 查詢 | 否 | 分頁遊標；首頁不傳或傳空串，下一頁回傳上頁響應中的 `pagination.page_flag`，僅在 `pagination.completed` 為 `true` 時停止翻頁；最長 64 字符，默認 `""` |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 10，範圍 1~200 |
| `price_filter` | string | 查詢 | 否 | 價格篩選條件，默認 `ALL`（不限）：`LESS_THAN_1`（小於 1）、`BETWEEN_1_AND_10`（1 至 10）、`BETWEEN_10_AND_100`（10 至 100）、`GREATER_THAN_100`（大於 100）、`NEAR_52_WEEK_HIGH`（接近 52 周高點）、`NEAR_52_WEEK_LOW`（接近 52 周低點） |
| `market_cap_min` | number | 查詢 | 否 | 最小市值（按上市幣種計價），最小為 0，不傳不限制下限 |
| `market_cap_max` | number | 查詢 | 否 | 最大市值（按上市幣種計價），最小為 0，不傳不限制上限 |
| `pe_min` | number | 查詢 | 否 | 最小市盈率（PE），不傳不限制下限 |
| `pe_max` | number | 查詢 | 否 | 最大市盈率（PE），不傳不限制上限 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/rank/top-movers?market=HK&page_size=1" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 排行榜股票列表；無數據時為空數組 |
| `items[].code` | string | 股票代碼，如 `HK.00928` |
| `items[].name` | string | 股票名稱 |
| `items[].cur_price` | string | 最新價（十進制數字字符串） |
| `items[].change_ratio` | string | 漲跌幅，百分數（十進制數字字符串，如 `"38.666666667"` 表示 `38.666666667%`） |
| `items[].change_amount` | string | 漲跌額（十進制數字字符串） |
| `items[].turnover` | string | 成交額（按標的幣種計價，十進制數字字符串） |
| `items[].volume` | string | 成交量（股，十進制數字字符串） |
| `items[].turnover_ratio` | string | 換手率，百分數（十進制數字字符串） |
| `items[].pe_ttm` | number | 滾動市盈率（PE TTM） |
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
        "code": "HK.00928",
        "name": "帝王国际投资",
        "cur_price": "1.56",
        "change_ratio": "38.666666667",
        "change_amount": "0.435",
        "turnover": "4194407",
        "volume": "3035400",
        "turnover_ratio": "16.4",
        "pe_ttm": 156,
        "amplitude": 386.67
      }
    ]
  },
  "pagination": {
    "completed": false,
    "page_flag": "10",
    "total": 2875
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如 `market` 不在允許範圍內或 `page_size` 超出 1~200 |
| -5 | internal_error | 內部處理異常 |
| -9 | permission_denied | 未登錄或缺少請求市場的行情權限 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數等待後再請求 |
