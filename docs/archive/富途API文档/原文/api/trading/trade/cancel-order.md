---
title: 撤單
sidebar_position: 3
---

# 撤單

<Badge type="danger" text="DELETE" /> `/api/v1.0/accounts/{acc_id}/orders/{order_id}`

撤銷已有訂單。

::: info 撤單時請注意
- `exchange` 以**查詢參數**傳入，請直接使用 [獲取未完成訂單](/zh-hk/api/trading/order/get-open-orders) 或 [獲取訂單詳情](/zh-hk/api/trading/order/get-order-details) 返回的值（例如港股常見為 `SEHK`），不要從標的代碼（如 `HK.00700`）自行推斷。
- 已全部成交或已撤銷時通常無法再撤，接口會返回錯誤（見下方失敗示例）。部分成交後一般仍可撤剩餘未成交部分，以接口返回為準。
- 撤單後可用 [未完成訂單](/zh-hk/api/trading/order/get-open-orders) 或 [交易推送](/zh-hk/api/trading/trade_event_push/overview) 核對結果。
:::

## 路徑參數

| 參數 | 類型 | 必填 | 說明 |
| --- | --- | --- | --- |
| `acc_id` | string | 是 | 業務賬戶 ID，請使用[獲取授權交易賬戶](/zh-hk/api/trading/account/get-accounts)接口返回的 account_id。 |
| `order_id` | string | 是 | 訂單 ID。 |

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `exchange` | [exchange](/zh-hk/api/trading/naming-dictionary#exchange) | 查詢 | 是 | 交易所。可選值參見[命名詞典 - exchange](/zh-hk/api/trading/naming-dictionary#exchange)。 |
| `client_request_id` | string | 請求體 | 否 | 可選冪等鍵。長度 16–64，僅含字母、數字、`-`、`_`。10 分鐘窗口內，相同鍵且請求內容一致時重試返回首次響應；不傳則每次為新請求。 |

## 請求示例

```bash
curl -X DELETE 'https://webapi.futunn.com/api/v1.0/accounts/{acc_id}/orders/{order_id}?exchange=US' \
  -H 'Authorization: Bearer <AccessToken>' | jq
```

## 響應參數

| 欄位 | 類型 | 說明 |
| --- | --- | --- |
| `s` | string | 請求結果。成功為 `ok`；失敗為 `error`。 |
| `errcode` | integer | 錯誤碼，僅失敗時返回。 |
| `errmsg` | string | 錯誤資訊，僅失敗時返回。 |

## 響應頭

僅在請求體攜帶 `client_request_id` 且產生可緩存的業務結果時，可能返回下列響應頭。

| 頭 | 說明 |
| --- | --- |
| `X-Idempotent-Replayed` | `false` 表示本次為首次執行；`true` 表示回放窗口內首次請求的響應。未傳冪等鍵、同鍵請求內容衝突、或臨時失敗（如處理中 / 存儲不可用）時不返回該頭。 |
| `Retry-After` | 同鍵請求處理中或冪等存儲暫時不可用時可能返回，單位為秒；建議按該間隔後重試。 |

## 響應示例

```json
{
  "s": "ok"
}
```

**失敗響應：**

```json
{
  "s": "error",
  "errcode": 100003,
  "errmsg": "No further amendment/cancellation is allowed because your order has been filled or amended."
}
```
