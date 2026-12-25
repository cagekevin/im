---
title: 宏觀指標摘要
sidebar_position: 8
---

# 宏觀指標摘要

<Badge type="info" text="GET" /> `/api/v1.0/quote/macro/indicator-summary`

獲取單個宏觀指標的最新公佈值、前值、預測值、單位、數據日期、公佈時間及預測展示標誌。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `indicator_id` | integer | 查詢 | 是 | 宏觀指標 ID（最小為 `1`），可從[宏觀指標列表](./macro-indicators)獲取 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/macro/indicator-summary?indicator_id=1003000002" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段；當指標暫無摘要記錄時，`data` 返回空對象 `{}` 並省略全部字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `indicator_id` | integer | 宏觀指標 ID；無摘要記錄時省略 |
| `data_time` | integer | 數據日期，Unix 微秒時間戳（未設置時為 `0`）；無摘要記錄時省略 |
| `release_time` | integer | 公佈時間，Unix 微秒時間戳（未設置時為 `0`）；無摘要記錄時省略 |
| `value` | string | 最新公佈值（十進制數字字符串）；缺失時為 `null`，實際為零時為 `"0"`；`unit_type=PERCENT` 時以小數表示，如 `"0.0374"` 表示 `3.74%` |
| `previous_value` | string | 前值（十進制數字字符串）；缺失時為 `null`，實際為零時為 `"0"` |
| `predict_value` | string | 預測值（十進制數字字符串）；無預測數據或 `show_estimate=false` 時為 `null` |
| `unit_type` | string | 單位：`PERCENT`（小數比例）、`VALUE`（絕對數值）、`INDEX`（指數點位）、`UNKNOWN`（未知）；見[命名詞典](../naming-dictionary#unit-type) |
| `show_estimate` | boolean | 是否展示預測值；無摘要記錄時省略 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "data_time": 1788235200000000,
    "indicator_id": 1003000002,
    "predict_value": "0.036",
    "previous_value": "0.034",
    "release_time": 1791981000000000,
    "show_estimate": true,
    "unit_type": "PERCENT",
    "value": "0.0374"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如 `indicator_id` 小於 `1` |
| -5 | backend_biz_error | 數據服務返回異常 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | quota_unavailable | 限頻服務暫不可用 |
