---
title: 期貨合約信息
sidebar_position: 4
---

# 期貨合約信息

<Badge type="tip" text="POST" /> `/api/v1.0/quote/future-info`

批量獲取期貨合約的基本靜態屬性（單次最多 400 個），包含交易所、合約規模、報價單位、最小變動價位、交易時段與交割方式等，不含行情報價。無效代碼或非期貨標的會被靜默忽略。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `code_list` | string[] | 請求體 | 是 | 期貨合約代碼列表，格式 `MARKET.CODE`，單次 1~400 個，如 `["HK.HSImain", "US.CLmain"]` |

## 請求示例

```bash
curl -s -X POST "https://webapi.futunn.com/api/v1.0/quote/future-info" \
  -H "Authorization: Bearer <AccessToken>" \
  -H "Content-Type: application/json" \
  -d '{"code_list":["HK.HSImain","US.CLmain"]}'
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `future_info_list` | object[] | 期貨合約靜態信息列表；未識別或非期貨代碼將被忽略，全部未命中時為空數組 |
| `future_info_list[].code` | string | 合約代碼，如 `HK.HSImain` |
| `future_info_list[].name` | string | 合約名稱，如 `HSI Futures (NOV6)`；缺失時可能為 `null` |
| `future_info_list[].owner` | string | 標的指數或外匯代碼（如 `HK.800000`、`US..SPX`、`FX.EURUSD`）或品種名稱（如 `Crude Oil`） |
| `future_info_list[].exchange` | string | 交易所簡稱，如 `HKEX`、`NYMEX`、`CME`、`SGX`、`OSE`；缺失時可能為 `null` |
| `future_info_list[].type` | string | 合約大類，如 `Equity Index`、`Energy`、`Metals`、`Currency`；缺失時可能為 `null` |
| `future_info_list[].size` | number | 合約規模（數值部分），如 `50`、`1000` |
| `future_info_list[].size_unit` | string | 合約規模單位，如 `Index Points×HKD`、`barrels`、`troy ounces`；缺失時可能為 `null` |
| `future_info_list[].price_currency` | string | 報價貨幣代碼，如 `HKD`、`USD`、`JPY`；缺失時可能為 `null` |
| `future_info_list[].price_unit` | string | 報價單位，如 `Index Point`、`Quote*1000 USD` |
| `future_info_list[].min_change` | number | 最小變動價位（數值部分），如 `1`、`0.01`、`0.25` |
| `future_info_list[].min_change_unit` | string | 最小變動價位分數或附加單位（如國債期貨 `"8/256"`）；多數合約為空字符串，缺失時可能為 `null` |
| `future_info_list[].trade_time` | string | 交易時段拼接字符串，`"(T-1)"` 表示前一自然日時間段，如 `(18:00(T-1) - 17:00)` |
| `future_info_list[].time_zone` | string | 交易時段使用的交易所時區簡稱，如 `CCT`（中國標準時間）、`ET`（美東時間）、`SGT`（新加坡時間）、`JST`（日本時間）；缺失時可能為 `null` |
| `future_info_list[].last_trade_time` | integer | 最後交易時間，Unix 毫秒時間戳；主連、當月/下月等連續合約為 `0` |
| `future_info_list[].exchange_format_url` | string | 交易所合約規格頁 URL；缺失時可能為 `null` |
| `future_info_list[].delivery_type` | string | 交割方式，取值見下方說明 |

**`delivery_type` 取值**

| 取值 | 說明 |
| --- | --- |
| `UNKNOWN` | 未知 |
| `PHYSICAL` | 實物交割 |
| `CASH` | 現金交割 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "future_info_list": [
      {
        "code": "HK.HSImain",
        "name": "HSI Futures (NOV6)",
        "owner": "HK.800000",
        "exchange": "HKEX",
        "type": "Equity Index",
        "size": 50,
        "size_unit": "Index Points×HKD",
        "price_currency": "HKD",
        "price_unit": "Index Point",
        "min_change": 1,
        "min_change_unit": "",
        "trade_time": "(09:15 - 12:00), (13:00 - 16:30), (17:00 - 03:00)",
        "time_zone": "CCT",
        "last_trade_time": 0,
        "exchange_format_url": "https://www.hkex.com.hk/Products/Listed-Derivatives/Equity-Index/Hang-Seng-Index-(HSI)/Hang-Seng-Index-Futures?sc_lang=en#&product=HSI",
        "delivery_type": "CASH"
      },
      {
        "code": "US.CLmain",
        "name": "Crude Oil Futures (JAN7)",
        "owner": "Crude Oil",
        "exchange": "NYMEX",
        "type": "Energy",
        "size": 1000,
        "size_unit": "barrels",
        "price_currency": "USD",
        "price_unit": "Quote*1000 USD",
        "min_change": 0.01,
        "min_change_unit": "",
        "trade_time": "(18:00(T-1) - 17:00)",
        "time_zone": "ET",
        "last_trade_time": 0,
        "exchange_format_url": "https://www.cmegroup.com/trading/energy/crude-oil/light-sweet-crude_contract_specifications.html",
        "delivery_type": "PHYSICAL"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 請求體非合法 JSON、`code_list` 缺失、為空、超過 400 項或含非字符串元素 |
| -5 | backend_biz_error / internal_error | 數據查詢或處理異常 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 支持市場包括 `HK`、`US`、`SG`、`JP`，覆蓋主連/連續合約與具體月份合約。
- 無效代碼、未覆蓋市場代碼或正股/指數/期權等非期貨代碼會被靜默忽略（不返回 `skipped` 或 `-7` 錯誤）；調用方可通過返回列表中的 `code` 與入參比對確認命中結果。
