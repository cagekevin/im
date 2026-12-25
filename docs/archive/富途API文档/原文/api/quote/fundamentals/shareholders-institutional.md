---
title: 機構持股
sidebar_position: 24
---

# 機構持股

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/shareholders/institutional`

按季度報告期獲取標的的機構持股彙總統計，返回機構數量、合計持股數量與比例及其環比變化，以及報告期開盤價、收盤價、前收盤價與數據更新時間。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `HK.00700`、`US.AAPL` |
| `limit` | integer | 查詢 | 否 | 每頁返回的報告期數量，默認 `10`，範圍 `1~50` |
| `next_key` | string | 查詢 | 否 | 翻頁遊標，首頁留空；續拉更早報告期時回傳上一頁的 `pagination.next_key` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/shareholders/institutional?limit=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `holders` | object[] | 按報告期倒序排列的機構持股統計列表 |
| `holders[].period_text` | string | 報告期文本（季度），格式 `YYYY/QN`，如 `2026/Q4` |
| `holders[].institution_quantity` | integer | 持股機構數量 |
| `holders[].institution_quantity_change` | integer | 持股機構數量較上季環比變化 |
| `holders[].holder_quantity` | integer | 機構合計持股數量（股） |
| `holders[].holder_quantity_change` | integer | 機構持股數量較上季環比變化（股） |
| `holders[].holder_pct` | number | 機構合計持股比例（百分數，如 `46.745` 表示 `46.745%`） |
| `holders[].holder_pct_change` | number | 機構持股比例較上季環比變化（百分點，如 `-0.106` 表示下降 `0.106` 個百分點） |
| `holders[].close_price` | number | 該報告期收盤價，單位為標的市場計價貨幣 |
| `holders[].open_price` | number | 該報告期開盤價，單位為標的市場計價貨幣 |
| `holders[].last_close_price` | number | 該報告期前收盤價，單位為標的市場計價貨幣 |
| `holders[].update_time` | integer | 數據更新時間，Unix 毫秒時間戳 |
| `holders[].update_time_str` | string | 數據更新時間字符串（按標的市場時區），格式 `yyyy-MM-dd HH:mm:ss` |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `has_more` | boolean | 是否還有更早的報告期；為 `false` 時停止翻頁 |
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
        "institution_quantity": 851,
        "institution_quantity_change": -6,
        "holder_quantity": 4204724120,
        "holder_quantity_change": -10678461,
        "holder_pct": 46.745,
        "holder_pct_change": -0.106,
        "close_price": 431,
        "open_price": 430,
        "last_close_price": 432,
        "update_time": 1795408187000,
        "update_time_str": "2026-11-23 12:29:47"
      },
      {
        "period_text": "2026/Q3",
        "institution_quantity": 857,
        "institution_quantity_change": -34,
        "holder_quantity": 4215402581,
        "holder_quantity_change": -1390502,
        "holder_pct": 46.852,
        "holder_pct_change": 0.009,
        "close_price": 429.8,
        "open_price": 421.2,
        "last_close_price": 420.2,
        "update_time": 1795408187000,
        "update_time_str": "2026-11-23 12:29:47"
      }
    ]
  },
  "pagination": {
    "has_more": true,
    "next_key": "1759247999"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式非法或 `limit` 超出 `1~50` 範圍 |
| -7 | invalid_symbol | 標的代碼不存在或未在證券庫中匹配到 |
| -10 | no_data | 標的可解析但無機構持股數據 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 支持 HK、US、CA、AU、SG、JP、KR、BMS 市場有機構數據覆蓋的正股及部分 REIT；A 股（SH/SZ/BJ）、ETF、指數、期貨、期權、債券等無機構數據時返回 `-10 no_data`。
- 當 `pagination.has_more` 為 `true` 時，將 `pagination.next_key` 傳入下一次請求的 `next_key` 參數即可續拉更早報告期；當 `has_more` 為 `false` 時，`next_key` 為 `"-1"`。
