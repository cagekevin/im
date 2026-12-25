---
title: 市場熱議/熱度榜
sidebar_position: 10
---

# 市場熱議/熱度榜

<Badge type="info" text="GET" /> `/api/v1.0/quote/rank/hot-list`

獲取市場熱度排行榜，支持按交易、搜索、新聞或綜合熱度排序和按市值上下限篩選，返回各維度熱度值、環比變化及關聯社區或新聞摘要與鏈接。通過 `page_flag` 與 `page_size` 分頁（默認 10、最大 200）。漲跌幅榜請使用 `/api/v1.0/quote/rank/top-movers`。

`CROSS_MARKET` 與 `MARKET_ALL` 是服務端分別提供的兩個榜單。直接傳入對應的 `market`，不要在客戶端合併各市場結果。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `market` | string | 查詢 | 是 | 市場範圍：`HK`、`US`、`CN`（滬深 A 股合併）、`SG`、`AU`、`CA`、`JP`、`MY`、`CROSS_MARKET`（跨市場榜）、`MARKET_ALL`（全市場榜），見[命名詞典](../naming-dictionary#hot-list-market) |
| `sort_field` | string | 查詢 | 否 | 排序字段：`TRADE_HEAT`（交易熱度，默認）、`SEARCH_HEAT`（搜索熱度）、`NEWS_HEAT`（資訊熱度）、`AVERAGE_HEAT`（綜合熱度） |
| `sort_dir` | string | 查詢 | 否 | 排序方向；`DESCENDING` 為降序（默認），`ASCENDING` 為升序 |
| `page_flag` | string | 查詢 | 否 | 分頁遊標；首頁不傳或傳空串，下一頁回傳上頁響應中的 `pagination.page_flag`，僅在 `pagination.completed` 為 `true` 時停止翻頁；最長 64 字符，默認 `""` |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 10，範圍 1~200 |
| `market_cap_min` | number | 查詢 | 否 | 最小市值（按上市幣種計價），最小為 0，不傳不限制下限 |
| `market_cap_max` | number | 查詢 | 否 | 最大市值（按上市幣種計價），最小為 0，不傳不限制上限 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/rank/hot-list?market=HK&page_size=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 熱度榜股票列表；無數據時為空數組 |
| `items[].code` | string | 股票代碼，如 `HK.07709` |
| `items[].name` | string | 股票名稱 |
| `items[].trade_heat` | number | 交易熱度 |
| `items[].trade_heat_change` | number | 交易熱度較上期變化 |
| `items[].search_heat` | number | 搜索熱度 |
| `items[].search_heat_change` | number | 搜索熱度較上期變化 |
| `items[].news_heat` | number | 資訊熱度 |
| `items[].news_heat_change` | number | 資訊熱度較上期變化 |
| `items[].average_heat` | number | 綜合熱度 |
| `items[].average_heat_change` | number | 綜合熱度較上期變化 |
| `items[].news_type` | string | 關聯內容類型：`Community`（社區帖）或 `News`（新聞）；無關聯內容時省略 |
| `items[].news_title` | string | 關聯社區帖/新聞標題；無關聯內容時省略 |
| `items[].news_url` | string | 關聯新聞跳轉 URL（`news_type` 為 `News` 時返回；無關聯新聞時省略） |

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
        "code": "HK.07709",
        "name": "南方东英SK海力士每日杠杆最多 (2x) 产品",
        "trade_heat": 9999978,
        "trade_heat_change": 26,
        "search_heat": 6451613,
        "search_heat_change": 9,
        "news_heat": 9999983,
        "news_heat_change": 5,
        "average_heat": 8817191,
        "average_heat_change": 4,
        "news_type": "News",
        "news_title": "South Korean Finance Minister: Preparations Underway to Activate Stock Market Stabilization Fund; Other Contingency Plans Also Formulated",
        "news_url": "https://news.futunn.com/en/flash/1005303782?futusource=news_stock_stockpagebignews&ns_stock_id=87514253631005"
      },
      {
        "code": "HK.09988",
        "name": "阿里巴巴-W",
        "trade_heat": 6106280,
        "trade_heat_change": 1163,
        "search_heat": 9784549,
        "search_heat_change": 2,
        "news_heat": 6806473,
        "news_heat_change": -1,
        "average_heat": 7565767,
        "average_heat_change": 0
      }
    ]
  },
  "pagination": {
    "completed": false,
    "page_flag": "10",
    "total": 2511
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如 `market` 不在允許範圍內或 `page_size` 超出 1~200 |
| -5 | backend_biz_error / internal_error | 查詢服務返回業務錯誤或內部異常 |
| -10 | no_data | 所請求市場或篩選條件下暫無榜單數據 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數等待後再請求 |
