---
title: 獲取訂單詳情
sidebar_position: 3
---

# 獲取訂單詳情

<Badge type="tip" text="POST" /> `/api/v1.0/accounts/{acc_id}/orders/detail`

查詢指定訂單的詳細信息。

## 路徑參數

| 參數 | 類型 | 必填 | 說明 |
| --- | --- | --- | --- |
| `acc_id` | string | 是 | 業務賬戶 ID，請使用[獲取授權交易賬戶](/zh-hk/api/trading/account/get-accounts)接口返回的 account_id。 |

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `exchange` | string | 請求體 | 是 | 交易所。查詢多個訂單時，這些訂單必須屬於同一交易所。可選值參見 [命名詞典](/zh-hk/api/trading/naming-dictionary#exchange) |
| `order_ids` | list[string] | 請求體 | 是 | 訂單 ID 列表。長度不超過 50。 |

## 請求示例

```bash
curl -X POST 'https://webapi.futunn.com/api/v1.0/accounts/{acc_id}/orders/detail' \
  -H 'Content-Type: application/json' \
  -H 'Authorization: Bearer <AccessToken>' \
  -d '{
    "exchange": "US",
    "order_ids": ["order_id_1", "order_id_2"]
  }' | jq
```

## 響應參數

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `d` | list[[order](/zh-hk/api/trading/naming-dictionary#order)] | 訂單詳情列表 |

## 響應示例

```json
{
  "s": "ok",
  "d": [
    {
      "side": "BUY",
      "order_type": "LIMIT",
      "order_status": "FILLED_ALL",
      "order_id": "2024030100000001",
      "code": "US.AAPL",
      "exchange": "US",
      "stock_name": "Apple Inc.",
      "security_type": "STOCK",
      "qty": "100",
      "price": "180.000",
      "currency": "USD",
      "create_time": 1709251200000000,
      "updated_time": 1709251210000000,
      "dealt_qty": "100",
      "dealt_avg_price": "180.000",
      "last_err_msg": "",
      "remark": "",
      "time_in_force": "DAY",
      "session": "RTH",
      "aux_price": "0.000",
      "trail_value": "0.000",
      "trail_spread": "0.000",
      "position_open_type": "",
      "algo_info": null
    }
  ]
}
```
