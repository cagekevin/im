---
title: 證券搜索
sidebar_position: 16
---

# 證券搜索

<Badge type="info" text="GET" /> `/api/v1.0/quote/search-quote`

按關鍵詞搜索行情標的（正股、ETF、板塊、指數、期權、期貨等），返回帶市場前綴的標的代碼、多語言名稱、證券類型與證券 ID，單次最多返回 100 條。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `keyword` | string | 查詢 | 是 | 搜索詞，如 `AAPL`、`00700`、`腾讯`，長度 1~200 字節 |
| `page_size` | integer | 查詢 | 否 | 返回條數，默認 10，支持 1~100 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/search-quote?keyword=AAPL&page_size=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 匹配的證券列表；無匹配結果時為空數組 |
| `items[].market` | string | 所屬市場前綴，如 `HK`、`US`、`SH`、`SZ` |
| `items[].code` | string | 帶市場前綴的標的代碼，如 `US.AAPL`、`HK.00700` |
| `items[].name` | string | 標的英文名稱 |
| `items[].sc_name` | string | 標的簡體中文名稱 |
| `items[].tc_name` | string | 標的繁體中文名稱 |
| `items[].sec_type` | string | 證券類型，如 `STOCK`、`ETF`、`PLATE`、`IDX`、`WARRANT`、`DRVT`、`FUTURE`、`BOND`，詳見[命名詞典](../naming-dictionary#stock-type) |
| `items[].stock_id` | integer | 證券數值標識 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "code": "US.AAPL",
        "market": "US",
        "name": "Apple",
        "sc_name": "苹果",
        "sec_type": "STOCK",
        "stock_id": 205189,
        "tc_name": "蘋果"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如缺少 `keyword` 或 `page_size` 超出 1~100 |
| -5 | internal_error / backend_biz_error | 服務端異常或請求超時 |
| -11 | rate_limited | 請求超過限頻策略 |
