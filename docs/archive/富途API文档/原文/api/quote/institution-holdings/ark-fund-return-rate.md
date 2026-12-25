---
title: ARK 持倉累計收益率曲線
sidebar_position: 14
---

# ARK 持倉累計收益率曲線

<Badge type="info" text="GET" /> `/api/v1.0/quote/ark-fund-return-rate`

獲取 ARK 基金持倉最近約 250 個交易日的累計收益率曲線，以及區間累計收益率、最新持倉市值、持股只數與較上一交易日變動。支持傳入 `compare_code`（如 `US.QQQ`）對比標的同期漲幅。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `compare_code` | string | 查詢 | 否 | 對比標的代碼，格式 `MARKET.CODE`（如 `US.QQQ`、`US.SPY`），最長 32 字符；不傳或為空時不作對比 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/ark-fund-return-rate?compare_code=US.QQQ" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 累計收益率曲線數據點列表；無數據時為空數組 |
| `items[].date` | string | 交易日，格式 `YYYY-MM-DD`（按 UTC 轉換） |
| `items[].return_rate` | number | ARK 持倉累計收益率，百分數（如 `1.82` 表示 `1.82%`） |
| `items[].compare_increase` | number | 對比標的同期漲幅，百分數（如 `0.75` 表示 `0.75%`）；未傳 `compare_code` 時為 `0` |
| `total_return_rate` | number | 區間累計收益率，百分數（如 `-2.24` 表示 `-2.24%`） |
| `market_value` | string | 最新持倉市值，單位美元，十進制數字字符串 |
| `stock_count` | integer | 最新持倉股票數量 |
| `market_value_change` | string | 持倉市值較上一交易日變動，單位美元，十進制數字字符串 |
| `stock_count_change` | integer | 持股只數較上一交易日變動 |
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
        "date": "2025-11-20",
        "return_rate": 0,
        "compare_increase": 0
      },
      {
        "date": "2025-11-21",
        "return_rate": 1.82,
        "compare_increase": 0.75
      }
    ],
    "total_return_rate": -2.24,
    "market_value": "25252197954.26",
    "stock_count": 186,
    "market_value_change": "4852569290.45",
    "stock_count_change": -1,
    "update_time": 1795150800000000,
    "update_date": "2026-11-20"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數不合法，例如 `compare_code` 不是 `MARKET.CODE` 格式 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | `compare_code` 標的代碼不存在 |
| -11 | rate_limited | 請求頻率超出限制，按 `Retry-After` 秒數等待後再請求 |
