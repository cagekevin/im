---
title: 經濟日曆搜索
sidebar_position: 9
---

# 經濟日曆搜索

<Badge type="info" text="GET" /> `/api/v1.0/quote/economic-calendar/search`

按關鍵詞搜索經濟日曆數據，支持按經濟數據、休市、經濟事件或權息類型篩選並分頁返回。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `keyword` | string | 查詢 | 是 | 搜索關鍵詞，如 `GDP`、`FOMC`，長度 1~200 字節 |
| `search_type` | integer | 查詢 | 是 | 搜索類型，取值見下表（`1`~`4`） |
| `limit` | integer | 查詢 | 否 | 每頁條數，默認 20，範圍 1~30 |
| `next_key` | string | 查詢 | 否 | 翻頁遊標，首頁不傳或傳空串；下一頁回傳上一頁 `pagination.next_key`，最大長度 20 字節 |
| `time_order_type` | integer | 查詢 | 否 | 時間排序方式：`0` 正序（默認），`1` 倒序；僅對 `search_type` 為 `2`（休市）或 `3`（經濟事件）生效 |

**search_type 取值**

| 取值 | 說明 |
| --- | --- |
| 1 | 經濟數據（ECONOMIC_DATA，如 CPI、GDP、非農就業、利率決議） |
| 2 | 休市（MARKET_CLOSE，各市場休市安排） |
| 3 | 經濟事件（ECONOMIC_EVENT，如央行講話、議息會議） |
| 4 | 權息（RIGHT_INTEREST，如分紅、拆合股） |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/economic-calendar/search?keyword=GDP&search_type=1&limit=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段（`data` 為對象數組，無匹配結果時返回 `[]`）。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `[].event_text` | string | 事件名稱；命中關鍵詞可能包含 `<em>` 高亮標籤；未返回時為 null |
| `[].previous` | string | 上期公佈值；休市/經濟事件等類型或未公佈時為 null |
| `[].predictive` | string | 市場預期值；無預期或非指標類型時為 null |
| `[].announce` | string | 本期實際公佈值；未公佈或非指標類型時為 null |
| `[].star` | integer | 重要性星級（1~5）；部分類型（如休市）不返回該字段時省略 |
| `[].event_time` | integer | 事件發佈或生效時間，Unix 秒級時間戳；缺失或非數值時省略 |
| `[].country` | string | 國家或地區名稱（本地化文本）；未返回時為 null |
| `[].currency` | string | 幣種或地區展示文本，不保證為 ISO 幣種代碼；未返回時為 null |
| `[].unit` | string | 指標數值單位；無單位或非指標類型時為 null |
| `[].unique_id` | string | 事件唯一標識，如 `calendar_economic:206736536`、`calendar_event:4416139`；未返回時為 null |
| `[].detail_url` | string | 事件詳情頁鏈接；無鏈接時為 null |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `has_more` | boolean | 是否還有下一頁 |
| `next_key` | string | 下一頁遊標；無更多數據時返回 `"-1"` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": [
    {
      "announce": "0.6",
      "country": "EU",
      "currency": null,
      "detail_url": "https://news.futunn.com/new-calendar/detail?show_bottom_bar=1&indicatorId=997",
      "event_text": "Eurozone <em>GDP</em> quarterly rate final value",
      "event_time": 1788771600,
      "predictive": "0.40",
      "previous": "0.40",
      "star": 2,
      "unique_id": "calendar_economic:206736536",
      "unit": null
    }
  ],
  "pagination": {
    "has_more": true,
    "next_key": "5"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如缺少 `keyword`、`search_type` 不在 `1~4` 內或 `limit` 超出 `1~30` |
| -5 | backend_biz_error / internal_error | 服務端異常或請求超時 |
| -11 | rate_limited | 請求超過限頻策略 |
