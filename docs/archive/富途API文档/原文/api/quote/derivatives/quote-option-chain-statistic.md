---
title: 期權鏈統計
sidebar_position: 13
---

# 期權鏈統計

<Badge type="info" text="GET" /> `/api/v1.0/quote/{code}/option-chain-statistic`

獲取指定標的各到期日期權鏈的隱含波動率（IV）、期望波動幅度（Expected Move，按標的幣種計價）及 Call/Put 成交量彙總，同時返回標的整體 IV 與 HV（百分數）。支持 `HK`、`US`、`JP` 市場，指數標的需傳 `index_option_type`，普通正股不傳；需登錄且具備對應市場實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `code` | string | 路徑 | 是 | 期權標的代碼，格式為 `MARKET.CODE`，如 `US.AAPL`、`US.TSLA`、`HK.00700`，最長 64 字節 |
| `index_option_type` | integer | 查詢 | 否 | 指數期權類型編號，僅指數標的需要，普通正股不傳；最小值為 0 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.AAPL/option-chain-statistic" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `underlying_iv` | number | 標的整體隱含波動率，百分數（如 `34.556` 表示 `34.556%`）；無數據時省略 |
| `underlying_hv` | number | 標的整體歷史波動率，百分數；無數據時省略 |
| `items` | object[] | 各到期日期權鏈統計列表；無數據時為空數組 |
| `items[].strike_date` | string | 到期日，格式 `YYYY-MM-DD`（按標的市場時區） |
| `items[].strike_timestamp` | integer | 到期日時間戳，Unix 秒 |
| `items[].product_code` | string | 期權鏈品種代碼，如 `AAPL`、`TCH`；無數據時為 `null` |
| `items[].iv` | number | 該到期日隱含波動率，百分數；無數據時省略 |
| `items[].expected_move` | number | 該到期日期望波動幅度（Expected Move，按標的幣種計價）；無數據時省略 |
| `items[].call_volume` | string | 該到期日 Call 總成交量（張，十進制數字字符串）；無數據時省略 |
| `items[].put_volume` | string | 該到期日 Put 總成交量（張，十進制數字字符串）；無數據時省略 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "underlying_iv": 34.556,
    "underlying_hv": 26.972,
    "items": [
      {
        "strike_date": "2026-12-18",
        "strike_timestamp": 1797570000,
        "product_code": "AAPL",
        "iv": 35.233,
        "expected_move": 21.015,
        "call_volume": "54397",
        "put_volume": "99229"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如 `code` 格式錯誤或 `index_option_type` 小於 0 |
| -7 | invalid_symbol | 傳入的 `code` 不存在 |
| -8 | unsupported | 標的不屬於 `HK` / `US` / `JP` 市場 |
| -9 | permission_denied | 未登錄或未開通對應市場實時行情權限 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數等待後再請求 |
