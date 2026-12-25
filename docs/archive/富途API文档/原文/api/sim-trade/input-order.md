---
title: 下單
sidebar_position: 7
---

# 下單

<Badge type="tip" text="POST" /> `/api/v1.0/sim-trade/{acc_id}/orders`

模擬交易下單，成功返回服務端生成的訂單 ID。需登錄用戶認證，所需權限範圍：`trade:write`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `acc_id` | string | 路徑 | 是 | 模擬交易業務賬戶 ID（完整 64 位數字字符串） |
| `market` | integer | 請求體 | 是 | 賬戶市場 ID，必須與 `acc_id` 對應賬戶的 `market_id` 一致（如 `1` 港股、`100` 美股融資融券） |
| `symbol` | string | 請求體 | 是 | 證券代碼，支持 `MARKET.CODE`（如 `US.AAPL`、`US.AAPL261120C275000`）或不帶前綴的代碼（如 `AAPL`、`00700`）；帶前綴時僅剝離前綴透傳代碼，請確保標的屬於 `market` 對應賬戶市場 |
| `order_type` | integer | 請求體 | 是 | 訂單類型：`1` 限價單、`3` 市價單 |
| `order_side` | integer | 請求體 | 是 | 買賣方向：`1` 買入、`2` 賣出 |
| `qty` | string | 請求體 | 是 | 委託數量（十進制數字字符串） |
| `price` | string | 請求體 | 否 | 委託價格（十進制數字字符串；限價單必須傳入有效價格，未傳返回 `-5`；市價單請省略該字段，切勿傳 `null`、`""` 或 `"0"`） |
| `text` | string | 請求體 | 否 | 訂單備註，最多 100 UTF-8 字節 |
| `order_trade_time_type` | integer | 請求體 | 否 | 交易時段：`0` 未設置、`1` 僅盤中、`2` 含盤前盤後（美股融資融券賬戶支持） |

## 請求示例

```bash
curl -s -X POST "https://webapi.futunn.com/api/v1.0/sim-trade/10000001/orders" \
  -H "Authorization: Bearer <AccessToken>" \
  -H "Content-Type: application/json" \
  -d '{"market":100,"symbol":"US.AAPL","order_type":1,"order_side":1,"qty":"1","price":"1","order_trade_time_type":1}'
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `order_id` | string | 服務端生成的訂單 ID |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "order_id": "9000002"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 缺少必填字段、字段類型錯誤、枚舉取值非法或 `text` 超過 100 字節 |
| -5 | backend_biz_error | `acc_id` 不存在、`market` 與賬戶不匹配導致未建單、資金或持倉不足或業務校驗失敗 |
| -5 | internal_error | 無法解析用戶歸屬地或內部調用異常 |
| -9 | permission_denied | 當前訪問策略拒絕 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | quota_unavailable | 限頻服務暫不可用 |

## 說明

- 下單接口非冪等：超時或結果未知時請先調用[今日訂單](./order-list)確認是否已建單，避免重複下單。
- 訂單期限 `time_in_force` 為只讀字段，新單默認 `0`（當日有效），下單接口不支持指定。
- 當 `market` 與賬戶的 `market_id` 不符導致服務端未建單時，接口返回 `-5`（`backend_biz_error`）。
