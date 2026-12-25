---
title: 獲取未完成訂單
sidebar_position: 1
---

# 獲取未完成訂單

<Badge type="info" text="GET" /> `/api/v1.0/accounts/{acc_id}/orders`

查詢指定賬戶的未完成訂單列表。

::: info 說明
未完成訂單包含近期訂單：任何未完結訂單，以及過去 24 小時內成交或撤銷的訂單。
:::

## 路徑參數

| 參數 | 類型 | 必填 | 說明 |
| --- | --- | --- | --- |
| `acc_id` | string | 是 | 業務賬戶 ID，請使用[獲取授權交易賬戶](/zh-hk/api/trading/account/get-accounts)接口返回的 account_id。 |

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `trd_market` | string | 查詢 | 是 | 交易市場。可選值參見 [命名詞典](/zh-hk/api/trading/naming-dictionary#trd-market) |
| `page_flag` | string | 查詢 | 否 | 翻頁標記。首次請求可不傳（或傳空字符串）表示從頭開始，之後填入服務端返回的 `page_flag`。 |
| `page_size` | uint32 | 查詢 | 否 | 每頁條數。不傳默認 50；傳入時不得超過 100。 |

## 響應參數

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `orders` | list[[order](/zh-hk/api/trading/naming-dictionary#order)] | 訂單列表，默認每次返回 50 條，最新訂單在前。 |
| `page_flag` | string | 下次請求的翻頁標記 |
| `completed` | bool | 為 `true` 表示所有訂單已返回，客戶端應停止翻頁請求。 |

## 響應示例

```json
{
  "s": "ok",
  "d": {
    "orders": [
      {
        "side": "BUY",
        "order_type": "LIMIT",
        "order_status": "SUBMITTED",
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
        "dealt_qty": "0",
        "dealt_avg_price": "0.000",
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
    ],
    "page_flag": "",
    "completed": true
  }
}
```
