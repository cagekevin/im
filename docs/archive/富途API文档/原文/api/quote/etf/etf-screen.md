---
title: ETF 篩選
sidebar_position: 1
---

# ETF 篩選

<Badge type="info" text="POST" /> `/api/v1.0/quote/etf-screen`

按市場、費率、槓桿倍數、資產規模、風格箱及行業板塊等 ETF 因子條件篩選、排序並分頁返回匹配的 ETF 列表及指定因子取值。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `market` | string | 請求體 | 是 | ETF 市場代碼，支持 `US`、`HK`、`JP`、`AU`、`SG`、`CA`、`MY`、`CN` |
| `screen_groups` | object[] | 請求體 | 否 | 篩選條件組列表，多組按 AND 組合；每項結構為 `{field_id, intervals?, choices?, sub_groups?}` |
| `sorts` | object[] | 請求體 | 否 | 排序規則列表，每項為 `{sort_field_id, sort_flag}`；`sort_flag` 中 `0` 為升序、`1` 為降序；不傳或空數組時默認按資產規模（`10`）降序 |
| `need_fields` | object[] | 請求體 | 否 | 需返回的因子列表，每項為 `{field_id}`；不傳或空數組時默認返回代碼（`2`）、價格（`5`）、資產規模（`10`） |
| `offset` | integer | 請求體 | 否 | 起始偏移下標，默認 `0`，最小 `0` |
| `limit` | integer | 請求體 | 否 | 每頁返回條數，默認 `20`，範圍 `1–500` |

## 請求示例

```bash
curl -s -X POST "https://webapi.futunn.com/api/v1.0/quote/etf-screen" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <AccessToken>" \
  -d '{"market":"US","sorts":[{"sort_field_id":10,"sort_flag":1}],"need_fields":[{"field_id":2},{"field_id":5},{"field_id":10},{"field_id":19},{"field_id":31}],"offset":0,"limit":2}'
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `total` | integer | 符合條件的 ETF 總數 |
| `items` | object[] | 符合條件的 ETF 列表；無匹配結果或 `offset` 超出總數時為空數組 |
| `items[].code` | string | ETF 代碼，格式 `MARKET.CODE`；無法識別時為空字符串 |
| `items[].name` | string | ETF 名稱 |
| `items[].values` | object[] | 請求的因子取值列表；若某因子對當前 ETF 無數據，對應項可能為空對象 `{}` |
| `items[].values[].field_id` | integer | 因子字段 ID；無數據時省略 |
| `items[].values[].ival` | integer | 按對應因子倍率放大的整數數值；文本或持倉列表類因子及無數據時省略 |
| `items[].values[].text` | string | 文本型因子取值；數值型因子及無數據時省略 |
| `items[].values[].content_type` | integer | 因子內容類型：`1`=百分比、`2`=數值、`3`=普通數字或枚舉、`4`=文本、`5`=持倉列表；無數據時省略 |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `completed` | boolean | 存在下一頁時返回 `false`；到達末頁或無更多數據時該字段可能省略（即 `pagination` 為 `{}`），請將未返回 `false` 視為已到末頁 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "total": 6739,
    "items": [
      {
        "code": "US.VTI",
        "name": "整体股市指数ETF-Vanguard",
        "values": [
          {
            "content_type": 4,
            "field_id": 2,
            "text": "VTI"
          },
          {
            "content_type": 2,
            "field_id": 5,
            "ival": 340020000000
          },
          {
            "content_type": 2,
            "field_id": 31,
            "ival": 1160
          },
          {
            "content_type": 1,
            "field_id": 19,
            "ival": 300000
          },
          {
            "content_type": 2,
            "field_id": 10,
            "ival": 1818140249821950
          }
        ]
      },
      {
        "code": "US.VOO",
        "name": "标普500ETF-Vanguard",
        "values": [
          {
            "content_type": 4,
            "field_id": 2,
            "text": "VOO"
          },
          {
            "content_type": 2,
            "field_id": 10,
            "ival": 1735727679344400
          },
          {
            "content_type": 2,
            "field_id": 5,
            "ival": 635540000000
          },
          {
            "content_type": 2,
            "field_id": 31,
            "ival": 1170
          },
          {
            "content_type": 1,
            "field_id": 19,
            "ival": 300000
          }
        ]
      }
    ]
  },
  "pagination": {
    "completed": false
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失、類型不符或 `market` / `limit` / 篩選條件結構非法 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- `screen_groups[]` 條件格式：
  - 區間篩選 `intervals`：`[{"lower":{"value":2000,"is_included":true},"upper":{"value":3000,"is_included":true}}]`，端點 `lower` / `upper` 可單邊省略，`value` 須按對應因子倍率放大。
  - 枚舉篩選 `choices`：文本選項（如發行商 `17`）傳 `[{"content_type":4,"text":"0C0000BUTF"}]`，整數選項（如管理風格 `24`）傳 `[{"content_type":3,"value":1}]`；選項取值來自 `GET /api/v1.0/quote/etf-screen/options`。
- 常用 `field_id` 及倍率對照（以 `US.VOO` / `US.TQQQ` 實測為準）：
  - `2`：ETF 簡碼（文本，`content_type=4`）
  - `5`：最新價格，`×10^9`（如 `635540000000` 表示 `635.54`）
  - `10`：資產規模 AUM，`×10^3`（如 `1735727679344400` 表示 `1735727679344.40`）
  - `13`：槓桿倍數，`×10^3`（如 `1000` 表示 `1` 倍、`3000` 表示 `3` 倍）
  - `17`：發行商 ID（文本，`content_type=4`）
  - `19`：總費率 TER，`×10^9` 按小數比率放大（即百分數 `×10^7`，如 `300000` 表示 `0.03%`）
  - `21`：管理費，`×10^9` 按小數比率放大（即百分數 `×10^7`，如 `200000` 表示 `0.02%`）
  - `22`：主題板塊；`23`：晨星評級；`42`：跟蹤誤差
  - `24`：管理風格（`1`=被動型、`2`=主動型）
  - `31`：股息率 TTM，`×10^5` 按小數比率放大（即百分數 `×10^3`，如 `1170` 表示 `1.17%`）
  - `37`：投資國家/地區；`38`：投資行業
  - `39`：股票風格箱（`10`–`18`，定義同 `/quote/{symbol}/etf/style-box`）
  - `63`：指數 ETF 板塊 ID；`64`：期權策略（`0`=不使用、`1`=使用）；`73`：持倉/關聯成分選項（`content_type=5`）
