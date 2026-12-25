---
title: 事件合約列表
sidebar_position: 11
---

# 事件合約列表

<Badge type="info" text="GET" /> `/api/v1.0/quote/event-contract/contracts`

查詢指定 Event 下的合約列表及推薦合約，支持按里程碑篩選與分頁。需登錄且具備事件合約實時行情權限，無需預先訂閱。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `event` | string | 查詢 | 是 | Event 標的代碼，格式為 `KS.<CODE>.EVENT`，例如 `KS.KXNBA-27.EVENT`，最多 128 個字符 |
| `page_flag` | string | 查詢 | 否 | 分頁遊標，最多 64 個字符；首頁不傳或傳空字符串，翻頁時原樣回傳上一頁返回的 `pagination.page_flag` |
| `page_size` | integer | 查詢 | 否 | 每頁返回合約數量，默認 `100`，範圍 1~1000 |
| `milestone` | string | 查詢 | 否 | 里程碑標的代碼，例如 `KS.<UUID>.MILESTONE`，最多 128 個字符；傳入時返回與該里程碑關聯的合約 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/event-contract/contracts?event=KS.KXNBA-27.EVENT&page_size=5" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `contracts` | object[] | 合約列表；無數據時為空數組 |
| `contracts[].contract_code` | string | 合約標的代碼，例如 `KS.KXNBA-27-SAS` |
| `contracts[].title` | string | 合約英文標題 |
| `contracts[].volume` | string | 合約累計成交量（已縮放為實際張數的十進制數字字符串）；無數據時省略 |
| `contracts[].status` | integer | 合約生命週期狀態碼，詳見下方 `status` 取值 |
| `contracts[].is_tie` | boolean | 是否為平局合約 |
| `recommend_contracts` | string[] | 推薦合約 KS 代碼列表，通常最多 3 個；無數據時可能為空數組或省略 |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `pagination.page_flag` | string | 下一頁遊標；`completed` 為 `false` 時回傳至下一次請求的 `page_flag`，末頁為空字符串 |
| `pagination.completed` | boolean | 是否已到達末頁；僅當為 `true` 時停止翻頁 |
| `pagination.total` | integer | 符合條件的合約總數 |

**`status` 取值（合約生命週期狀態）**

| 取值 | 說明 |
| --- | --- |
| `0` | 未知（Unknown） |
| `1` | 已初始化（Initialized） |
| `2` | 交易中（Active） |
| `3` | 未激活 / 暫停（Inactive） |
| `4` | 已收盤（Closed） |
| `5` | 結果已確定（Determined） |
| `6` | 爭議中（Disputed） |
| `7` | 已更正（Amended） |
| `8` | 已結算（Settled，已廢棄） |
| `9` | 已終結（Finalized） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "contracts": [
      {
        "contract_code": "KS.KXNBA-27-SAS",
        "is_tie": false,
        "status": 2,
        "title": "Will San Antonio win the 2027 Pro Basketball Finals?",
        "volume": "87.08"
      },
      {
        "contract_code": "KS.KXNBA-27-OKC",
        "is_tie": false,
        "status": 2,
        "title": "Will Oklahoma City win the 2027 Pro Basketball Finals?",
        "volume": "0"
      }
    ],
    "recommend_contracts": [
      "KS.KXNBA-27-SAS",
      "KS.KXNBA-27-OKC",
      "KS.KXNBA-27-PHI"
    ]
  },
  "pagination": {
    "completed": false,
    "page_flag": "5",
    "total": 30
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 缺少必填參數、`event` 或 `milestone` 格式非法、`page_size` 超出 1~1000 或 `page_flag` 無效 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | `event` 或 `milestone` 標的代碼不存在 |
| -8 | unsupported | 不支持的市場前綴 |
| -9 | permission_denied | 未登錄，或缺少事件合約實時行情權限 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 翻頁時需保持 `event` 與 `milestone` 不變，將 `pagination.page_flag` 原樣回傳至 `page_flag`，直到 `pagination.completed` 為 `true` 時停止。
- `event` 標的代碼可通過[事件列表](./event-contract-event-list)或[事件合約里程碑列表](./event-contract-milestones)獲取。
