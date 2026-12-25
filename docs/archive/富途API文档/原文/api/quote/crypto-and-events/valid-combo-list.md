---
title: 可組合事件合約
sidebar_position: 16
---

# 可組合事件合約

<Badge type="info" text="GET" /> `/api/v1.0/quote/valid-combos`

獲取支持 Combo 組合的事件合約列表以及詢價須原樣傳入的 MVC 標的。需登錄且具備事件合約實時行情權限，無需預先訂閱。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `category` | string | 查詢 | 否 | 一級分類過濾，支持分類原始值、英文名稱（如 `Sports`）或分類數字 ID，最多 64 個字符 |
| `competition` | string | 查詢 | 否 | 賽事過濾，支持賽事原始值、英文名稱（如 `Pro Football`）或賽事數字 ID，最多 64 個字符；建議與 `category` 一同傳入 |
| `series` | string | 查詢 | 否 | Series 標的代碼過濾，格式為 `KS.<CODE>.SERIES`，例如 `KS.KXNFLGAME.SERIES`，最多 128 個字符 |
| `page_flag` | string | 查詢 | 否 | 分頁遊標，最多 20 個字符；首頁不傳或傳空字符串，翻頁時原樣回傳上一頁返回的 `pagination.page_flag` |
| `page_size` | integer | 查詢 | 否 | 每頁返回事件數，默認 `200`，範圍 1~200 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/valid-combos?page_size=20" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `combo_events` | object[] | 可組合事件列表；無匹配數據時為空數組 |
| `combo_events[].event_code` | string | 事件標的代碼，例如 `KS.KXNFLGAME-26NOV23CINWAS.EVENT` |
| `combo_events[].event_name` | string | 事件英文名稱 |
| `combo_events[].combo_contracts` | string[] | 該事件下可用於 Combo 組腿的合約 KS 代碼列表；每個事件在單次詢價中最多選取 1 條 |
| `combo_events[].series_code` | string | 所屬 Series 代碼，例如 `KS.KXNFLGAME.SERIES`；未解析到時為空字符串 |
| `combo_events[].category` | string | 一級分類原始值，例如 `Sports`；缺失時為空字符串 |
| `combo_events[].competition` | string | 賽事原始值，例如 `Pro Football`；缺失時為空字符串 |
| `combo_events[].competition_scope` | string | 賽事範圍原始值，例如 `Game`；缺失時為空字符串 |
| `mvc` | string | MVC 標的原始代碼；調用[事件合約 Combo 詢價](./combo-quotes)時須原樣傳入；無數據時省略 |
| `mvc_exchange` | string | MVC 所屬交易所代碼，例如 `KALSHI`；調用詢價時可一併原樣傳入；無數據時省略 |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `pagination.page_flag` | string | 下一頁遊標；`completed` 為 `false` 時回傳至下一次請求的 `page_flag`，末頁為空字符串 |
| `pagination.completed` | boolean | 是否已到達末頁；僅當為 `true` 時停止翻頁 |
| `pagination.total` | integer | 符合條件的可組合事件總數 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "combo_events": [
      {
        "category": "Sports",
        "combo_contracts": [
          "KS.KXPGATOUR-THRC26-MTHO",
          "KS.KXPGATOUR-THRC26-RHOJ",
          "KS.KXPGATOUR-THRC26-MGRE"
        ],
        "competition": "The RSM Classic",
        "competition_scope": "Game",
        "event_code": "KS.KXPGATOUR-THRC26.EVENT",
        "event_name": "The RSM Classic Winner",
        "series_code": "KS.KXPGATOUR.SERIES"
      },
      {
        "category": "Sports",
        "combo_contracts": [
          "KS.KXNFLGAME-26NOV23CINWAS-CIN",
          "KS.KXNFLGAME-26NOV23CINWAS-WAS"
        ],
        "competition": "Pro Football",
        "competition_scope": "Game",
        "event_code": "KS.KXNFLGAME-26NOV23CINWAS.EVENT",
        "event_name": "Cincinnati vs Washington",
        "series_code": "KS.KXNFLGAME.SERIES"
      }
    ],
    "mvc": "KXMVECROSSCATEGORY-SHARD1-R",
    "mvc_exchange": "KALSHI"
  },
  "pagination": {
    "completed": false,
    "page_flag": "20",
    "total": 779
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `category` 或 `competition` 未知、`series` 不是有效的 KS Series 代碼、`page_size` 超出 1~200 或 `page_flag` 無效 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | `series` 標的代碼不存在 |
| -8 | unsupported | `series` 使用非 `KS.` 市場前綴 |
| -9 | permission_denied | 未登錄，或缺少事件合約實時行情權限 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- Combo 組腿須跨事件選取合約：每個事件最多選 1 條腿，不可將同一事件 `combo_contracts` 內的兩條合約互組。
- 調用[事件合約 Combo 詢價](./combo-quotes)時，`mvc`（以及存在時的 `mvc_exchange`）須原樣使用本接口返回的值，不可自行構造。
- 當傳入的 `competition` 未在目錄中登記但出現在事件行上時，系統會按賽事原始字符串跨頁掃描匹配（單次最多掃描 20 頁）。
