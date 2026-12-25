---
title: 事件合約 Combo 詢價
sidebar_position: 9
---

# 事件合約 Combo 詢價

<Badge type="info" text="POST" /> `/api/v1.0/quote/combo-quotes`

對多條跨事件合約腿發起事件合約 Combo 參考詢價，返回組合代碼、YES 買/賣價、報價數量、`quote_id` 與 `rfq_id`。需登錄且具備事件合約實時行情權限，無需預先訂閱。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `mvc` | string | 請求體 | 是 | MVC 標的代碼，1~128 個字符，須從[可組合事件合約](./valid-combo-list)的 `data.mvc` 原樣傳入 |
| `mvc_exchange` | string | 請求體 | 否 | MVC 交易所代碼，最多 16 個字符；當列表接口返回 `data.mvc_exchange` 時可一併原樣傳入 |
| `combo_legs` | object[] | 請求體 | 是 | 組合腿列表，2~20 條；須跨事件選擇（每個事件最多 1 條腿），各腿 `pred_side` 與 `side` 可分別指定，所有腿 `qty_ratio` 必須相同 |
| `combo_legs[].code` | string | 請求體 | 是 | 腿合約代碼（`KS.` 前綴），最多 128 個字符，例如 `KS.KXNFLGAME-26NOV23CINWAS-CIN`；支持合約或 `.YES`/`.NO` 子合約（後綴會原樣回顯，且方向須與 `pred_side` 一致） |
| `combo_legs[].side` | string | 請求體 | 是 | 買賣方向，可選 `BUY`、`SELL`、`SELL_SHORT`、`BUY_BACK`；僅用於回顯，不參與詢價，不要求各腿相同 |
| `combo_legs[].qty_ratio` | string | 請求體 | 是 | 數量比例，正整數字符串（如 `"1"`）；所有腿必須相同 |
| `combo_legs[].pred_side` | string | 請求體 | 是 | 預測方向，可選 `YES` 或 `NO`；各腿可獨立設置，實際詢價按此字段下發 |
| `combo_legs[].position_id` | integer | 請求體 | 否 | 持倉 ID，非負整數；傳入時會在響應中原樣回顯 |

## 請求示例

```bash
curl -s -X POST "https://webapi.futunn.com/api/v1.0/quote/combo-quotes" \
  -H "Authorization: Bearer <AccessToken>" \
  -H "Content-Type: application/json" \
  -d '{"mvc":"KXMVECROSSCATEGORY-SHARD1-R","mvc_exchange":"KALSHI","combo_legs":[{"code":"KS.KXNCAAMBGAME-26NOV23SJSULCHI-LCHI","side":"BUY","qty_ratio":"1","pred_side":"YES"},{"code":"KS.KXNFLGAME-26NOV23CINWAS-CIN","side":"BUY","qty_ratio":"1","pred_side":"NO"}]}'
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `combo_legs` | object[] | 回顯的組合腿列表 |
| `combo_legs[].code` | string | 腿合約代碼，原樣回顯請求傳入的代碼（保留 `.YES`/`.NO` 後綴） |
| `combo_legs[].side` | string | 買賣方向回顯（大寫枚舉值：`BUY`、`SELL`、`SELL_SHORT`、`BUY_BACK`） |
| `combo_legs[].qty_ratio` | string | 數量比例回顯，固定以正整數字符串形式返回（例如 `"1"`） |
| `combo_legs[].pred_side` | string | 預測方向回顯（`YES` 或 `NO`） |
| `combo_legs[].position_id` | integer | 持倉 ID 回顯；僅當請求中傳入該字段時返回，未傳時省略 |
| `bid_price` | string | 組合 YES 買價，範圍 `(0, 1)` 的十進制字符串；無有效買價時省略 |
| `ask_price` | string | 組合 YES 賣價，範圍 `(0, 1)` 的十進制字符串；無有效賣價時省略 |
| `bid_size` | string | 買價對應可成交數量（十進制字符串）；無數據時省略 |
| `ask_size` | string | 賣價對應可成交數量（十進制字符串）；無數據時省略 |
| `code` | string | 組合標的代碼，固定帶 `KS.` 前綴與 `.YES` 後綴；無數據時省略 |
| `quote_id` | string | 報價 ID（有時效，下單需儘快使用）；無數據時省略 |
| `rfq_id` | string | 詢價單 ID，與 `quote_id` 成對返回；無數據時省略 |
| `should_retry` | boolean | 是否建議調用方重試詢價 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "ask_price": "0.212",
    "ask_size": "45.04",
    "code": "KS.KXMVECROSSCATEGORY-S202637MEL3IIACXPB7AJ-Y3XGQUB4W.YES",
    "combo_legs": [
      {
        "code": "KS.KXNCAAMBGAME-26NOV23SJSULCHI-LCHI",
        "pred_side": "YES",
        "qty_ratio": "1",
        "side": "BUY"
      },
      {
        "code": "KS.KXNFLGAME-26NOV23CINWAS-CIN",
        "pred_side": "NO",
        "qty_ratio": "1",
        "side": "BUY"
      }
    ],
    "quote_id": "0c07afbe-3eaa-381d-12dd-a2eacd463e64",
    "rfq_id": "82a58bc0-d55a-49e4-a3f1-415991c0a1ed",
    "should_retry": false
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 缺少必填字段、腿數量不在 2~20 範圍內、腿 `code` 格式非法或為事件/Series 代碼、`.YES`/`.NO` 與 `pred_side` 衝突、同一事件存在多條腿、`side`/`pred_side` 非法或各腿 `qty_ratio` 不一致 |
| -5 | backend_biz_error / internal_error | 詢價服務返回內部錯誤或調用超時 |
| -7 | invalid_symbol | 腿 `code` 在標的緩存中不存在 |
| -8 | unsupported | 腿 `code` 使用非 `KS.` 市場前綴 |
| -9 | permission_denied | 未登錄，或缺少事件合約實時行情權限 |
| -10 | no_data | 當前無可返回的 Combo 報價 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 每條腿的 `side` 不參與後端詢價，僅按大寫形式原樣回顯；實際詢價按 `pred_side`（`YES`/`NO`）執行，返回的 `bid_price` 與 `ask_price` 均為組合 YES 方向價格。
- `combo_legs[].qty_ratio` 在響應中固定以字符串形式返回（如 `"1"`）。
- `mvc` 須從[可組合事件合約](./valid-combo-list)原樣獲取，不可自行構造；同一事件下的兩條合約不可相互組合。
- 本接口返回參考詢價結果（可能命中緩存價），`quote_id` 與 `rfq_id` 具有時效性，過期後需重新詢價。
