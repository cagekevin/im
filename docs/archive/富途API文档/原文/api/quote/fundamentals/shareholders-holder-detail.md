---
title: 股東明細
sidebar_position: 23
---

# 股東明細

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/shareholders/holder-detail`

獲取指定股票的股東持股明細列表，支持按持有人類型、報告期或股東 ID 過濾，並按持股數量或持股變動數量排序。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `HK.00700`、`US.AAPL` |
| `request_type` | integer | 查詢 | 否 | 持有人類型過濾，默認 `1000`（全部）；取值詳見[命名詞典](/zh-hk/api/quote/naming-dictionary#holder-type) |
| `period_id` | integer | 查詢 | 否 | 持倉報告期 ID 過濾，默認 `0`（最新一期），範圍 `0~1000`；可從[股東概況](./shareholders-overview)的 `holding_period` 獲取 |
| `holder_id` | integer | 查詢 | 否 | 按股東 ID 過濾，默認 `0`（不過濾）；指定非 `0` 值時僅返回該股東跨期持倉 |
| `sort_column` | integer | 查詢 | 否 | 排序列，默認 `61`：`61`=持股數量、`62`=持股變動數 |
| `sort_type` | integer | 查詢 | 否 | 排序方向，默認 `0`：`0`=降序、`1`=升序 |
| `limit` | integer | 查詢 | 否 | 每頁條數，默認 `10`，最大 `50` |
| `next_key` | string | 查詢 | 否 | 翻頁遊標，首頁留空；續頁時回傳上一頁返回的 `pagination.next_key` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/shareholders/holder-detail?limit=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `holders` | object[] | 股東持股明細列表 |
| `holders[].period_text` | string | 報告期文本（季度），格式 `YYYY/QN`，如 `2026/Q4` |
| `holders[].holder_id` | integer | 股東 ID |
| `holders[].name` | string | 股東名稱；缺失時為 `null` |
| `holders[].holder_quantity` | integer | 持股數量（股） |
| `holders[].holder_quantity_change` | integer | 持股數量較上季環比變動（股） |
| `holders[].holder_pct` | number | 持股比例（百分數，如 `23.118` 表示 `23.118%`） |
| `holders[].holder_pct_change` | number | 持股比例較上季環比變動（百分點） |
| `holders[].holding_date` | integer | 持股日期，Unix 毫秒時間戳 |
| `holders[].holding_date_str` | string | 持股日期字符串（按香港時區轉換），格式 `yyyy-MM-dd` |
| `holders[].close_price` | number | 當期收盤價，單位為標的市場計價貨幣 |
| `holders[].price_change_pct` | number | 價格變動百分比（百分數，如 `-0.2314` 表示 `-0.2314%`） |
| `holders[].source_group_name` | string | 數據來源標籤（英文），如 `Annual Report`、`13F`、`Form 4` |
| `holders[].holder_date_stamp` | integer | 持股所屬報告週期時間戳，Unix 毫秒時間戳 |
| `holders[].is_min_period` | boolean | 是否為最早可用報告期 |
| `holders[].update_time` | integer | 數據更新時間，Unix 毫秒時間戳 |
| `holders[].update_time_str` | string | 數據更新時間字符串（按標的市場時區），格式 `yyyy-MM-dd HH:mm:ss` |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `has_more` | boolean | 是否還有下一頁；為 `false` 時停止翻頁 |
| `next_key` | string | 下一頁遊標，無更多頁時為 `"-1"` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "holders": [
      {
        "period_text": "2026/Q4",
        "holder_id": 337488017,
        "name": "Prosus Ventures",
        "holder_quantity": 2079512000,
        "holder_quantity_change": 0,
        "holder_pct": 23.118,
        "holder_pct_change": 0,
        "holding_date": 1767110400000,
        "holding_date_str": "2025-12-31",
        "close_price": 431,
        "price_change_pct": -0.2314,
        "source_group_name": "Annual Report",
        "holder_date_stamp": 1790784000000,
        "is_min_period": false,
        "update_time": 1795366271000,
        "update_time_str": "2026-11-23 00:51:11"
      },
      {
        "period_text": "2026/Q4",
        "holder_id": 10253703,
        "name": "Huateng Ma",
        "holder_quantity": 709859700,
        "holder_quantity_change": 0,
        "holder_pct": 7.891,
        "holder_pct_change": 0,
        "holding_date": 1767110400000,
        "holding_date_str": "2025-12-31",
        "close_price": 431,
        "price_change_pct": -0.2314,
        "source_group_name": "Annual Report",
        "holder_date_stamp": 1790784000000,
        "is_min_period": false,
        "update_time": 1795366271000,
        "update_time_str": "2026-11-23 00:51:11"
      }
    ]
  },
  "pagination": {
    "has_more": true,
    "next_key": "5"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式非法或參數超出允許範圍 |
| -7 | invalid_symbol | 標的代碼不存在或未在證券庫中匹配到 |
| -10 | no_data | 合法請求但當前條件下無股東持股明細 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 支持 HK、US、SG、JP、CA、AU、KR、BMS 市場的正股；A 股（SH/SZ/BJ）及 ETF、指數、窩輪、期權等返回 `-10 no_data`。
- 當傳入非 `0` 的 `holder_id` 查詢單個股東跨期持倉時，`sort_column` 不生效，結果按報告期升序返回。
