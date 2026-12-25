---
title: 港股/美股賣空異動榜
sidebar_position: 12
---

# 港股/美股賣空異動榜

<Badge type="info" text="GET" /> `/api/v1.0/quote/rank/short-selling`

獲取港股或美股賣空異動排行榜，返回最新賣空股數、賣空比例及其變化量，以及總成交量、空頭持倉規模、回補天數、周均/月均賣空數據和近 1/5/10 日漲跌幅。僅支持 `HK` 與 `US` 市場，可選傳 `plate_code` 按行業板塊篩選；`page_size` 默認 10、最大 35。需登錄並具備對應市場行情權限（美股支持實時或延時權限，港股需實時行情權限）。查詢單隻標的的歷史每日賣空成交或空頭持倉，請使用 `/api/v1.0/quote/{symbol}/short/daily-volume` 與 `/api/v1.0/quote/{symbol}/short/interest`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `market` | string | 查詢 | 是 | 市場代碼，僅支持 `HK`、`US` |
| `sort_field` | string | 查詢 | 否 | 排序字段，默認 `SHORT_NUMBER_CHANGE`，可選枚舉見下方 |
| `sort_dir` | string | 查詢 | 否 | 排序方向；`DESCENDING` 為降序（默認），`ASCENDING` 為升序 |
| `page_flag` | string | 查詢 | 否 | 分頁遊標；首頁不傳或傳空串，下一頁回傳上頁響應中的 `pagination.page_flag`，僅在 `pagination.completed` 為 `true` 時停止翻頁；最長 64 字符，默認 `""` |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 10，範圍 1~35 |
| `plate_code` | string[] | 查詢 | 否 | 行業板塊代碼列表，可多次重複傳同一查詢參數名（如 `plate_code=HK.LIST1079`），最多 20 個；不傳表示全市場 |

- **`sort_field` 可選值**：`SHORT_NUMBER_CHANGE`、`SHORT_RATIO_CHANGE`、`SHORT_NUMBER`、`SHORT_RATIO`、`VOLUME`、`POSITION_VOLUME`、`POSITION_RATIO`、`DAYS_TO_COVER`、`WEEK_AVG_VOLUME`、`WEEK_AVG_SHORT_NUMBER`、`WEEK_AVG_SHORT_RATIO`、`MONTH_AVG_VOLUME`、`MONTH_AVG_SHORT_NUMBER`、`MONTH_AVG_SHORT_RATIO`

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/rank/short-selling?market=HK&page_size=1&plate_code=HK.LIST1079" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 賣空異動榜條目列表；無數據時為空數組 |
| `items[].code` | string | 股票代碼，如 `HK.03033` |
| `items[].name` | string | 股票名稱 |
| `items[].close_price` | string | 收盤價（十進制數字字符串） |
| `items[].change_ratio` | string | 日漲跌幅，百分數（十進制數字字符串，如 `"-3.58"` 表示 `-3.58%`） |
| `items[].change_ratio_5d` | number | 近 5 日漲跌幅，百分數 |
| `items[].change_ratio_10d` | number | 近 10 日漲跌幅，百分數 |
| `items[].volume` | string | 成交量（股，十進制數字字符串） |
| `items[].short_number` | integer | 日賣空股數（股） |
| `items[].short_number_change` | integer | 日賣空股數變化量（股） |
| `items[].short_ratio` | string | 賣空比例，百分數（十進制數字字符串） |
| `items[].short_ratio_change` | string | 賣空比例變化量，百分點（十進制數字字符串） |
| `items[].short_position_volume` | string | 未平倉空頭股數（十進制數字字符串） |
| `items[].short_position_ratio` | string | 未平倉空頭佔總股本比例，百分數（十進制數字字符串） |
| `items[].days_to_cover` | number | 空頭回補天數（Days to Cover） |
| `items[].week_avg_short_number` | integer | 周均賣空股數（股） |
| `items[].week_avg_short_ratio` | string | 周均賣空比例，百分數（十進制數字字符串） |
| `items[].month_avg_short_number` | integer | 月均賣空股數（股） |
| `items[].month_avg_short_ratio` | string | 月均賣空比例，百分數（十進制數字字符串） |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `completed` | boolean | 是否已到末頁；僅在為 `true` 時停止翻頁 |
| `page_flag` | string | 下一頁分頁遊標；`completed` 為 `false` 時回傳給下一次請求的 `page_flag`，末頁為空串 |
| `total` | integer | 記錄總數；該接口固定返回 `0`，請根據 `completed` 判斷是否繼續翻頁 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "code": "HK.03033",
        "name": "南方恒生科技",
        "close_price": "3.438",
        "change_ratio": "-3.58",
        "change_ratio_5d": -7.82,
        "change_ratio_10d": -13.92,
        "volume": "6130776352",
        "short_number": 2948743200,
        "short_number_change": 1841317000,
        "short_ratio": "48.09",
        "short_ratio_change": "166.26",
        "short_position_volume": "120810081",
        "short_position_ratio": "0.84",
        "days_to_cover": 0.075,
        "week_avg_short_number": 1000860000,
        "week_avg_short_ratio": "33.57",
        "month_avg_short_number": 644198160,
        "month_avg_short_ratio": "28.22"
      }
    ]
  },
  "pagination": {
    "completed": false,
    "page_flag": "10",
    "total": 0
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如 `market` 非 `HK`/`US`、`page_size` 超出 1~35 或 `plate_code` 超過 20 個 |
| -5 | backend_biz_error / internal_error | 查詢服務返回業務錯誤或內部異常 |
| -7 | invalid_symbol | 傳入了無效或不存在的 `plate_code` |
| -8 | unsupported | `plate_code` 使用了未支持的市場前綴 |
| -9 | permission_denied | 未登錄或缺少請求市場的行情權限 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數等待後再請求 |
