---
title: 十大買賣經紀商
sidebar_position: 13
---

# 十大買賣經紀商

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/top-brokers`

獲取港股標的實時十大淨買入和十大淨賣出經紀商追蹤數據，包含經紀商 ID、淨買賣量、成交均價、總成交量及總成交額。僅支持港股（`HK.*`）正股、ETF 及 REIT 等標的。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 港股代碼，格式 `MARKET.CODE`，最多 32 字節，僅支持港股（如 `HK.00700`） |
| `date` | string | 查詢 | 否 | 查詢交易日，格式 `YYYY-MM-DD`（香港時區）；不傳默認返回最新交易日 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/top-brokers" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `is_real_time` | boolean | 是否為實時數據，本接口固定返回 `true` |
| `data_time` | integer | 數據更新 Unix 毫秒時間戳；無交易數據時省略 |
| `data_time_str` | string | 數據更新時間（香港時區），格式 `YYYY-MM-DD HH:MM:SS`；無交易數據時省略 |
| `sec_volume` | integer | 標的當日總成交量（股）；無交易數據時省略 |
| `sec_turnover` | number | 標的當日總成交額（港元）；無交易數據時省略 |
| `buy_brokers` | object[] | 淨買入前十經紀商列表，按 `net_vol` 降序排列，最多 10 條；無數據時為 `null` |
| `buy_brokers[].buy_sell_type` | integer | 買賣方向，固定為 `1`（淨買入） |
| `buy_brokers[].broker_id` | integer | 經紀商席位 ID；缺失時為 `null` |
| `buy_brokers[].net_vol` | integer | 淨買入股數（正整數） |
| `buy_brokers[].avg_price` | number | 成交均價（港元） |
| `buy_brokers[].total_vol` | string | 該經紀商當日總成交股數（十進制整數字符串）；缺失時為 `null` |
| `buy_brokers[].total_turnover` | number | 該經紀商當日總成交額（港元） |
| `sell_brokers` | object[] | 淨賣出前十經紀商列表，按 `net_vol` 降序排列，最多 10 條；無數據時為 `null` |
| `sell_brokers[].buy_sell_type` | integer | 買賣方向，固定為 `2`（淨賣出） |
| `sell_brokers[].broker_id` | integer | 經紀商席位 ID；缺失時為 `null` |
| `sell_brokers[].net_vol` | integer | 淨賣出股數（正整數） |
| `sell_brokers[].avg_price` | number | 成交均價（港元） |
| `sell_brokers[].total_vol` | string | 該經紀商當日總成交股數（十進制整數字符串）；缺失時為 `null` |
| `sell_brokers[].total_turnover` | number | 該經紀商當日總成交額（港元） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "buy_brokers": [
      {
        "avg_price": 335.621253405,
        "broker_id": 1555,
        "buy_sell_type": 1,
        "net_vol": 230100,
        "total_turnover": 307932500,
        "total_vol": "917500"
      },
      {
        "avg_price": 335.780609652,
        "broker_id": 1224,
        "buy_sell_type": 1,
        "net_vol": 131000,
        "total_turnover": 79311380,
        "total_vol": "236200"
      }
    ],
    "data_time": 1795406401000,
    "data_time_str": "2026-11-23 12:00:01",
    "is_real_time": true,
    "sec_turnover": 6395959548,
    "sec_volume": 19037190,
    "sell_brokers": [
      {
        "avg_price": 336.39862922,
        "broker_id": 1430,
        "buy_sell_type": 2,
        "net_vol": 587600,
        "total_turnover": 201233660,
        "total_vol": "598200"
      },
      {
        "avg_price": 336.431476323,
        "broker_id": 1110,
        "buy_sell_type": 2,
        "net_vol": 307600,
        "total_turnover": 120778900,
        "total_vol": "359000"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式不合法，或 `date` 不符合 `YYYY-MM-DD` 格式 |
| -7 | invalid_symbol | `symbol` 對應的標的不存在 |
| -8 | unsupported | 非港股市場（僅支持 `HK.*`） |
| -5 | backend_biz_error / internal_error | 後端服務或處理異常 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 僅支持港股（`HK.*`）。正股、ETF 與 REIT 等品種返回席位數據；指數等無席位數據的標的或非交易日會返回 `buy_brokers: null`、`sell_brokers: null`，並省略 `data_time`、`sec_volume` 等字段。
- 本接口中 `sell_brokers[].net_vol` 為正整數，且 `total_vol` 為字符串類型；查詢歷史交易日的十大經紀商持股變動請使用 [十大經紀商（歷史）](./top-brokers-history)。
