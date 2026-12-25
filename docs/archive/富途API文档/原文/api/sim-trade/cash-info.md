---
title: 賬戶資金
sidebar_position: 2
---

# 賬戶資金

<Badge type="info" text="GET" /> `/api/v1.0/sim-trade/{acc_id}/cash-info`

獲取指定模擬交易賬戶的現金餘額、凍結資金、最大做多購買力、資產淨值、持倉市值及盈虧信息。需登錄用戶認證，所需權限範圍：`trade:read`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `acc_id` | string | 路徑 | 是 | 模擬交易業務賬戶 ID（完整 64 位數字字符串，來自賬戶列表接口的 `account_id`） |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/sim-trade/10000001/cash-info" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `balance` | string | 現金結餘（十進制數字字符串，以賬戶幣種計價） |
| `hold` | string | 凍結資金（十進制數字字符串） |
| `max_power_long` | string | 最大做多購買力（十進制數字字符串） |
| `total_asset` | string | 資產淨值（十進制數字字符串） |
| `mv` | string | 持倉總市值（十進制數字字符串，多空淨值，可能為負） |
| `long_mv` | string | 多頭持倉市值（十進制數字字符串） |
| `short_mv` | string | 空頭持倉市值（十進制數字字符串，持有空倉時為負值字符串） |
| `unrealized_profit` | string / null | 未實現盈虧（十進制數字字符串；期貨賬戶返回數值字符串，股票及期權賬戶無數據時為 null） |
| `realized_profit` | string / null | 已實現盈虧（十進制數字字符串；期貨賬戶返回數值字符串，股票及期權賬戶無數據時為 null） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "balance": "1000000.00",
    "hold": "0",
    "max_power_long": "2000000.00",
    "total_asset": "998000.00",
    "mv": "-2000.00",
    "long_mv": "2250.00",
    "short_mv": "-4250.00",
    "unrealized_profit": null,
    "realized_profit": null
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -5 | backend_biz_error | `acc_id` 不存在、不屬於當前用戶或業務處理失敗 |
| -5 | internal_error | 無法解析用戶歸屬地或內部調用異常 |
| -9 | permission_denied | 當前訪問策略拒絕 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | quota_unavailable | 限頻服務暫不可用 |

## 說明

- 響應不單獨返回幣種字段，金額以賬戶對應市場幣種計價，常見對應關係為 `1=HKD`、`3=CNH`、`16=JPY`、`100=USD`、`102=KRW`。
- 當後端請求成功但未返回資金對象（`cash_info` 為空）時，`data` 會返回空數組 `[]`。
