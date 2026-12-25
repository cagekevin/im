---
title: 宏觀欄目頁焦點數據
sidebar_position: 3
---

# 宏觀欄目頁焦點數據

<Badge type="info" text="GET" /> `/api/v1.0/quote/macro/focus`

獲取指定國家或地區的宏觀欄目頁焦點指標及熱門指標 ID 列表，支持 `HK`、`US`、`JP`、`SG`、`AU`、`CA`、`MY`、`CN`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `region` | string | 查詢 | 是 | 國家或地區代碼：`HK`（香港）、`US`（美國）、`JP`（日本）、`SG`（新加坡）、`AU`（澳大利亞）、`CA`（加拿大）、`MY`（馬來西亞）、`CN`（中國內地） |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/macro/focus?region=HK" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 焦點指標列表，無數據時返回 `[]` |
| `items[].indicator_id` | integer | 焦點位宏觀指標 ID |
| `items[].explain` | string | 焦點指標的簡體中文趨勢說明；無配置時為空串 |
| `items[].popular_indicator_ids` | string[] | 熱門宏觀指標 ID 列表（數字字符串形式），隨每項返回；缺失時為 `null` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "explain": "",
        "indicator_id": 1003000058,
        "popular_indicator_ids": [
          "1003000042",
          "1003000041",
          "1003000036",
          "1003000038"
        ]
      },
      {
        "explain": "",
        "indicator_id": 1003000056,
        "popular_indicator_ids": [
          "1003000042",
          "1003000041",
          "1003000036",
          "1003000038"
        ]
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如 `region` 不在允許範圍內 |
| -5 | backend_biz_error | 數據服務返回異常 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | quota_unavailable | 限頻服務暫不可用 |
