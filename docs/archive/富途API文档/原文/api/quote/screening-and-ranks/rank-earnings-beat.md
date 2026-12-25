---
title: 盈利超預期榜
sidebar_position: 8
---

# 盈利超預期榜

<Badge type="info" text="GET" /> `/api/v1.0/quote/rank/earnings-beat`

獲取盈利超預期排行榜，按 `EPS`（每股收益）、`REVENUE`（營業收入）或 `EBIT`（息稅前利潤）的超預期表現篩選（默認篩選近 90 天披露、超預期比例大於 `0`，且 `EPS`/`REVENUE` 實際值大於 `0`），按 `sort_field` 固定降序排列（默認按 `MARKET_CAP`）。僅支持 `HK`、`US`、`SG`、`JP` 市場，`page_size` 默認 30、最大 300；需登錄並具備對應市場行情權限（美股支持實時或延時權限，其他市場需實時行情權限）。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `market` | string | 查詢 | 是 | 市場代碼，僅支持 `HK`、`US`、`SG`、`JP` |
| `beat_type` | string | 查詢 | 是 | 超預期指標：`EPS`（每股收益）、`REVENUE`（營業收入）、`EBIT`（息稅前利潤） |
| `term` | string | 查詢 | 否 | 報告期範圍，默認 `LATEST`；可選 `LATEST`、`LATEST_QUARTER`、`LATEST_HALF`、`LATEST_ANNUAL`、`ALL` |
| `sort_field` | string | 查詢 | 否 | 排序字段（固定降序），默認 `MARKET_CAP`；可選 `BEAT_RATIO`、`EARNING_DAY_CHG`、`RELEASED_DATE`、`ACTUAL`、`ESTIMATE`、`YOY`、`YOY_GROWTH`、`PE_TTM`、`DIVIDENDS_TTM`、`PRICE`、`CHANGE_RATE`、`MARKET_CAP` |
| `page_flag` | string | 查詢 | 否 | 分頁遊標；首頁不傳或傳空串，下一頁回傳上頁響應中的 `pagination.page_flag`，僅在 `pagination.completed` 為 `true` 時停止翻頁；最長 64 字符，默認 `""` |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 30，範圍 1~300 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/rank/earnings-beat?market=HK&beat_type=EPS&page_size=1" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 盈利超預期榜股票列表；無數據時為空數組 |
| `items[].code` | string | 股票代碼，如 `HK.00700` |
| `items[].name` | string | 股票名稱 |
| `items[].industry` | string | 所屬行業；當前暫未提供，固定返回空串 `""` |
| `items[].cur_price` | string | 最新價（十進制數字字符串） |
| `items[].last_close_price` | string | 昨收價（十進制數字字符串） |
| `items[].change_rate` | number | 漲跌幅，百分數 |
| `items[].market_cap` | number | 總市值（按標的幣種計價） |
| `items[].pe_ttm` | number | 滾動市盈率（PE TTM） |
| `items[].dividends_ttm` | number | 滾動股息率（TTM），百分數 |
| `items[].released_date` | string | 財報發佈日期，格式 `YYYY-MM-DD` |
| `items[].beat_ratio` | string | 超預期比例，百分數（十進制數字字符串，如 `"10.494"` 表示 `10.494%`） |
| `items[].actual` | number | 實際值 |
| `items[].estimate` | number | 一致預期值 |
| `items[].yoy` | number | 去年同期值 |
| `items[].yoy_growth` | number | 同比增長率，百分數 |
| `items[].earning_day_chg` | number | 財報日漲跌幅，百分數 |
| `items[].term` | string | 請求的報告期類型，如 `LATEST` |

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
        "code": "HK.00700",
        "name": "腾讯控股",
        "industry": "",
        "cur_price": "337.8",
        "last_close_price": "344",
        "change_rate": -1.802325581395349,
        "market_cap": 3071495423236.2,
        "pe_ttm": 11.17285,
        "dividends_ttm": 1.573,
        "released_date": "2026-11-18",
        "beat_ratio": "10.494",
        "actual": 8.1315,
        "estimate": 7.3592,
        "yoy": 7.4108,
        "yoy_growth": 9.724,
        "earning_day_chg": -6.545,
        "term": "LATEST"
      }
    ]
  },
  "pagination": {
    "completed": false,
    "page_flag": "10",
    "total": 43
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如缺少 `market`/`beat_type` 或 `page_size` 超出 1~300 |
| -5 | backend_biz_error / internal_error | 查詢服務返回業務錯誤或內部異常 |
| -9 | permission_denied | 未登錄或缺少請求市場的行情權限 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數等待後再請求 |
