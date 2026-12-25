---
title: 數字貨幣關聯 ETF
sidebar_position: 3
---

# 數字貨幣關聯 ETF

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/crypto/related-etf`

查詢指定數字貨幣（如 `CC.BTC`、`CC.ETH`）關聯的現貨與期貨 ETF 列表（如美股 `IBIT`、`FBTC`、`BITO` 等），支持按市場過濾、多字段排序和條數限制。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 數字貨幣標的代碼，格式 `MARKET.CODE`，如 `CC.BTC`、`CC.ETH`，最長 32 字節 |
| `market` | string | 查詢 | 否 | 按 ETF 所屬市場過濾：`ALL`（默認）、`US`、`HK`、`CA`、`AU`、`SG`、`JP` |
| `sort_field` | string | 查詢 | 否 | 排序字段：`PRICE`（最新價）、`CHANGE_RATE`（漲跌幅）、`YTD_CHANGE_RATE`（年初至今漲跌幅）、`VOLUME`（成交量）、`TURNOVER`（成交額，默認）、`ASSETS_SIZE`（資產規模） |
| `sort_dir` | string | 查詢 | 否 | 排序方向：`DESCENDING`（降序，默認）、`ASCENDING`（升序） |
| `page_size` | integer | 查詢 | 否 | 返回條數，默認 `50`，範圍 `1–200` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/CC.BTC/crypto/related-etf?market=ALL&sort_field=TURNOVER&sort_dir=DESCENDING&page_size=50" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 關聯 ETF 列表；無數據時為空數組 |
| `items[].code` | string | ETF 代碼，格式 `MARKET.CODE` |
| `items[].name` | string | ETF 名稱 |
| `items[].price` | number | 最新價（實際價格數值） |
| `items[].change_rate` | number | 漲跌幅（百分數，如 `1.2` 表示 `1.2%`） |
| `items[].ytd_change_rate` | number | 年初至今漲跌幅（百分數） |
| `items[].volume` | string | 成交量（股/份，十進制整數字符串） |
| `items[].turnover` | string | 成交額（對應交易幣種實際金額，十進制數字字符串） |
| `items[].market_cap` | string | 總市值（十進制數字字符串，僅正股關聯接口返回，本接口通常省略） |
| `items[].assets_size` | string | 資產管理規模 AUM（對應幣種實際金額，十進制數字字符串，無數據時省略） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "code": "US.IBIT",
        "name": "iShares Bitcoin Trust",
        "price": 52.34,
        "change_rate": 1.25,
        "ytd_change_rate": 45.2,
        "volume": "38451200",
        "turnover": "2012435800.5",
        "assets_size": "48520000000"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式非法或 `market` / `sort_field` / `sort_dir` / `page_size` 不合法 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | 標的代碼不存在 |
| -11 | rate_limited | 請求頻率超出限制 |
