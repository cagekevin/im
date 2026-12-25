---
title: "滬深港通持股歷史"
sidebar_position: 8
---

# 滬深港通持股歷史

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/stock-connect/hold-ratio`

獲取單隻標的滬深港通持股數量、持股比例及每日淨買入時間序列，按時間倒序返回。港股為南向持股，A 股為北向持股；無持股數據時 `items` 返回空數組。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `HK.00700`、`SH.600519` |
| `end` | string | 查詢 | 否 | 截止日期（不含當日），格式 `yyyy-MM-dd`；不傳默認從最新日期開始，翻頁時改用 `page_flag` |
| `limit` | integer | 查詢 | 否 | 每頁返回條數，默認 `30`，範圍 `1~200` |
| `page_flag` | string | 查詢 | 否 | 翻頁遊標，首頁留空；下一頁傳入上一次響應頂層 `pagination.page_flag` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/stock-connect/hold-ratio?limit=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `hold_cost` | string | 估算持倉成本價，單位按標的市場計價貨幣元（十進制數字字符串；無數據時省略） |
| `update_time` | integer | 數據更新時間，Unix 秒級時間戳（無數據時省略） |
| `items` | object[] | 每日持股記錄列表，按時間倒序排列；無數據時為空數組 |
| `items[].timestamp` | integer | 持股日期，Unix 秒級時間戳（精確到日） |
| `items[].hold_shares` | integer | 持股數量，單位股 |
| `items[].hold_ratio` | string | 持股比例，百分數（十進制數字字符串，如 `"12.04"` 表示 `12.04%`） |
| `items[].net_buy_shares` | integer | 當日淨買入股數（缺失或為 0 時省略） |
| `items[].net_buy_amount` | string | 當日淨買入金額，單位元（十進制數字字符串；缺失或為 0 時省略） |
| `items[].open_price` | string | 當日開盤價，單位按標的市場計價貨幣元（十進制數字字符串；缺失或為 0 時省略） |
| `items[].close_price` | string | 當日收盤價，單位按標的市場計價貨幣元（十進制數字字符串；缺失或為 0 時省略） |
| `items[].last_close_price` | string | 上一交易日收盤價，單位按標的市場計價貨幣元（十進制數字字符串；缺失或為 0 時省略） |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `completed` | boolean | 是否已到末頁，`true` 時停止翻頁 |
| `page_flag` | string | 下一頁遊標（本頁最後一條記錄的 `timestamp`）；末頁為空串 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "hold_cost": "467.234",
    "update_time": 1795104000,
    "items": [
      {
        "timestamp": 1795104000,
        "hold_shares": 1095008914,
        "hold_ratio": "12.04",
        "net_buy_shares": 2317616,
        "net_buy_amount": "794637178.638",
        "open_price": "341",
        "close_price": "344",
        "last_close_price": "348.4"
      },
      {
        "timestamp": 1795017600,
        "hold_shares": 1092691298,
        "hold_ratio": "12.01",
        "net_buy_shares": 4219873,
        "net_buy_amount": "1480677671.886",
        "open_price": "361.8",
        "close_price": "348.4",
        "last_close_price": "372.8"
      }
    ]
  },
  "pagination": {
    "completed": false,
    "page_flag": "1794153600"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式不合法、`end` 格式不為 `yyyy-MM-dd` 或 `limit` 超出 `1~200` 範圍 |
| -7 | invalid_symbol | 標的代碼不存在 |
| -5 | backend_biz_error / internal_error | `page_flag` 非合法整數或服務調用異常 |
| -11 | rate_limited | 請求頻率超出限制 |
| -13 | quota_unavailable | 限頻服務暫不可用 |

## 說明

- 獲取最近一日/周/月/季累計淨流入及排名請使用[個股滬深港通資金流](./quote-stock-connect-flow)。
