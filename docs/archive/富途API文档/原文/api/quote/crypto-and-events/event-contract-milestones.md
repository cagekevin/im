---
title: 事件合約里程碑列表
sidebar_position: 17
---

# 事件合約里程碑列表

<Badge type="info" text="GET" /> `/api/v1.0/quote/event-contract/milestones`

獲取當前上架的事件合約里程碑，支持按分類、賽事和關聯事件組合篩選及遊標分頁。需登錄且具備事件合約實時行情權限，無需預先訂閱。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `category` | string | 查詢 | 否 | 一級分類原始值、英文名稱或數字 ID，最多 64 個字符；不傳返回全部分類 |
| `competition` | string | 查詢 | 否 | 里程碑賽事原值（對應返回字段 `competition`），例如 `NFL`，忽略大小寫，最多 128 個字符 |
| `related_event` | string | 查詢 | 否 | 關聯事件代碼，格式為 `KS.<CODE>.EVENT`，最多 128 個字符；不傳返回全部事件的里程碑 |
| `page_flag` | string | 查詢 | 否 | 分頁遊標，最多 20 個字符；首頁不傳或傳空字符串，翻頁時原樣回傳上一頁返回的 `pagination.page_flag` |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認及最大均為 `200`，範圍 1~200 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/event-contract/milestones?category=Sports&competition=NFL&page_size=20" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `milestones` | object[] | 里程碑列表；無匹配項時為空數組 |
| `milestones[].milestone_code` | string | 里程碑 KS 標的代碼，格式 `KS.<UUID>.MILESTONE` |
| `milestones[].title` | string | 里程碑英文標題 |
| `milestones[].category_id` | integer | 所屬一級分類數字 ID |
| `milestones[].competition` | string | 里程碑賽事原值（如 `NFL`）；未設置時為空字符串 |
| `milestones[].type` | integer | 里程碑類型枚舉值，詳見下方 `type` 取值 |
| `milestones[].start_date` | string | 里程碑開始時間，UTC ISO8601 格式；未設置時省略 |
| `milestones[].end_date` | string | 里程碑結束時間，UTC ISO8601 格式；未設置時省略 |
| `milestones[].primary_event_code` | string | 主事件 KS 代碼；無主事件時省略 |
| `milestones[].related_events` | string[] | 有效且已上架的關聯事件 KS 代碼列表；無關聯事件時為空數組 |
| `milestones[].notification_message` | string | 英文通知文案；無文案時省略 |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `pagination.page_flag` | string | 下一頁遊標；`completed` 為 `false` 時回傳至下一次請求的 `page_flag`，末頁為空字符串 |
| `pagination.completed` | boolean | 是否已到達末頁；僅當為 `true` 時停止翻頁 |
| `pagination.total` | integer | 篩選後的里程碑總數 |

**`type` 取值（里程碑類型）**

| 取值 | 說明 |
| --- | --- |
| `0` | 未知或暫未適配類型（Unknown） |
| `1` | 美式足球比賽（Football game） |
| `2` | 籃球比賽（Basketball game） |
| `3` | 足球多回合錦標賽（Soccer tournament multi-leg） |
| `4` | 棒球錦標賽（Baseball tournament） |
| `5` | 棒球比賽（Baseball game） |
| `6` | 高爾夫錦標賽（Golf tournament） |
| `7` | 冰球錦標賽（Hockey tournament） |
| `8` | 網球單打錦標賽（Tennis tournament singles） |
| `9` | 電子競技比賽（Esports match） |
| `10` | 網球雙打錦標賽（Tennis tournament doubles） |

## 響應示例

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "milestones": [
      {
        "category_id": 15,
        "competition": "NFL",
        "end_date": "2026-11-20T05:09:53Z",
        "milestone_code": "KS.459afd5f-72da-4451-987e-0718aa6f20b6.MILESTONE",
        "notification_message": "The game is about to begin!",
        "primary_event_code": "KS.KXNFLGAME-26NOV19INDHOU.EVENT",
        "related_events": [
          "KS.KXNFLGAME-26NOV19INDHOU.EVENT",
          "KS.KXNFLSPREAD-26NOV19INDHOU.EVENT",
          "KS.KXNFLTOTAL-26NOV19INDHOU.EVENT"
        ],
        "start_date": "2026-11-20T01:15:00Z",
        "title": "IND Colts at HOU Texans",
        "type": 1
      }
    ]
  },
  "pagination": {
    "completed": false,
    "page_flag": "20",
    "total": 29
  }
}
```

## 錯誤碼

| code | 說明 |
| --- | --- |
| -3 | `category` 未知、`related_event` 格式不符合 `KS.<CODE>.EVENT`、`page_size` 超出 1~200 或 `page_flag` 無效 |
| -5 | 服務調用異常或內部處理失敗 |
| -9 | 未登錄，或缺少事件合約實時行情權限 |
| -11 | 請求頻率超出限制 |

## 說明

- 本接口使用 `code` / `message` 響應信封：成功時 `code=0`、`message="success"`；失敗時返回負數 `code`、`message` 與 `trace_id`（無 `error` 對象）。
- 結果保留當前上架且結束時間距今不超過 3 天的里程碑，按 `start_date` 升序、`milestone_code` 升序排列；無匹配項時仍返回 `code=0` 及空列表 `milestones: []`。
- 可將返回的 `milestone_code` 傳入[事件合約里程碑詳情](./event-contract-milestone)或[事件合約列表](./event-contract-contracts)進一步查詢。
