---
title: 機構持倉收益分析
sidebar_position: 8
---

# 機構持倉收益分析

<Badge type="info" text="GET" /> `/api/v1.0/quote/institution/return-rate`

查詢指定機構持倉組合的窗口期歷史累計收益率曲線、最新持倉總市值與持股只數及相對上期變動，支持傳入對比基準標的（如 `US.SPY`、`US.QQQ`）計算同期漲跌幅。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `institution_id` | integer | 查詢 | 是 | 機構 ID，最小值為 `1`，如 `255251`（Berkshire Hathaway） |
| `compare_code` | string | 查詢 | 否 | 對比基準標的代碼，格式 `MARKET.CODE`，最多 32 字節，如 `US.SPY`、`US.QQQ`；不傳或為空時不對比 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/institution/return-rate?institution_id=255251&compare_code=US.SPY" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `total_return_rate` | number | 窗口期累計總收益率，百分數（如 `18.94` 表示 `18.94%`）；機構無收益數據時省略 |
| `market_value` | string | 最新持倉總市值（美元，十進制數字字符串）；機構無收益數據時省略 |
| `market_value_change` | string | 持倉總市值較上一報告期變動（美元，十進制數字字符串）；機構無收益數據時省略 |
| `stock_count` | integer | 最新持股只數；機構無收益數據時省略 |
| `stock_count_change` | integer | 持股只數較上一報告期變動；機構無收益數據時省略 |
| `items` | object[] | 各報告期累計收益率曲線點；無數據時為空數組 |
| `items[].date` | string | 報告期日期，格式 `YYYY-MM-DD`（UTC）；無日期時為空串 |
| `items[].timestamp` | integer | 報告期 Unix 毫秒時間戳 |
| `items[].return_rate` | number | 截至該報告期的累計收益率，百分數（如 `7.39` 表示 `7.39%`） |
| `items[].compare_increase` | number | 對比基準同期累計漲幅，百分數；未傳 `compare_code` 時為 `0` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "compare_increase": 0,
        "date": "2025-09-29",
        "return_rate": 0,
        "timestamp": 1759161600000
      },
      {
        "compare_increase": 2.66,
        "date": "2025-12-30",
        "return_rate": 7.39,
        "timestamp": 1767110400000
      }
    ],
    "market_value": "343455428323.241",
    "market_value_change": "-1320660827.86",
    "stock_count": 36,
    "stock_count_change": 0,
    "total_return_rate": 18.94
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `institution_id` 缺失或小於 1，或 `compare_code` 格式不是 `MARKET.CODE`、長度超過 32 字節 |
| -7 | invalid_symbol | `compare_code` 對應的標的未找到 |
| -5 | backend_biz_error / internal_error | 後端服務或處理異常 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 查詢 ARK 基金收益率曲線請使用 `/api/v1.0/quote/ark-fund-return-rate`。
