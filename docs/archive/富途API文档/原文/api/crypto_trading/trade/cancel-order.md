---
title: 撤單
sidebar_position: 3
---

# 撤單

<Badge type="danger" text="DELETE" /> `/api/v1/crypto/accounts/{acc_id}/orders/{order_id}`

撤銷指定未成交訂單。

## 路徑參數

| 參數 | 類型 | 必填 | 說明 |
| --- | --- | --- | --- |
| `acc_id` | uint64 | 是 | 賬戶 ID |
| `order_id` | string | 是 | 要撤銷的訂單 ID |

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `req_id` | string | 查詢 | 是 | 冪等 ID，長度 16–64 字符，用於防止重複請求 |

## 請求示例

```bash
curl -X DELETE "https://webapi.futunn.com/api/v1/crypto/accounts/123456/orders/FTHC2989880641155745280T?req_id=1750000000002_a1b2c3d4e5f6g7h8" \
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
  "data": {}
}
```

**失敗響應：**

```json
{
  "code": 1,
  "msg": "Error message."
}
```
