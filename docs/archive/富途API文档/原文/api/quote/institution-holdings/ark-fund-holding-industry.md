---
title: ARK 持倉行業分佈
sidebar_position: 13
---

# ARK 持倉行業分佈

<Badge type="info" text="GET" /> `/api/v1.0/quote/ark-fund-holding-industry`

獲取 ARK 基金持倉的行業分佈，按行業佔比降序返回行業 ID、英文行業名稱與佔比（百分數），以及美東披露時間與日期。不傳 `fund` 時返回全部 ARK 基金合計。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `fund` | string | 查詢 | 否 | 過濾單隻 ARK ETF 代碼，格式 `MARKET.CODE`（如 `US.ARKK`），最長 32 字符；不傳或為空時返回全部 ARK 基金合計 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/ark-fund-holding-industry?fund=US.ARKK" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 行業分佈列表（按 `weight` 降序）；無數據時為空數組 |
| `items[].industry_id` | integer | 行業 ID |
| `items[].name` | string | 行業名稱（英文） |
| `items[].weight` | number | 行業持倉佔比，百分數（如 `21.17` 表示 `21.17%`） |
| `update_time` | integer | 數據披露時間，Unix 微秒時間戳（對應美東零點） |
| `update_date` | string | 數據披露日期，格式 `YYYY-MM-DD`（美東時區） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "industry_id": 12,
        "name": "Medical Biology",
        "weight": 21.17
      },
      {
        "industry_id": 25,
        "name": "Defense",
        "weight": 15.35
      }
    ],
    "update_time": 1795150800000000,
    "update_date": "2026-11-20"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數不合法，例如 `fund` 不是 `MARKET.CODE` 格式 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | `fund` 標的代碼不存在 |
| -11 | rate_limited | 請求頻率超出限制，按 `Retry-After` 秒數等待後再請求 |
