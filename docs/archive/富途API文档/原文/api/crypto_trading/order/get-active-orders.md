---
title: 獲取未完成訂單
sidebar_position: 1
---

# 獲取未完成訂單

<Badge type="info" text="GET" /> `/api/v1/crypto/accounts/{acc_id}/orders`

查詢指定賬戶的未完結訂單列表。

::: info 說明
未完結訂單包含 `PENDING_TRIGGER`、`PENDING_NEW`、`NEW`、`PARTIAL_FILLED` 等狀態的訂單。
:::

## 路徑參數

| 參數 | 類型 | 必填 | 說明 |
| --- | --- | --- | --- |
| `acc_id` | uint64 | 是 | 賬戶 ID |

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `page_size` | uint32 | 查詢 | 否 | 每頁條數，最大 50，默認 50 |
| `page_flag` | string | 查詢 | 否 | 翻頁游標，首次請求不傳 |

## 響應參數

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `orders` | list[[order_item](/zh-hk/api/crypto_trading/naming-dictionary#order-item)] | 訂單列表，按創建時間降序排列 |
| `page_flag` | string | 下次請求的翻頁游標 |
| `completed` | bool | 為 `true` 表示所有數據已返回，客戶端應停止翻頁請求 |

## 請求示例

```bash
curl -X GET "https://webapi.futunn.com/api/v1/crypto/accounts/123456/orders?page_size=20" \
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
        "cum_qty": "0",
        "avg_px": "0",
        "fill_amount": "0",
        "ord_type": "LIMIT",
        "time_in_force": "TIF_GTC",
        "create_time": 1750000000000000,
        "update_time": 1750000000000000,
        "ord_status": "NEW",
        "order_show_id": "SHOW-001",
        "is_close": false,
        "trigger_price": "",
        "trigger_time": 0,
        "cash_order_qty": ""
      }
    ],
    "page_flag": "",
    "completed": true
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
