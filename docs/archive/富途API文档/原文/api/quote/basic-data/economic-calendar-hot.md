---
title: 經濟日曆熱門
sidebar_position: 8
---

# 經濟日曆熱門

<Badge type="info" text="GET" /> `/api/v1.0/quote/economic-calendar/hot`

獲取指定日期的熱門推薦經濟數據列表，支持按分頁遊標翻頁。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `limit` | integer | 查詢 | 否 | 每頁條數，默認 10，範圍 1~20 |
| `next_key` | string | 查詢 | 否 | 翻頁遊標，首頁不傳或傳空串；下一頁回傳上一頁 `pagination.next_key`，最大長度 20 字節 |
| `date` | string | 查詢 | 否 | 查詢日期，格式 `yyyyMMdd`，如 `20261024`；不傳默認當天 |
| `timezone` | string | 查詢 | 否 | 日期與時間對應的 IANA 時區，如 `America/New_York`；默認 `Asia/Shanghai` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/economic-calendar/hot?limit=5&date=20260916" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段（`data` 為對象數組，無數據時返回 `[]`）。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `[].event_text` | string | 經濟指標事件名稱；未返回時為 null |
| `[].previous` | string | 上期公佈值；未公佈或未返回時為 null |
| `[].predictive` | string | 市場預期值；無預期或未返回時為 null |
| `[].announce` | string | 本期實際公佈值；未公佈或未返回時為 null |
| `[].star` | integer | 重要性星級（1~5）；缺失或非數值時省略 |
| `[].event_time` | integer | 指標公佈時間，Unix 秒級時間戳；缺失或非數值時省略 |
| `[].country` | string | 國家或地區名稱（本地化文本）；未返回時為 null |
| `[].currency` | string | 幣種或地區展示文本，不保證為 ISO 幣種代碼；未返回時為 null |
| `[].unit` | string | 指標數值單位（如 `%`、`10,000 people`）；無單位或未返回時為 null |
| `[].unique_id` | string | 事件唯一標識；熱門接口可能返回 null |
| `[].detail_url` | string | 事件詳情頁鏈接；無鏈接或未返回時為 null |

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
      "announce": "4",
      "country": "United States",
      "currency": "United States",
      "detail_url": "https://news.futunn.com/new-calendar/detail?show_bottom_bar=1&indicatorId=77",
      "event_text": "U.S. Federal Reserve Interest Rate Decision (Upper Limit)",
      "event_time": 1789581600,
      "predictive": "4",
      "previous": "3.75",
      "star": 5,
      "unique_id": null,
      "unit": "%"
    }
  ],
  "pagination": {
    "has_more": false,
    "next_key": "-1"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數不合法，例如 `limit` 超出 1~20 範圍或 `next_key` 超出 20 字節 |
| -5 | backend_biz_error / internal_error | 服務端異常或請求超時 |
| -11 | rate_limited | 請求超過限頻策略 |
