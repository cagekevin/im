---
title: 事件合約里程碑詳情
sidebar_position: 14
---

# 事件合約里程碑詳情

<Badge type="info" text="GET" /> `/api/v1.0/quote/event-contract/milestone`

獲取單個事件合約里程碑的詳情，包括主事件代碼、開始/結束時間與里程碑類型。需登錄且具備事件合約實時行情權限，無需預先訂閱。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `milestone` | string | 查詢 | 是 | 里程碑標的代碼，格式為 `KS.<UUID>.MILESTONE`，例如 `KS.6154d877-19d4-4c3e-aac1-ec0a1c9d7513.MILESTONE`，最多 128 個字符 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/event-contract/milestone?milestone=KS.6154d877-19d4-4c3e-aac1-ec0a1c9d7513.MILESTONE" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `start_date` | string | 里程碑開始時間，UTC ISO8601 格式（如 `2026-06-09T00:08:31Z`）；未設置時省略 |
| `end_date` | string | 里程碑結束時間，UTC ISO8601 格式（如 `2026-11-20T05:09:53Z`）；未設置時省略 |
| `milestone_type` | integer | 里程碑類型枚舉值，詳見下方 `milestone_type` 取值 |
| `main_event_code` | string | 里程碑主事件 KS 代碼，例如 `KS.KXITFMATCH-26JUN08AUXPEC.EVENT`；無主事件或未收錄時省略 |

**`milestone_type` 取值（里程碑類型）**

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
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "main_event_code": "KS.KXITFMATCH-26JUN08AUXPEC.EVENT",
    "milestone_type": 8,
    "start_date": "2026-06-09T00:08:31Z"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 缺少 `milestone` 或格式不符合 `KS.<UUID>.MILESTONE` |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | `milestone` 標的代碼不存在 |
| -9 | permission_denied | 未登錄，或缺少事件合約實時行情權限 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 請先通過[事件合約里程碑列表](./event-contract-milestones)獲取有效的 `KS.<UUID>.MILESTONE` 代碼；不可將 `.EVENT` 事件代碼直接作為 `milestone` 傳入。
- `start_date`、`end_date` 和 `main_event_code` 在未設置或無對應記錄時會省略。
