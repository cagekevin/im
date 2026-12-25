---
title: 高股息 / 股息增長榜
sidebar_position: 7
---

# 高股息 / 股息增長榜

<Badge type="info" text="GET" /> `/api/v1.0/quote/rank/dividend`

獲取高股息 / 股息增長排行榜，返回最新價、漲跌、總市值、滾動股息率（TTM）等指標；支持 `HK`、`US`、`SH`、`SZ`、`SG`、`JP`、`AU`、`CA`、`MY` 市場。默認篩選條件為最新價不低於 `1`、滾動股息率 TTM 介於 `0.001%` 至 `100%` 且市值不低於 `10000000000`（未傳 `market_cap_min` 時生效）。需登錄並具備對應市場行情權限（美股支持實時或延時權限，其他市場需實時行情權限）。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `market` | string | 查詢 | 是 | 市場代碼：`HK`、`US`、`SH`、`SZ`、`SG`、`JP`、`AU`、`CA`、`MY` |
| `rank_type` | string | 查詢 | 是 | 榜單類型：`HIGH_YIELD`（高股息）、`DIVIDEND_GROWTH`（股息增長）；當前版本兩種取值均按股息率 TTM 篩選與默認排序 |
| `sort_field` | string | 查詢 | 否 | 排序字段，默認 `NONE`，可選枚舉見下方 |
| `sort_dir` | string | 查詢 | 否 | 排序方向；`DESCENDING` 為降序（默認），`ASCENDING` 為升序 |
| `page_flag` | string | 查詢 | 否 | 分頁遊標；首頁不傳或傳空串，下一頁回傳上頁響應中的 `pagination.page_flag`，僅在 `pagination.completed` 為 `true` 時停止翻頁；最長 64 字符，默認 `""` |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 10，範圍 1~200 |
| `market_cap_min` | number | 查詢 | 否 | 最小市值（按上市幣種計價），最小為 0；不傳時默認下限為 `10000000000` |
| `market_cap_max` | number | 查詢 | 否 | 最大市值（按上市幣種計價），最小為 0，不傳不限制上限 |

- **`sort_field` 可選值**：`NONE`（默認）、`DIVIDEND_YIELD_TTM`、`PRICE`、`MARKET_CAP`、`CHANGE_RATE`、`CHANGE_AMOUNT`；枚舉亦接受 `AVG_DIVIDEND_YIELD_5Y`、`DISTRIBUTION_FREQUENCY`、`DIVIDEND_GROW_YEAR`、`DIVIDENDS_TTM`、`PAYOUT_RATIO_LFY`（當前均回退按 `DIVIDEND_YIELD_TTM` 排序）

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/rank/dividend?market=HK&rank_type=HIGH_YIELD&page_size=1" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 股息榜股票列表；無數據時為空數組 |
| `items[].code` | string | 股票代碼，如 `HK.00288` |
| `items[].name` | string | 股票名稱 |
| `items[].industry` | string | 所屬行業；當前暫未提供，固定返回空串 `""` |
| `items[].cur_price` | string | 最新價（十進制數字字符串） |
| `items[].change_amount` | string | 漲跌額（十進制數字字符串） |
| `items[].change_rate` | number | 漲跌幅，百分數（如 `-2.38` 表示 `-2.38%`） |
| `items[].market_cap` | number | 總市值（按標的幣種計價） |
| `items[].dividend_yield_ttm` | number | 滾動股息率（TTM），百分數 |
| `items[].avg_dividend_yield_5y` | number | 5 年平均股息率，百分數；當前暫未提供，固定返回 `0` |
| `items[].distribution_frequency` | string | 分紅頻率；當前暫未提供，固定返回 `"N/A"` |
| `items[].dividend_grow_year` | integer | 連續分紅增長年數；當前暫未提供，固定返回 `0` |
| `items[].dividends_ttm` | number | 滾動年度（TTM）每股股息；當前暫未提供，固定返回 `0` |
| `items[].payout_ratio_lfy` | number | 上財年派息比率，百分數；當前暫未提供，固定返回 `0` |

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
        "code": "HK.00288",
        "name": "万洲国际",
        "industry": "",
        "cur_price": "6.765",
        "change_amount": "-0.165",
        "change_rate": -2.38,
        "market_cap": 86796435255.75,
        "dividend_yield_ttm": 16.363,
        "avg_dividend_yield_5y": 0,
        "distribution_frequency": "N/A",
        "dividend_grow_year": 0,
        "dividends_ttm": 0,
        "payout_ratio_lfy": 0
      }
    ]
  },
  "pagination": {
    "completed": false,
    "page_flag": "10",
    "total": 358
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如缺少 `market`/`rank_type` 或 `page_size` 超出 1~200 |
| -5 | backend_biz_error / internal_error | 查詢服務返回業務錯誤或內部異常 |
| -9 | permission_denied | 未登錄或缺少請求市場的行情權限 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數等待後再請求 |
