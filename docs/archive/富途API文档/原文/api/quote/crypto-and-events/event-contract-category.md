---
title: 事件合約分類
sidebar_position: 10
---

# 事件合約分類

<Badge type="info" text="GET" /> `/api/v1.0/quote/event-contract/category`

獲取事件合約一級分類及二級分類/標籤列表。需登錄且具備事件合約實時行情權限，無需預先訂閱。

## 請求參數

無請求參數。

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/event-contract/category" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `categories` | object[] | 一級分類列表；無數據時為空數組 |
| `categories[].category` | string | 一級分類原始值，例如 `Sports`、`Crypto`；缺失時為 `null` |
| `categories[].category_id` | integer | 一級分類數字 ID；其中 `0` 為 Hot 虛擬分類，不用於後續篩選接口 |
| `categories[].category_name` | string | 一級分類英文名稱，例如 `Sports` |
| `categories[].tags` | string[] | 二級分類或標籤原始值列表；無標籤時為空數組 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "categories": [
      {
        "category": "Hot",
        "category_id": 0,
        "category_name": "Hot",
        "tags": []
      },
      {
        "category": "Sports",
        "category_id": 15,
        "category_name": "Sports",
        "tags": [
          "Football",
          "Basketball",
          "Golf"
        ]
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 分類查詢請求參數異常 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -9 | permission_denied | 未登錄，或缺少事件合約實時行情權限 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 返回的 `category_id`（`0` 除外）可用於查詢[事件合約 Series 列表](./event-contract-series-list)與[賽事與主題篩選項](./event-contract-filter-competition)。
