---
title: 與該宏觀指標相關的其他指標及最新公佈值
sidebar_position: 7
---

# 與該宏觀指標相關的其他指標及最新公佈值

<Badge type="info" text="GET" /> `/api/v1.0/quote/macro/indicator-related`

獲取與指定宏觀指標關聯的其他宏觀指標 ID 及各自最新公佈值；未配置關聯指標時返回空列表。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `indicator_id` | integer | 查詢 | 是 | 宏觀指標 ID（最小為 `1`），可從[宏觀指標列表](./macro-indicators)獲取 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/macro/indicator-related?indicator_id=1003000009" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 相關宏觀指標列表；無數據時返回 `[]` |
| `items[].indicator_id` | integer | 相關宏觀指標 ID |
| `items[].value` | string | 最新公佈值（十進制數字字符串）；缺失時為 `"0"`；百分比指標以小數表示（如 `"0.0254"` 表示 `2.54%`） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "indicator_id": 1003000011,
        "value": "0.0254"
      },
      {
        "indicator_id": 1003000027,
        "value": "0"
      },
      {
        "indicator_id": 1003000002,
        "value": "0.0374"
      }
    ]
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
