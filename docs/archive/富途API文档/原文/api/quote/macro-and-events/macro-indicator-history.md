---
title: 單個宏觀指標的歷史公佈值
sidebar_position: 5
---

# 單個宏觀指標的歷史公佈值

<Badge type="info" text="GET" /> `/api/v1.0/quote/macro/indicator-history`

獲取單個宏觀指標的歷史公佈記錄（按數據日期降序），包含實際公佈值、預測值、前值與單位類型。`indicator_id` 可從[宏觀指標列表](./macro-indicators)獲取。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `indicator_id` | integer | 查詢 | 是 | 宏觀指標 ID（最小為 `1`），來自[宏觀指標列表](./macro-indicators) |
| `time` | string | 查詢 | 否 | 截止日期，格式 `yyyy-MM-dd`，按 UTC `00:00:00` 解析並向前查詢；不傳默認從當前時間往前查詢 |
| `max_count` | integer | 查詢 | 否 | 返回條數上限，默認 `100`，取值範圍 `1` 到 `1000` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/macro/indicator-history?indicator_id=1003000002&max_count=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

`data` 為對象數組，無數據時返回 `[]`。以下為數組元素字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `[].data_time` | string | 數據日期，格式 `yyyy-MM-dd`（北京時間 UTC+8）；未設置時為空串 |
| `[].release_time` | string | 公佈時間，格式 `yyyy-MM-dd HH:mm:ss`（北京時間 UTC+8）；未設置時為空串 |
| `[].value` | string | 公佈值（十進制數字字符串）；缺失時為 `null`，實際為零時為 `"0"`；`unit_type=PERCENT` 時以小數表示，如 `"0.0374"` 表示 `3.74%` |
| `[].predict_value` | string | 預測值（十進制數字字符串）；無預測數據時為 `null` |
| `[].previous_value` | string | 前值（十進制數字字符串）；缺失時為 `null`，實際為零時為 `"0"` |
| `[].unit_type` | string | 單位類型，與[宏觀指標摘要](./macro-indicator-summary)一致，見下表及[命名詞典](../naming-dictionary#unit-type) |

**`unit_type` 取值**

| 取值 | 說明 |
| --- | --- |
| `PERCENT` | 百分比（數值字段以小數返回，如 `"0.0374"` 表示 `3.74%`） |
| `VALUE` | 絕對數值 |
| `INDEX` | 指數點位 |
| `UNKNOWN` | 未知單位 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": [
    {
      "data_time": "2026-09-01",
      "predict_value": "0.036",
      "previous_value": "0.034",
      "release_time": "2026-10-14 20:30:00",
      "unit_type": "PERCENT",
      "value": "0.0374"
    },
    {
      "data_time": "2026-08-01",
      "predict_value": "0.034",
      "previous_value": "0.0336",
      "release_time": "2026-09-11 20:30:00",
      "unit_type": "PERCENT",
      "value": "0.034"
    }
  ]
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如 `indicator_id` 小於 `1`、`time` 非有效日期或 `max_count` 超出 `1` 到 `1000` |
| -5 | backend_biz_error | 數據服務返回異常 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | quota_unavailable | 限頻服務暫不可用 |
