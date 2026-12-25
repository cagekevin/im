---
title: 評級機構資料
sidebar_position: 46
---

# 評級機構資料

<Badge type="info" text="GET" /> `/api/v1.0/quote/research/institution-info`

按機構 UID 批量查詢評級機構的名稱與 Logo 圖片鏈接。無需實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `uids` | string | 查詢 | 是 | 機構 UID，多個以英文逗號分隔 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/research/institution-info?uids=7890753d-5482-4311-a7af-8d5feed39f3e,f5ec822c-d561-4db3-a09d-a1e71a9a832f" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 評級機構資料列表；未匹配到有效 UID 時為空數組 `[]` |
| `items[].institution_uid` | string | 機構唯一 UID |
| `items[].institution_name` | string | 機構名稱 |
| `items[].picture_url` | string | 機構 Logo 圖片 URL；無圖片時返回空串 `""` 或 `null` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "institution_name": "BofA Securities",
        "institution_uid": "7890753d-5482-4311-a7af-8d5feed39f3e",
        "picture_url": "https://foss1.futunn.com/tip_rank_analysts_data_sync/prod/institution/7890753d-5482-4311-a7af-8d5feed39f3e.jpg"
      },
      {
        "institution_name": "J.P. Morgan",
        "institution_uid": "f5ec822c-d561-4db3-a09d-a1e71a9a832f",
        "picture_url": "https://foss1.futunn.com/tip_rank_analysts_data_sync/prod/institution/f5ec822c-d561-4db3-a09d-a1e71a9a832f.jpeg"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 必填參數 `uids` 缺失或為空 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 傳入多個 `uids` 時，未查到的 UID 會被忽略，僅返回匹配到的機構記錄，且返回順序不保證與請求順序一致。
