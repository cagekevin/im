---
title: 獲取訂單詳情
sidebar_position: 3
---

# 獲取訂單詳情

<Badge type="info" text="GET" /> `/api/v1/crypto/accounts/{acc_id}/orders/{order_id}`

查詢一個或多個訂單的詳細信息。

## 路徑參數

| 參數 | 類型 | 必填 | 說明 |
| --- | --- | --- | --- |
| `acc_id` | uint64 | 是 | 賬戶 ID |
| `order_id` | string | 是 | 訂單 ID，支持英文逗號分隔批量查詢，最多 20 個 |

## 響應參數

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `orders` | list[[order_item](/zh-hk/api/crypto_trading/naming-dictionary#order-item)] | 訂單列表 |

## 請求示例

```bash
# 單個訂單
curl -X GET "https://webapi.futunn.com/api/v1/crypto/accounts/123456/orders/FTHC2989880641155745280T" \
  -H "X-Api-Key: <AppKey>" \
  -H "X-Timestamp: <timestamp_ms>" \
  -H "X-Nonce: <nonce>" \
  -H "Authorization: <signature_base64>"

# 批量查詢（逗號分隔，最多 20 個）
curl -X GET "https://webapi.futunn.com/api/v1/crypto/accounts/123456/orders/FTHC001,FTHC002,FTHC003" \
  -H "X-Api-Key: <AppKey>" \
  -H "X-Timestamp: <timestamp_ms>" \
  -H "X-Nonce: <nonce>" \
  -H "Authorization: <signature_base64>"
```

## 響應示例

```json
{
  "code": 0,
  "msg": "success",
  "data": {
    "orders": [
      {
        "order_id": "FTHC2989880641155745280T",
        "version": 1,
        "symbol_pair": { "symbol": "BTCUSD", "base": "BTC", "quote": "USD" },
        "side": "BUY",
        "order_qty": "0.01",
        "price": "30000",
        "order_amount": "300.00",
        "cum_qty": "0.01",
        "avg_px": "30000",
        "fill_amount": "300.00",
        "ord_type": "LIMIT",
        "time_in_force": "TIF_GTC",
        "create_time": 1750000000000000,
        "update_time": 1750000100000000,
        "ord_status": "FILLED",
        "order_show_id": "SHOW-001",
        "is_close": true,
        "trigger_price": "",
        "trigger_time": 0,
        "cash_order_qty": ""
      }
    ]
  }
}
```

**失敗響應：**

```json
{
  "code": 1,
  "msg": "Error Message."
}
```
