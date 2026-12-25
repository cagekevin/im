---
title: "經濟事件日曆"
sidebar_position: 14
---

# 經濟事件日曆

<Badge type="info" text="GET" /> `/api/v1.0/quote/economic-calendar/list`

按日期區間、市場與重要性星級查詢經濟事件日曆，支持按 `tab_type` 切換經濟數據、財經事件、休市與精選欄目，並通過遊標分頁返回事件列表。當天熱門推薦請用 `quote.economic_calendar_hot`；按關鍵詞搜索請用 `quote.economic_calendar_search`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `begin_date` | string | 查詢 | 是 | 開始日期，格式 `yyyy-MM-dd`（東八區日曆日），如 `2026-11-23` |
| `end_date` | string | 查詢 | 否 | 結束日期，格式 `yyyy-MM-dd`（東八區日曆日）；不傳則僅查詢 `begin_date` 當天 |
| `tab_type` | string | 查詢 | 否 | 日曆欄目：`ECONOMIC_DATA`（經濟數據，默認）、`ECONOMIC_EVENT`（財經事件）、`HOLIDAY`（休市）、`SELECTION`（精選） |
| `market` | string | 查詢 | 否 | 市場篩選：`ALL`（默認）、`US`、`HK`、`SG`、`CN`、`JP`、`CA`、`AU`、`MY`、`KR` |
| `star` | integer | 查詢 | 否 | 重要性星級篩選：`0` 為全部（默認），`1`~`5` 為指定星級（常用 `1` 低、`2` 中、`3` 高） |
| `only_focus` | boolean | 查詢 | 否 | 是否僅返回焦點數據，默認 `false` |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 `50`，支持 `1`~`100` |
| `page_flag` | string | 查詢 | 否 | 翻頁遊標（長度不超過 128 字節）；首頁留空，下一頁回傳上一頁的 `pagination.page_flag` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/economic-calendar/list?begin_date=2026-11-23&end_date=2026-11-29&tab_type=ECONOMIC_DATA&page_size=50" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 經濟事件列表；無數據時為空數組 |
| `items[].item_type` | string | 條目類型：`ECONOMIC_DATA`（經濟數據）、`ECONOMIC_EVENT`（財經事件）、`HOLIDAY`（休市）、`EARNINGS`（財報）、`DIV_SPLIT`（權息）、`IPO`（新股）、`OTHER`（其他） |
| `items[].article_id` | string | 事件唯一標識；為空或缺失時省略 |
| `items[].title` | string | 事件標題；未提供時為 `null` |
| `items[].timestamp` | integer | 事件發佈時間，Unix 秒級時間戳 |
| `items[].country` | string | 國家或地區名稱；為空或缺失時省略（如休市條目） |
| `items[].star` | integer | 重要性星級（`1`~`5`）；無星級時省略（如休市條目） |
| `items[].previous` | string | 前值字符串；未公佈時可能為空串 `""`，非數值型事件或休市時為 `null` |
| `items[].consensus` | string | 一致預期值字符串；未提供時可能為空串 `""`，非數值型事件或休市時為 `null` |
| `items[].actual` | string | 實際公佈值字符串；未公佈時可能為空串 `""`，非數值型事件或休市時為 `null` |
| `items[].detail_url` | string | 事件詳情頁鏈接；無鏈接時省略 |
| `items[].is_focus` | boolean | 是否為焦點事件；未返回該標誌時省略 |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `total` | integer | 符合條件的總條數 |
| `completed` | boolean | 是否已到末頁；僅 `true` 時停止翻頁 |
| `page_flag` | string | 下一頁遊標；`completed` 為 `false` 時回傳給請求參數 `page_flag`，末頁為空串 `""` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "item_type": "ECONOMIC_DATA",
        "article_id": "calendar_economic_220085840",
        "title": "Year-on-year growth rate of China's national power generation installed capacity so far this year",
        "timestamp": 1795363200,
        "country": "China",
        "star": 3,
        "previous": "11.2",
        "consensus": "",
        "actual": "",
        "detail_url": "https://news.futunn.com/new-calendar/detail?show_bottom_bar=1&indicatorId=1468&event_time=1795363200"
      },
      {
        "item_type": "ECONOMIC_DATA",
        "article_id": "calendar_economic_177236894",
        "title": "New Zealand Retail Sales Volume QoQ",
        "timestamp": 1795383900,
        "country": "New Zealand",
        "star": 2,
        "previous": "-0.50",
        "consensus": "",
        "actual": "2.2",
        "detail_url": "https://news.futunn.com/new-calendar/detail?show_bottom_bar=1&indicatorId=692&event_time=1795383900"
      }
    ]
  },
  "pagination": {
    "total": 220,
    "completed": false,
    "page_flag": "1795507201179181"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如 `begin_date`/`end_date` 格式非 `yyyy-MM-dd`、`tab_type`/`market`/`star` 不在允許範圍內或 `page_size` 超出範圍 |
| -5 | backend_biz_error / internal_error | 服務端業務錯誤或內部調用異常 |
| -9 | permission_denied | 訪問策略拒絕 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | quota_unavailable | 限頻服務暫不可用 |

## 說明

- `begin_date` 與 `end_date` 均按東八區（UTC+8）日曆日解釋；`timestamp` 為 Unix 秒級時間戳。
- 不同欄目返回字段存在差異：休市（`HOLIDAY`）條目通常省略 `country`、`star` 與 `detail_url`；財經事件（`ECONOMIC_EVENT`）通常省略 `detail_url` 且 `previous`、`consensus`、`actual` 為 `null`。
