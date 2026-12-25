---
title: 查詢最大買賣數量
sidebar_position: 4
---

# 查詢最大買賣數量

<Badge type="info" text="GET" /> `/api/v1/crypto/accounts/{acc_id}/purchasing-power`

查詢指定賬戶的最大可買賣數量和金額。

## 路徑參數

| 參數 | 類型 | 必填 | 說明 |
| --- | --- | --- | --- |
| `acc_id` | uint64 | 是 | 賬戶 ID |

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `order_type` | string | 查詢 | 否 | 訂單類型，可選值參見[命名詞典](/zh-hk/api/crypto_trading/naming-dictionary#ord-type) |
| `currency` | string | 查詢 | 否 | 結算貨幣，如 `USD` |
| `coin` | string | 查詢 | 否 | 交易標的，如 `BTC` |
| `price` | string | 查詢 | 條件 | 委託價格。`order_type` 為 `LIMIT`、`TAKE_PROFIT_LIMIT`、`STOP_LOSS_LIMIT` 時必填且必須大於 0 |

## 響應參數

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `max_cash_buy_qty` | string | 現金最大可買數量 |
| `max_sell_qty` | string | 最大可賣數量 |
| `max_cash_buy_amount` | string | 現金最大可買金額 |

## 請求示例

```bash
curl -X GET "https://webapi.futunn.com/api/v1/crypto/accounts/123456/purchasing-power?order_type=LIMIT&currency=USD&coin=BTC&price=30000" \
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
    "max_cash_buy_qty": "0.033",
    "max_sell_qty": "1.5",
    "max_cash_buy_amount": "990.00"
  }
}
```

**失敗響應：**

```json
{
  "code": 1,
  "msg": "Error message."
}
```
