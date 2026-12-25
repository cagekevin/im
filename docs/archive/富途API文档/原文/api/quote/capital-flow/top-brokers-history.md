---
title: 十大經紀商（歷史）
sidebar_position: 14
---

# 十大經紀商（歷史）

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/top-brokers-history`

獲取港股在指定歷史交易日（按距當前交易日天數 `days_before` 指定）的十大淨買入和十大淨賣出經紀商持股變動，每組最多 10 條。僅支持港股（`HK.*`）正股、ETF 及 REIT 等標的。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 港股代碼，格式 `MARKET.CODE`，最多 32 字節，僅支持港股（如 `HK.00700`） |
| `days_before` | integer | 查詢 | 是 | 距當前交易日的天數，範圍 1~365，如 `1` 表示前 1 個交易日 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/top-brokers-history?days_before=1" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `is_real_time` | boolean | 是否為實時數據，本接口固定返回 `false` |
| `data_time` | integer | 對應歷史交易日 0 點 Unix 毫秒時間戳（香港時區）；無數據時省略 |
| `data_time_str` | string | 對應歷史交易日時間（香港時區），格式 `YYYY-MM-DD HH:MM:SS`；無數據時省略 |
| `buy_brokers` | object[] | 淨買入前十經紀商列表，按 `net_vol` 降序排列，最多 10 條；無數據時為 `null` |
| `buy_brokers[].buy_sell_type` | integer | 買賣方向，固定為 `1`（淨買入） |
| `buy_brokers[].broker_name` | string | 經紀商名稱；缺失時為 `null` |
| `buy_brokers[].broker_code` | string | CCASS 經紀商代碼，如 `A00004`、`C00019`；缺失時為 `null` |
| `buy_brokers[].net_vol` | integer | 淨買入股數（正整數） |
| `buy_brokers[].hold_ratio` | number | 經紀商當日持股佔比，百分數（如 `5.22` 表示 `5.22%`） |
| `sell_brokers` | object[] | 淨賣出前十經紀商列表，最多 10 條；無數據時為 `null` |
| `sell_brokers[].buy_sell_type` | integer | 買賣方向，固定為 `2`（淨賣出） |
| `sell_brokers[].broker_name` | string | 經紀商名稱；缺失時為 `null` |
| `sell_brokers[].broker_code` | string | CCASS 經紀商代碼，如 `C00039`、`B01274`；缺失時為 `null` |
| `sell_brokers[].net_vol` | integer | 淨賣出股數（負整數） |
| `sell_brokers[].hold_ratio` | number | 經紀商當日持股佔比，百分數 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "buy_brokers": [
      {
        "broker_code": "A00004",
        "broker_name": "(SZ)-HK Stock Connect",
        "buy_sell_type": 1,
        "hold_ratio": 5.22,
        "net_vol": 1698004
      },
      {
        "broker_code": "B01224",
        "broker_name": "Merrill Lynch Far East",
        "buy_sell_type": 1,
        "hold_ratio": 0.15,
        "net_vol": 896375
      }
    ],
    "data_time": 1795104000000,
    "data_time_str": "2026-11-20 00:00:00",
    "is_real_time": false,
    "sell_brokers": [
      {
        "broker_code": "C00039",
        "broker_name": "STANDARD CHARTERED BANK",
        "buy_sell_type": 2,
        "hold_ratio": 3.89,
        "net_vol": -2730273
      },
      {
        "broker_code": "C00093",
        "broker_name": "BNP PARIBAS",
        "buy_sell_type": 2,
        "hold_ratio": 0.99,
        "net_vol": -1526569
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式不合法，或 `days_before` 缺失、超出 1~365 範圍 |
| -7 | invalid_symbol | `symbol` 對應的標的不存在 |
| -8 | unsupported | 非港股市場（僅支持 `HK.*`） |
| -5 | backend_biz_error / internal_error | 後端服務或處理異常 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 僅支持港股（`HK.*`）；指數等無 CCASS 持股數據的標的會返回 `buy_brokers: null`、`sell_brokers: null`，並省略 `data_time` 和 `data_time_str`。
- 本接口中 `sell_brokers[].net_vol` 為負整數，且不返回成交均價或成交額；實時席位追蹤請使用 [十大買賣經紀商](./top-brokers)。
