---
title: 個股關聯 ETF
sidebar_position: 11
---

# 個股關聯 ETF

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/related-etf`

按正股代碼反查持有該股票作為成分股的 ETF 列表及該股在各 ETF 中的持倉佔比，支持遊標分頁。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 正股代碼，格式 `MARKET.CODE`，如 `US.NVDA`、`US.AAPL`、`HK.00700`，最長 32 字節 |
| `page_size` | integer | 查詢 | 否 | 每頁返回 ETF 數量，默認 `20`，範圍 `1–100` |
| `page_flag` | string | 查詢 | 否 | 翻頁遊標，首頁不傳或傳空字符串；下一頁回傳上次響應 `pagination.page_flag`，最多 20 字節 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.NVDA/related-etf?page_size=20" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 持有該正股的 ETF 列表 |
| `items[].code` | string | ETF 代碼，格式 `MARKET.CODE` |
| `items[].name` | string | ETF 名稱 |
| `items[].weight_pct` | number | 該正股在對應 ETF 中的持倉佔比（百分數，如 `83.18` 表示 `83.18%`） |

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
        "code": "US.XVNV",
        "name": "FT Vest NVDA & Target Income ETF",
        "weight_pct": 83.18
      },
      {
        "code": "US.NVDX",
        "name": "2倍做多NVDA ETF-T-Rex",
        "weight_pct": 68.74
      }
    ]
  },
  "pagination": {
    "completed": false,
    "page_flag": "20"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式非法，或 `page_size` / `page_flag` 不合法 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | 標的代碼不存在 |
| -10 | no_data | 該標的沒有關聯持有它的 ETF（如指數等非正股標的） |
| -11 | rate_limited | 請求頻率超出限制 |
