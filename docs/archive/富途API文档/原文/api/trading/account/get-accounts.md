---
title: 獲取授權交易賬戶
sidebar_position: 1
---

# 獲取授權交易賬戶

<Badge type="info" text="GET" /> `/api/v1.0/accounts/authorized_trd_accs`

查詢當前授權用戶下的交易賬戶列表。後續交易接口路徑裡的 `acc_id`，使用本接口返回的 `account_id_str`。

::: info 怎麼選賬戶
1. 先看 `security_firm`，確認是您要交易的券商主體。
2. 再看 `enable_market`（數字枚舉，見 [enable_market](/zh-hk/api/trading/naming-dictionary#enable-market)），確認賬戶支持目標市場。例如 `2` 表示美股；查單、查成交時對應的 `trd_market` 一般是 `US`。
3. 同一券商下有多賬戶時，再按 `acc_type`（如現金 / 保證金）和業務需要選擇；能交易該市場的授權賬戶只有一個時可直接使用，多於一個時請明確指定，不要默認第一個。
4. **日本賬戶**：下單、查最大買賣數量等還需從 `sub_accounts` 選取可下單的 `sub_acc_id` 傳入；非日本券商忽略該字段。
5. 路徑參數請使用 `account_id_str`。`account_id` 仍是數字，超過 JavaScript 安全整數時不要用 Number 解析。
:::

## 請求參數

無。

## 響應參數

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `accounts` | list[[account](/zh-hk/api/trading/naming-dictionary#account)] | 授權交易賬戶列表 |

## account 結構體

詳見 [命名詞典 > account](/zh-hk/api/trading/naming-dictionary#account)。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `account_id` | uint64 | 交易業務賬戶 ID。JSON 為數字；超過 JavaScript 安全整數時不要用 Number 解析。 |
| `account_id_str` | string | 與 `account_id` 相同的十進制字符串。後續可以用本字段代替 `account_id` 填入路徑參數 `acc_id`，避免 JavaScript 精度問題。 |
| `display_name` | string | 綜合賬戶展示名稱。當前按英文返回。 |
| `security_firm` | [security_firm](/zh-hk/api/trading/naming-dictionary#security-firm) | 券商信息 |
| `enable_market` | list[uint32] | 支持的交易市場，取值參見 [命名詞典](/zh-hk/api/trading/naming-dictionary#enable-market) |
| `univs_account_card_number` | string | 綜合賬戶卡號（16 位） |
| `acc_type` | [acc_type](/zh-hk/api/trading/naming-dictionary#acc-type) | 賬戶類型 |
| `account_card_number` | string | 業務賬戶卡號（16 位） |
| `sub_accounts` | list[[sub_account](/zh-hk/api/trading/naming-dictionary#sub-account)] | 僅日本。該賬戶下可選的子賬戶（按子賬戶類型各一條），僅返回可下單的子賬戶。非日本券商為空或不下發。 |

## sub_account（子賬戶結構） {#sub-account}

日本賬戶下的子賬戶對象，包含在 `sub_accounts` 列表中。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `sub_acc_type` | [sub_acc_type](/zh-hk/api/trading/naming-dictionary#sub-acc-type) | 僅日本。子賬戶類型。 |
| `sub_acc_id` | string | 子賬戶 ID。下單時作為 `sub_acc_id` 傳入。 |

## 響應示例

```json
{
  "s": "ok",
  "d": {
    "accounts": [
      {
        "account_id": 281756476993717634,
        "account_id_str": "281756476993717634",
        "security_firm": "FUTUSECURITIES",
        "enable_market": [
          5
        ],
        "univs_account_card_number": "1001283068381087",
        "display_name": "Margin Account (1087) - Securities",
        "acc_type": "margin",
        "account_card_number": "1001305036210273"
      },
      {
        "account_id": 281756479194114175,
        "account_id_str": "281756479194114175",
        "security_firm": "FUTUSECURITIES",
        "enable_market": [
          1,
          10,
          14,
          16
        ],
        "univs_account_card_number": "1001283068381087",
        "display_name": "Margin Account (1087) - Securities",
        "acc_type": "margin",
        "account_card_number": "1001317823161276"
      }
    ]
  }
}
```
