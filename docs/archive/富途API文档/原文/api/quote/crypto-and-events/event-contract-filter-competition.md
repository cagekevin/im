---
title: 賽事與主題篩選項
sidebar_position: 13
---

# 賽事與主題篩選項

<Badge type="info" text="GET" /> `/api/v1.0/quote/event-contract/filter-competition`

獲取指定一級分類下按二級分類分組的賽事與主題篩選項及關聯事件數量。需登錄且具備事件合約實時行情權限，無需預先訂閱。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `category_id` | integer | 查詢 | 是 | 一級分類數字 ID，最小值為 `1`，可從[事件合約分類](./event-contract-category)獲取（不含 `0`） |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/event-contract/filter-competition?category_id=15" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `tag_filters` | object[] | 按二級分類分組的篩選項列表；無數據時為空數組 |
| `tag_filters[].tag` | string | 二級分類原始 tag，例如 `Football` |
| `tag_filters[].tag_name` | string | 二級分類英文名稱，例如 `Football` |
| `tag_filters[].event_count` | integer | 相關事件數量 |
| `tag_filters[].competitions` | string[] | 該二級分類下的賽事原始值列表，例如 `["Pro Football", "NCAA Football"]`；僅含主題篩選而無賽事列表時省略 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "tag_filters": [
      {
        "competitions": [
          "Pro Football",
          "NCAA Football",
          "UFL"
        ],
        "event_count": 701,
        "tag": "Football",
        "tag_name": "Football"
      },
      {
        "competitions": [
          "College Basketball (M)",
          "Pro Basketball (M)",
          "College Basketball (W)"
        ],
        "event_count": 910,
        "tag": "Basketball",
        "tag_name": "Basketball"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 缺少 `category_id`、`category_id` 小於 `1` 或分類請求異常 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -9 | permission_denied | 未登錄，或缺少事件合約實時行情權限 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 當某個一級分類僅按主題分組（如 `category_id=1` 選舉分類）而不含具體賽事時，`tag_filters[].competitions` 會省略。
- 返回的賽事原始值可用於[可組合事件合約](./valid-combo-list)的 `competition` 篩選參數。
