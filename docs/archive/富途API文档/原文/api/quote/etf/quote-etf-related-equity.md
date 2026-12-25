---
title: 單股 ETF 關聯正股
sidebar_position: 7
---

# 單股 ETF 關聯正股

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/etf-related-equity`

查詢單股追蹤（槓桿、反向或期權收益）ETF 所掛鉤的唯一底層正股標的代碼與名稱。普通指數 ETF 或非單股 ETF 將返回 `-10 no_data`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 單股 ETF 代碼，格式 `MARKET.CODE`，如 `US.CONL`、`US.TSLL`，最長 32 字節 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.CONL/etf-related-equity" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `related_code` | string | 關聯底層正股代碼，格式 `MARKET.CODE` |
| `related_name` | string | 關聯底層正股名稱 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "related_code": "US.COIN",
    "related_name": "Coinbase"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 缺失或格式非法 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | 標的代碼不存在 |
| -10 | no_data | 該標的沒有關聯底層正股（如非單股 ETF 或正股本身） |
| -11 | rate_limited | 請求頻率超出限制 |
