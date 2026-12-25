---
title: 賬戶列表
sidebar_position: 1
---

# 賬戶列表

<Badge type="info" text="GET" /> `/api/v1.0/sim-trade/accounts`

獲取當前登錄用戶的模擬交易業務賬戶列表，無需傳入用戶 ID。需登錄用戶認證，所需權限範圍：`trade:read`。

## 請求參數

無。

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/sim-trade/accounts" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `accounts` | object[] | 模擬交易業務賬戶列表；當前用戶無模擬賬戶時為空數組 |
| `accounts[].account_id` | string | 業務賬戶 ID（完整 64 位數字字符串，用作其他模擬交易接口的路徑參數 `acc_id`） |
| `accounts[].broker_id` | integer | 券商 ID，當前固定返回 `0` |
| `accounts[].market_id` | integer | 賬戶市場 ID；調用需要 `market` 參數的其他模擬交易接口時請傳入該值 |
| `accounts[].intra_account_id` | integer | 展示用短賬戶號，當前固定返回 `0` |
| `accounts[].account_type` | integer | 賬戶類型：`1` 個人訓練賬戶、`2` 比賽賬戶 |
| `accounts[].account_title` | string | 賬戶名稱（默認返回英文名稱，如 `US Margin Account [Paper Trading]`） |

**market_id 已知取值**

| 取值 | 含義 |
| --- | --- |
| `1` | 港股 |
| `3` | A 股 |
| `9` | 港股期權 |
| `10` | 港股期貨 |
| `11` | 美股期貨 |
| `12` | 新加坡期貨 |
| `13` | 日本期貨 |
| `16` | 日本股票 |
| `100` | 美股融資融券（美股正股、ETF 和期權共用） |
| `102` | 韓股融資融券 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "accounts": [
      {
        "account_id": "10000001",
        "broker_id": 0,
        "market_id": 100,
        "intra_account_id": 0,
        "account_type": 1,
        "account_title": "US Margin Account [Paper Trading]"
      },
      {
        "account_id": "10000002",
        "broker_id": 0,
        "market_id": 3,
        "intra_account_id": 0,
        "account_type": 1,
        "account_title": "China A-Share Account [Paper Trading]"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -5 | backend_biz_error | 賬戶列表查詢或業務處理失敗 |
| -5 | internal_error | 無法解析用戶歸屬地或內部調用異常 |
| -9 | permission_denied | 當前訪問策略拒絕 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | quota_unavailable | 限頻服務暫不可用 |

## 說明

- 調用其他模擬交易接口時，請從同一條賬戶記錄取 `account_id` 作為路徑參數 `acc_id`；當目標接口要求 `market` 參數時取該賬戶的 `market_id` 傳入（[賬戶資金](./cash-info) 等無需 `market` 的接口僅傳 `acc_id`）。美股正股、ETF 和期權共用 `market_id=100` 的美股融資融券賬戶。
- `market_id` 列表以外的新增市場請以接口實際返回為準。
