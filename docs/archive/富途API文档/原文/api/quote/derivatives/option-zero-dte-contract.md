---
title: 指定標的+行權日的末日期權合約列表
sidebar_position: 26
---

# 指定標的+行權日的末日期權合約列表

<Badge type="info" text="POST" /> `/api/v1.0/quote/option-zero-dte-contract`

獲取指定美股標的在指定行權日下的末日期權（0DTE）合約列表，返回看漲/看跌合約價格、成交量與持倉量、隱含波動率、希臘字母值及買賣方盈虧平衡與盈利概率。請先通過 [末日期權標的篩選](./option-zero-dte-screener) 獲取標的及對應鏈信息；需登錄且具備美股期權實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `code` | string | 請求體 | 是 | 標的代碼，格式為 `MARKET.CODE`，如 `US.SPY`、`US..SPX`，最長 64 字節 |
| `strike_date_timestamp` | integer | 請求體 | 是 | 行權日時間戳，Unix 秒；將篩選結果返回的微秒級 `strike_date_timestamp` 整除 `1000000` 後傳入，最小值為 1 |
| `chain_info` | object | 請求體 | 否 | 期權鏈標識對象，建議將篩選結果返回的 `chain_info` 原樣傳入；不傳時在當前線上環境可能返回空列表 |
| `sort_type` | string | 請求體 | 否 | 排序字段，默認 `VOLUME`；可選 `VOLUME`、`OPEN_INTEREST`、`IV`、`DELTA` |
| `is_asc` | boolean | 請求體 | 否 | 是否升序排列，默認 `false`（降序） |

## 請求示例

```bash
curl -s -X POST "https://webapi.futunn.com/api/v1.0/quote/option-zero-dte-contract" \
  -H "Authorization: Bearer <AccessToken>" \
  -H "Content-Type: application/json" \
  -d '{"code":"US.SPY","strike_date_timestamp":1795410000,"chain_info":{"strike_date":"1795410000","product_code":"SPY","hp_multiplier":"100000000000","hp_contract_share_size":"100000000000","expiration_type":1,"underlying_stock_id":"202805"}}'
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 末日期權合約列表；無數據時為空數組 |
| `items[].code` | string | 期權合約代碼，如 `US.SPY261123C705000` |
| `items[].name` | string | 期權合約名稱，如 `SPY 261123 705.00C` |
| `items[].option_price` | string | 期權最新價（十進制數字字符串） |
| `items[].change_rate` | number | 漲跌幅，百分數；無數據時省略 |
| `items[].volume` | string | 成交量（張，十進制數字字符串） |
| `items[].open_interest` | string | 持倉量（張，十進制數字字符串） |
| `items[].iv` | number | 隱含波動率（IV），百分數 |
| `items[].delta` | number | Delta 希臘字母值；無數據時省略 |
| `items[].gamma` | number | Gamma 希臘字母值；無數據時省略 |
| `items[].vega` | number | Vega 希臘字母值；無數據時省略 |
| `items[].theta` | number | Theta 希臘字母值；無數據時省略 |
| `items[].rho` | number | Rho 希臘字母值；無數據時省略 |
| `items[].buy_break_even_point` | number | 買入盈虧平衡點價格（按標的幣種計價）；無數據時省略 |
| `items[].buy_to_bep` | number | 買入距盈虧平衡點漲跌幅百分數 × `100`（實際百分數 = 返回值 / `100`，如 `214.68763` 表示 `2.1468763%`）；無數據時省略 |
| `items[].buy_profit_probability` | number | 買入盈利概率，百分數（`0~100`）；無數據時省略 |
| `items[].sell_profit_probability` | number | 賣出盈利概率，百分數（`0~100`）；無數據時省略 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "code": "US.SPY261123C705000",
        "name": "SPY 261123 705.00C",
        "option_price": "2.99",
        "change_rate": -80.432,
        "volume": "63956",
        "open_interest": "15",
        "iv": 62.451,
        "delta": 0.26739,
        "gamma": 0.01776,
        "vega": 0.09759,
        "theta": -4.64868,
        "rho": 0.00333,
        "buy_break_even_point": 707.98,
        "buy_to_bep": 214.68763,
        "buy_profit_probability": 7.7408532,
        "sell_profit_probability": 92.2591468
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如 `strike_date_timestamp` 小於 1 或 `code` 格式非 `MARKET.CODE` |
| -7 | invalid_symbol | 傳入的 `code` 不存在 |
| -8 | unsupported | 標的不屬於支持的美股市場 |
| -9 | permission_denied | 未登錄或未開通美股期權實時行情權限 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數等待後再請求 |

## 說明

[末日期權標的篩選](./option-zero-dte-screener) 返回的 `strike_date_timestamp` 為 Unix 微秒，本接口入參 `strike_date_timestamp` 為 Unix 秒，調用前請執行整除 `1000000` 換算。請同時將篩選結果中的 `chain_info` 對象原樣傳回，不要序列化成字符串或修改內部字段。
