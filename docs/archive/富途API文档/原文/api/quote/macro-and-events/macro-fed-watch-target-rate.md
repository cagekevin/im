---
title: FedWatch 目標利率概率
sidebar_position: 2
---

# FedWatch 目標利率概率

<Badge type="info" text="GET" /> `/api/v1.0/quote/macro/fed-watch/target-rate`

獲取 CME FedWatch 各次 FOMC 會議的目標利率區間概率。無需請求參數；`probability` 為百分數（如 `93.2` 表示 `93.2%`）。點陣圖投票分佈請見 [CME FedWatch 點陣圖](./macro-fed-watch-dot-plot)。

## 請求參數

無參數。

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/macro/fed-watch/target-rate" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

`data` 為對象數組，無數據時返回 `[]`。以下為數組元素字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `[].meeting_date` | string | FOMC 會議日期，格式 `yyyy-MM-dd`（UTC）；缺失時為空串 |
| `[].target_range` | string | 目標利率區間，如 `3.75-4.00%`；缺失時為空串 |
| `[].probability` | number | 市場預期概率，百分數（如 `93.2` 表示 `93.2%`）；缺失時為 `0` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": [
    {
      "meeting_date": "2026-12-09",
      "probability": 6.8,
      "target_range": "3.75-4.00%"
    },
    {
      "meeting_date": "2026-12-09",
      "probability": 93.2,
      "target_range": "4.00-4.25%"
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
