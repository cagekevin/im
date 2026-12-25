---
title: 指數關聯 ETF
sidebar_position: 10
---

# 指數關聯 ETF

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/index-related-etf`

查詢跟蹤指定指數的 ETF 列表（例如恒生指數 `HK.800000`、納斯達克 100 指數 `US..NDX`），支持遊標分頁。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 指數代碼，格式 `MARKET.CODE`，如 `HK.800000`、`US..NDX`，最長 32 字節 |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 `20`，範圍 `1–100` |
| `page_flag` | string | 查詢 | 否 | 翻頁遊標，首頁不傳或傳空字符串；下一頁回傳上次響應 `pagination.page_flag`，最多 20 字節 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.800000/index-related-etf?page_size=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 跟蹤該指數的 ETF 列表 |
| `items[].code` | string | ETF 代碼，格式 `MARKET.CODE` |
| `items[].name` | string | ETF 名稱 |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `completed` | boolean | 是否已到末頁，`true` 時停止翻頁 |
| `page_flag` | string | 下一頁翻頁遊標；已到末頁時為空字符串 `""` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "code": "HK.03419",
        "name": "GlobalX 恒指备兑"
      },
      {
        "code": "HK.82800",
        "name": "盈富基金-R"
      }
    ]
  },
  "pagination": {
    "completed": false,
    "page_flag": "2"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式非法，或 `page_size` / `page_flag` 不合法 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | 標的代碼不存在 |
| -10 | no_data | 該標的沒有關聯的跟蹤 ETF（如非指數標的或暫無關聯 ETF） |
| -11 | rate_limited | 請求頻率超出限制 |
