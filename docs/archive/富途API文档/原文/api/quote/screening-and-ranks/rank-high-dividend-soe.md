---
title: 高股息低估值榜（財務條件篩選）
sidebar_position: 9
---

# 高股息低估值榜（財務條件篩選）

<Badge type="info" text="GET" /> `/api/v1.0/quote/rank/high-dividend-soe`

按高股息低估值財務條件篩選港股標的（市淨率 PB 不超過 1、滾動股息率 TTM 不低於 5%、滾動市盈率 PE TTM 不低於 0），僅按財務條件篩選、不驗證企業所有制性質。按指定字段排序（默認按總市值降序），返回最新價、漲跌幅、總市值、PE/PB、滾動股息率（TTM）及近 5/10/20/60/120/250 日漲跌幅。`page_size` 默認 10、最大 300；需登錄並具備港股實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `sort_field` | string | 查詢 | 否 | 排序字段，默認 `MARKET_CAP`；可選 `DIVIDEND_YIELD_TTM`、`PB`、`PE_TTM`、`PRICE`、`CHANGE_RATIO`、`MARKET_CAP` |
| `sort_dir` | string | 查詢 | 否 | 排序方向；`DESCENDING` 為降序（默認），`ASCENDING` 為升序 |
| `page_flag` | string | 查詢 | 否 | 分頁遊標；首頁不傳或傳空串，下一頁回傳上頁響應中的 `pagination.page_flag`，僅在 `pagination.completed` 為 `true` 時停止翻頁；最長 64 字符，默認 `""` |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 10，範圍 1~300 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/rank/high-dividend-soe?page_size=1" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 篩選命中的股票列表；無數據時為空數組 |
| `items[].code` | string | 股票代碼，如 `HK.00857` |
| `items[].name` | string | 股票名稱 |
| `items[].industry` | string | 所屬行業；當前暫未提供，固定返回空串 `""` |
| `items[].cur_price` | string | 最新價（十進制數字字符串） |
| `items[].change_ratio` | string | 漲跌幅，百分數（十進制數字字符串） |
| `items[].market_cap` | number | 總市值（港元） |
| `items[].pe_ttm` | number | 滾動市盈率（PE TTM） |
| `items[].pb` | number | 市淨率（PB） |
| `items[].dividend_yield_ttm` | number | 滾動股息率（TTM），百分數 |
| `items[].change_rate_5d` | number | 5 日漲跌幅，百分數 |
| `items[].change_rate_10d` | number | 10 日漲跌幅，百分數 |
| `items[].change_rate_20d` | number | 20 日漲跌幅，百分數 |
| `items[].change_rate_60d` | number | 60 日漲跌幅，百分數 |
| `items[].change_rate_120d` | number | 120 日漲跌幅，百分數 |
| `items[].change_rate_250d` | number | 250 日漲跌幅，百分數 |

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
        "code": "HK.00857",
        "name": "中国石油股份",
        "industry": "",
        "cur_price": "10.07",
        "change_ratio": "0",
        "market_cap": 1843021246627.26,
        "pe_ttm": 8.54113,
        "pb": 0.96938,
        "dividend_yield_ttm": 5.243,
        "change_rate_5d": -3.079,
        "change_rate_10d": -3.451,
        "change_rate_20d": -0.885,
        "change_rate_60d": 4.141,
        "change_rate_120d": -0.907,
        "change_rate_250d": 21.879
      }
    ]
  },
  "pagination": {
    "completed": false,
    "page_flag": "10",
    "total": 361
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數不合法，例如 `sort_field` 枚舉錯誤或 `page_size` 超出 1~300 |
| -5 | backend_biz_error / internal_error | 查詢服務返回業務錯誤或內部異常 |
| -9 | permission_denied | 未登錄或缺少港股實時行情權限 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數等待後再請求 |
