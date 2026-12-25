---
title: 事件列表
sidebar_position: 12
---

# 事件列表

<Badge type="info" text="GET" /> `/api/v1.0/quote/event-contract/events`

查詢指定 Series 下的事件列表，支持通過 `page_flag` 與 `page_size` 分頁。需登錄且具備事件合約實時行情權限，無需預先訂閱。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `series` | string | 查詢 | 是 | Series 標的代碼，格式為 `KS.<CODE>.SERIES`，例如 `KS.KXNBA.SERIES`，最多 128 個字符 |
| `page_flag` | string | 查詢 | 否 | 分頁遊標，最多 64 個字符；首頁不傳或傳空字符串，翻頁時原樣回傳上一頁返回的 `pagination.page_flag` |
| `page_size` | integer | 查詢 | 否 | 每頁返回事件數量，默認 `100`，範圍 1~1000 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/event-contract/events?series=KS.KXNBA.SERIES&page_size=5" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `events` | object[] | 事件列表；無數據時為空數組 |
| `events[].event_code` | string | 事件標的代碼，例如 `KS.KXNBA-27.EVENT` |
| `events[].event_name` | string | 事件英文名稱 |
| `events[].icon_url` | string | 事件圖標 URL；無圖標時省略 |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `pagination.page_flag` | string | 下一頁遊標；`completed` 為 `false` 時回傳至下一次請求的 `page_flag`，末頁為空字符串 |
| `pagination.completed` | boolean | 是否已到達末頁；僅當為 `true` 時停止翻頁 |
| `pagination.total` | integer | 符合條件的事件總數 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "events": [
      {
        "event_code": "KS.KXNBA-27.EVENT",
        "event_name": "2027 Pro Basketball Champion",
        "icon_url": "https://foss-quote-hk.futustatic.com/100002/prod/event_contract/event/image_url/KXNBA-27.webp?t=1793056824"
      }
    ]
  },
  "pagination": {
    "completed": true,
    "page_flag": "",
    "total": 1
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 缺少必填參數、`series` 格式非法、`page_size` 超出 1~1000 或 `page_flag` 無效 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | `series` 標的代碼不存在 |
| -8 | unsupported | 不支持的市場前綴 |
| -9 | permission_denied | 未登錄，或缺少事件合約實時行情權限 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- `series` 須使用 `KS.<CODE>.SERIES` 格式代碼，可通過[事件合約 Series 列表](./event-contract-series-list)獲取。
- 翻頁時保持 `series` 不變，將 `pagination.page_flag` 原樣回傳至 `page_flag`，直到 `pagination.completed` 為 `true` 時停止。
