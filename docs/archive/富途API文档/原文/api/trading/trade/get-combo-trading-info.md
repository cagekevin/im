---
title: 獲取組合可交易信息
sidebar_position: 6
---

# 獲取組合可交易信息

<Badge type="warning" text="POST" /> `/api/v1.0/accounts/{acc_id}/combo_trading_info`

查詢組合期權訂單的可用購買力以及保證金預覽信息。日本券商不支持。

::: info 什麼時候用
- 準備下 **組合期權**（`order_class=MLEG`）前，用本接口預覽購買力與保證金，再去 [下單](/zh-hk/api/trading/trade/place-order)。
- 修改已有組合訂單時，可傳入 `order_id`，按改單場景預覽。
- 普通單腿股票 / 期權下單一般不需要本接口；單腿可買賣數量請用 [查詢最大買賣數量](/zh-hk/api/trading/trade/get-max-qty)。
:::

## 路徑參數

| 參數 | 類型 | 必填 | 說明 |
| --- | --- | --- | --- |
| `acc_id` | string | 是 | 業務賬戶 ID，請使用[獲取授權交易賬戶](/zh-hk/api/trading/account/get-accounts)接口返回的 account_id。 |

## 請求參數

| 參數 | 類型 | 必填 | 說明 |
| --- | --- | --- | --- |
| `multi_leg_info` | [multi_leg_info](/zh-hk/api/trading/naming-dictionary#multi-leg-info) | 是 | 多腿組合信息。 |
| `price` | string | 是 | 訂單價格。 |
| `qty` | string | 是 | 訂單數量。 |
| `side` | [trd_side](/zh-hk/api/trading/naming-dictionary#trd-side) | 是 | 訂單方向。 |
| `order_id` | string | 否 | 訂單 ID，修改訂單時傳入。 |

## 請求示例

```bash
curl -X POST 'https://webapi.futunn.com/api/v1.0/accounts/{acc_id}/combo_trading_info' \
  -H 'Authorization: Bearer <AccessToken>' \
  -H 'Content-Type: application/json' \
  -d '{
    "multi_leg_info": {
      "leg_infos": [
        {
          "leg_code": "US.AAPL230120C00150000",
          "leg_side": "BUY",
          "leg_ratio_qty": "1"
        },
        {
          "leg_code": "US.AAPL230120C00160000",
          "leg_side": "SELL",
          "leg_ratio_qty": "1"
        }
      ]
    },
    "price": "2.50",
    "qty": "1",
    "side": "BUY"
  }' | jq
```

## 響應參數

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `option_buying_power` | string | 期權可用購買力。 |
| `buying_power_decrease` | string | 本次操作導致的購買力減少量。 |
| `margin_previews` | list[[margin_preview](/zh-hk/api/trading/naming-dictionary#margin-preview)] | 保證金預覽列表。 |

## 響應示例

```json
{
  "s": "ok",
  "d": {
    "option_buying_power": "50000.00",
    "buying_power_decrease": "250.00",
    "margin_previews": [
      {
        "name": "Initial Margin",
        "inc_value": "250.00"
      }
    ]
  }
}
```
