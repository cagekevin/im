---
title: CME FedWatch 點陣圖
sidebar_position: 1
---

# CME FedWatch 點陣圖

<Badge type="info" text="GET" /> `/api/v1.0/quote/macro/fed-watch/dot-plot`

獲取 CME FedWatch 點陣圖（各年末目標利率投票分佈）。無需請求參數；利率字段均為百分數（如 `4.125` 表示 `4.125%`）。點陣圖外的 FOMC 會議目標利率概率請見[FedWatch 目標利率概率](./macro-fed-watch-target-rate)。

## 請求參數

無參數。

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/macro/fed-watch/dot-plot" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

`data` 為對象數組，無數據時返回 `[]`。以下為數組元素字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `[].year` | integer | 預測對應的年份 |
| `[].rate` | number | 該檔預期目標利率，百分數（如 `4.125` 表示 `4.125%`） |
| `[].vote_count` | integer | 該檔位的投票人數，缺失時為 `0` |
| `[].is_median` | boolean | 是否為該年的中位數利率檔位 |
| `[].median_rate` | number | 該年的中位數利率，百分數；無中位數時為 `0` |
| `[].current_rate` | number | 當前聯邦基金利率，百分數 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": [
    {
      "current_rate": 3.88,
      "is_median": false,
      "median_rate": 4.125,
      "rate": 3.875,
      "vote_count": 2,
      "year": 2026
    },
    {
      "current_rate": 3.88,
      "is_median": true,
      "median_rate": 4.125,
      "rate": 4.125,
      "vote_count": 12,
      "year": 2026
    }
  ]
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -5 | backend_biz_error | 數據服務返回異常 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | quota_unavailable | 限頻服務暫不可用 |
