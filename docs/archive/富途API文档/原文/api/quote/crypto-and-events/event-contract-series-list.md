---
title: 事件合約 Series 列表
sidebar_position: 15
---

# 事件合約 Series 列表

<Badge type="info" text="GET" /> `/api/v1.0/quote/event-contract/series`

獲取當前上線的事件合約 Series 列表，支持按一級分類或二級分類篩選。需登錄且具備事件合約實時行情權限，無需預先訂閱。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `category_id` | integer | 查詢 | 否 | 一級分類數字 ID，最小值為 `1`，可從[事件合約分類](./event-contract-category)獲取（不含 `0`）；不傳返回全部 |
| `sub_category_id` | integer | 查詢 | 否 | 二級分類數字 ID，最小值為 `1`；同時傳入時優先級高於 `category_id` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/event-contract/series?category_id=15" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `series` | object[] | Series 列表；無數據時為空數組 |
| `series[].series_code` | string | Series 標的代碼，格式為 `KS.<CODE>.SERIES`，例如 `KS.KXNBA.SERIES` |
| `series[].series_name` | string | Series 英文名稱 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "series": [
      {
        "series_code": "KS.KXNBA.SERIES",
        "series_name": "Pro Basketball Champion"
      },
      {
        "series_code": "KS.KXEPLGAME.SERIES",
        "series_name": "English Premier League Game"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `category_id` 或 `sub_category_id` 小於 `1`，或篩選參數無效 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -9 | permission_denied | 未登錄，或缺少事件合約實時行情權限 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 不傳 `category_id` 和 `sub_category_id` 時返回當前全部已上線的 Series。
- 返回的 `series_code` 可傳入[事件列表](./event-contract-event-list)或[可組合事件合約](./valid-combo-list)。
