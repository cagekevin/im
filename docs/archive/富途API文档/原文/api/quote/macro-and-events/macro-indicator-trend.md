---
title: 宏觀指標趨勢點
sidebar_position: 9
---

# 宏觀指標趨勢點

<Badge type="info" text="GET" /> `/api/v1.0/quote/macro/indicator-trend`

批量獲取多個宏觀指標的歷史趨勢點序列，用於繪製火花圖與對比走勢圖。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `indicator_ids` | string | 查詢 | 是 | 宏觀指標 ID，多個 ID 以英文逗號分隔（如 `1003000092,1003000109`），單次最多 50 個；包含非數字項或超過 50 個將返回 `-5` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/macro/indicator-trend?indicator_ids=1003000092,1003000109" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 趨勢數據點列表，按指標展開；無數據時返回 `[]` |
| `items[].indicator_id` | integer | 宏觀指標 ID |
| `items[].data_time` | integer | 數據日期，Unix 微秒時間戳 |
| `items[].value` | string | 公佈值（十進制數字字符串）；缺失時為 `"0"`；百分比指標以小數表示（如 `"0.6957"` 表示 `69.57%`） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "data_time": 1790784000000000,
        "indicator_id": 1003000092,
        "value": "0.6957"
      },
      {
        "data_time": 1788192000000000,
        "indicator_id": 1003000092,
        "value": "0.766"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 缺少必填參數 `indicator_ids` 或為空串 |
| -5 | backend_biz_error | 數據服務返回異常，例如 `indicator_ids` 數量超過 50 個 |
| -5 | internal_error | 請求解析失敗，例如 `indicator_ids` 中包含非正整數項 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | quota_unavailable | 限頻服務暫不可用 |
