---
title: 內部人交易
sidebar_position: 26
---

# 內部人交易

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/shareholders/insider-trades`

獲取公司內部人（董事、高管、持股 5% 以上股東）的交易記錄列表。數據基於美國 SEC 內部人申報（Form 3/4/144），支持按 `holder_id` 過濾與分頁查詢。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `US.AAPL`、`HK.09988` |
| `next_key` | string | 查詢 | 否 | 翻頁遊標，首頁留空；續頁時回傳上一頁返回的 `pagination.next_key` |
| `limit` | integer | 查詢 | 否 | 每頁條數，默認 `10`，最大 `50` |
| `holder_id` | integer | 查詢 | 否 | 按內部人 ID 過濾，默認 `0`（不過濾）；傳入非 `0` 值只返回該內部人的交易記錄，ID 可從[內部人持股](./shareholders-insider-holders)獲取 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.AAPL/shareholders/insider-trades?limit=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `trades` | object[] | 內部人交易記錄列表；無申報數據時為空數組 |
| `trades[].holder_id` | integer | 內部人 ID |
| `trades[].name` | string | 內部人姓名；缺失時為 `null` |
| `trades[].title` | string | 內部人頭銜；缺失時為 `null` |
| `trades[].trade_shares` | integer | 交易股數（正為買入/獲得，負為賣出/處置） |
| `trades[].min_trade_date` | integer | 區間內最早交易日，Unix 毫秒時間戳 |
| `trades[].max_trade_date` | integer | 區間內最晚交易日，Unix 毫秒時間戳 |
| `trades[].min_trade_date_str` | string | 區間內最早交易日字符串（按標的市場時區），格式 `yyyy-MM-dd` |
| `trades[].max_trade_date_str` | string | 區間內最晚交易日字符串（按標的市場時區），格式 `yyyy-MM-dd` |
| `trades[].min_price` | number | 區間內最低交易價格（USD）；無成交價的非市場處置等交易省略該字段 |
| `trades[].max_price` | number | 區間內最高交易價格（USD）；無成交價的非市場處置等交易省略該字段 |
| `trades[].security_holder_quantity` | integer | 該證券類型當前持股數量（股）；缺省時省略該字段 |
| `trades[].is_proposed_sale_of_securities` | boolean | 是否為計劃出售證券（Form 144）；缺失時為 `null` |
| `trades[].security_description` | string | 證券類型描述，如 `Common Stock`；缺失時為 `null` |
| `trades[].transaction_type` | string | 交易類型（英文），如 `Buy`、`Sell`、`Open Market Disposition`、`Other Disposition` |
| `trades[].source_group_name` | string | 數據來源，如 `Form 4`、`Form 144`；缺失時為 `null` |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `total` | integer | 交易記錄總數；無申報數據時可能省略 |
| `has_more` | boolean | 是否還有下一頁；無申報數據時可能省略，為 `false` 時停止翻頁 |
| `next_key` | string | 下一頁遊標，無更多頁時為 `"-1"` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "trades": [
      {
        "holder_id": 234085,
        "name": "Arthur Levinson",
        "title": "Lead Independent Director",
        "trade_shares": -90000,
        "min_trade_date": 1794758400000,
        "max_trade_date": 1794758400000,
        "min_trade_date_str": "2026-11-15",
        "max_trade_date_str": "2026-11-15",
        "min_price": 352.26,
        "max_price": 353.43,
        "security_holder_quantity": 3615576,
        "is_proposed_sale_of_securities": false,
        "security_description": "Common Stock",
        "transaction_type": "Open Market Disposition",
        "source_group_name": "Form 4"
      },
      {
        "holder_id": 234085,
        "name": "Arthur Levinson",
        "title": "Lead Independent Director",
        "trade_shares": -50000,
        "min_trade_date": 1794758400000,
        "max_trade_date": 1794758400000,
        "min_trade_date_str": "2026-11-15",
        "max_trade_date_str": "2026-11-15",
        "security_holder_quantity": 3615576,
        "is_proposed_sale_of_securities": false,
        "security_description": "Common Stock",
        "transaction_type": "Other Disposition",
        "source_group_name": "Form 4"
      }
    ]
  },
  "pagination": {
    "total": 206,
    "has_more": true,
    "next_key": "5"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式非法、`limit` 超出上限 `50` 或 `holder_id` 小於 `0` |
| -7 | invalid_symbol | 標的代碼不存在或未在證券庫中匹配到 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 覆蓋美股運營公司及海外雙重上市或 ADR 標的（如 `HK.09988`、部分 `JP`/`AU`/`CA` 標的）；A 股、多數港股及 ETF 等無此類申報的標的返回 `trades: []`，此時 `pagination` 可能僅包含 `next_key: "-1"`。
