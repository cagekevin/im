---
title: 獲取賬戶資金
sidebar_position: 2
---

# 獲取賬戶資金

<Badge type="info" text="GET" /> `/api/v1.0/accounts/{acc_id}/funds`

查詢交易業務賬戶的淨資產值、證券市值、現金、購買力等資金數據。

## 路徑參數

| 參數 | 類型 | 必填 | 說明 |
| --- | --- | --- | --- |
| `acc_id` | string | 是 | 業務賬戶 ID，請使用[獲取授權交易賬戶](/zh-hk/api/trading/account/get-accounts)接口返回的 account_id。 |

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `currency` | string | 查詢 | 是 | 資金展示幣種。返回數據中除明確標明幣種的字段外，其他資金字段均按此參數折算。 |
| `asset_category` | [asset_category](/zh-hk/api/trading/naming-dictionary#asset-category) | 查詢 | 條件必填 | 資產類別。日本保證金 / 衍生品賬戶必填；日本保證金賬戶不支持 `DOMESTIC`；非日本券商忽略。 |

## 請求示例

```bash
curl -X GET 'https://webapi.futunn.com/api/v1.0/accounts/{acc_id}/funds?currency=USD' \
  -H 'Authorization: Bearer <AccessToken>' | jq
```

## 響應參數

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `power` | string | 最大購買力。 |
| `max_power_short` | string | 做空購買力。 |
| `total_assets` | string | 總淨資產。 |
| `securities_assets` | string | 證券資產。 |
| `funds_assets` | string | 基金資產。 |
| `cash` | string | 現金。 |
| `market_val` | string | 證券市值。 |
| `long_mv` | string | 多頭市值。 |
| `short_mv` | string | 空頭市值。 |
| `pending_asset` | string | 在途資產。 |
| `frozen_cash` | string | 凍結資金。 |
| `max_withdrawal` | string | 最大可提現金額。 |
| `currency` | string | 本次查詢使用的幣種。 |
| `available_funds` | string | 可用資金。 |
| `unrealized_pl` | string | 未實現盈虧。 |
| `realized_pl` | string | 已實現盈虧。 |
| `risk_status` | [clt_risk_status](/zh-hk/api/trading/naming-dictionary#clt-risk-status) | 風險狀態。 |
| `initial_margin` | string | 初始保證金。 |
| `margin_call_margin` | string | 追保保證金。 |
| `maintenance_margin` | string | 維持保證金。 |
| `hk_cash` | string | 港幣現金。 |
| `hk_avl_withdrawal_cash` | string | 港幣可提現金額。 |
| `hk_net_cash_power` | string | 港幣現金購買力。 |
| `us_cash` | string | 美元現金。 |
| `us_avl_withdrawal_cash` | string | 美元可提現金額。 |
| `us_net_cash_power` | string | 美元現金購買力。 |
| `jp_cash` | string | 日元現金。 |
| `jp_avl_withdrawal_cash` | string | 日元可提現金額。 |
| `jp_net_cash_power` | string | 日元現金購買力。 |
| `cn_cash` | string | 人民幣現金。 |
| `cn_avl_withdrawal_cash` | string | 人民幣可提現金額。 |
| `cn_net_cash_power` | string | 人民幣現金購買力。 |
| `sg_cash` | string | 新加坡元現金。 |
| `sg_avl_withdrawal_cash` | string | 新加坡元可提現金額。 |
| `sg_net_cash_power` | string | 新加坡元現金購買力。 |
| `kr_cash` | string | 韓元現金。 |
| `kr_avl_withdrawal_cash` | string | 韓元可提現金額。 |
| `kr_net_cash_power` | string | 韓元現金購買力。 |
| `my_cash` | string | 馬來西亞林吉特現金。 |
| `my_avl_withdrawal_cash` | string | 馬來西亞林吉特可提現金額。 |
| `my_net_cash_power` | string | 馬來西亞林吉特現金購買力。 |
| `au_cash` | string | 澳大利亞元現金。 |
| `au_avl_withdrawal_cash` | string | 澳大利亞元可提現金額。 |
| `au_net_cash_power` | string | 澳大利亞元現金購買力。 |

## 響應示例

```json
{
  "s": "ok",
  "d": {
    "power": "12748.52964000",
    "max_power_short": "12748.52964000",
    "total_assets": "346207.1650",
    "securities_assets": "103755.4812",
    "funds_assets": "0",
    "cash": "242451.68",
    "market_val": "103755.4812",
    "long_mv": "103755.4812",
    "short_mv": "0",
    "pending_asset": "0",
    "frozen_cash": "0.00000000",
    "max_withdrawal": "242451.68",
    "currency": "USD",
    "available_funds": "252827.23191390",
    "unrealized_pl": "-191307.977030980590464124",
    "realized_pl": "176376.14",
    "risk_status": "LEVEL1",
    "initial_margin": "93379.93308",
    "margin_call_margin": "83004.38496000",
    "maintenance_margin": "83004.38496",
    "hk_cash": "1902029.37",
    "hk_avl_withdrawal_cash": "1902029.37",
    "hk_net_cash_power": "1902029.37000000",
    "us_cash": "0",
    "us_avl_withdrawal_cash": "0.00",
    "us_net_cash_power": "0.00000000",
    "jp_cash": "0",
    "jp_avl_withdrawal_cash": "0.00",
    "jp_net_cash_power": "0.00000000",
    "cn_cash": "0",
    "cn_avl_withdrawal_cash": "0.00",
    "cn_net_cash_power": "0.00000000",
    "sg_cash": "0",
    "sg_avl_withdrawal_cash": "0.00",
    "sg_net_cash_power": "0.00000000",
    "kr_cash": "0",
    "kr_avl_withdrawal_cash": "0.00",
    "kr_net_cash_power": "0.00000000",
    "my_cash": "",
    "my_avl_withdrawal_cash": "",
    "my_net_cash_power": "",
    "au_cash": "",
    "au_avl_withdrawal_cash": "",
    "au_net_cash_power": ""
  }
}
```

**失敗響應：**

```json
{
  "s": "error",
  "errcode": 485210001,
  "errmsg": "invalid currency"
}
```
