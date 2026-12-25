---
title: 獲取成交明細
sidebar_position: 1
---

# 獲取成交明細

<Badge type="info" text="GET" /> `/api/v1/crypto/accounts/{acc_id}/fills`

按訂單 ID 查詢成交明細，支持同時查詢多個訂單，最多 20 個。

## 路徑參數

| 參數 | 類型 | 必填 | 說明 |
| --- | --- | --- | --- |
| `acc_id` | uint64 | 是 | 賬戶 ID |

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `order_id` | string | 查詢 | 是 | 訂單 ID，多個訂單 ID 以英文逗號分隔，最多 20 個 |
| `page_size` | uint32 | 查詢 | 否 | 每頁條數，最大 50，默認 50 |
| `page_flag` | string | 查詢 | 否 | 翻頁游標，首次請求不傳 |

## 響應參數

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `order_fills` | list[[fill_item](/zh-hk/api/crypto_trading/naming-dictionary#fill-item)] | 成交列表 |
| `page_flag` | string | 下次請求的翻頁游標 |
| `completed` | bool | 為 `true` 表示所有數據已返回，客戶端應停止翻頁請求 |

## 請求示例

```bash
curl -X GET "https://webapi.futunn.com/api/v1/crypto/accounts/123456/fills?order_id=FTHC2989880641155745280T&page_size=10" \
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
    "order_fills": [
      {
        "order_id": "FTHC2989880641155745280T",
        "fill_id": "FILL-001",
        "symbol_pair": { "symbol": "BTCUSD", "base": "BTC", "quote": "USD" },
        "side": "BUY",
        "quantity": "0.01",
        "price": "30000",
        "amount": "300.00",
        "fill_time": 1750000050000000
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
