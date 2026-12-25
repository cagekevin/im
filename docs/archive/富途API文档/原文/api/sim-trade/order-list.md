---
title: 今日訂單
sidebar_position: 4
---

# 今日訂單

<Badge type="info" text="GET" /> `/api/v1.0/sim-trade/{acc_id}/orders`

獲取指定模擬交易賬戶的今日訂單列表，最新訂單排在前面。需登錄用戶認證，所需權限範圍：`trade:read`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `acc_id` | string | 路徑 | 是 | 模擬交易業務賬戶 ID（完整 64 位數字字符串） |
| `market` | integer | 查詢 | 是 | 賬戶市場 ID，必須與 `acc_id` 對應賬戶的 `market_id` 一致（如 `1` 港股、`100` 美股融資融券） |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/sim-trade/10000002/orders?market=3" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `orders` | object[] | 今日訂單列表，按創建時間倒序排列；當日無訂單時為空數組 |
| `orders[].order_id` | string | 訂單號 |
| `orders[].side` | integer | 買賣方向：`1` 買入、`2` 賣出、`3` 賣空、`4` 買回（按服務端記錄返回） |
| `orders[].market` | integer / null | 訂單所屬交易品種市場：`1` 港股、`2` 美股、`3` 美股期權、`4` 港股通（與賬戶 `market_id` 不是同一套編號；美股融資融券賬戶的正股與期權訂單均可能返回 `2`，部分賬戶不返回時為 null） |
| `orders[].symbol` | string | 證券代碼（不帶市場前綴，如 `AAPL`、`AAPL261120C275000`、`00700`） |
| `orders[].stock_name` | string | 證券名稱 |
| `orders[].order_type` | integer | 訂單類型：`1` 限價單、`3` 市價單 |
| `orders[].status` | integer | 訂單狀態：`1` 待提交、`2` 已提交、`3` 部分成交、`4` 全部成交、`5` 已撤銷、`6` 已拒絕、`7` 部分成交已撤銷 |
| `orders[].qty` | string | 委託數量（十進制數字字符串） |
| `orders[].cum_qty` | string | 總已成交股數（十進制數字字符串） |
| `orders[].price` | string | 委託價格（十進制數字字符串） |
| `orders[].avg_fill_price` | string | 平均成交價（十進制數字字符串；未成交時為 `"0"`） |
| `orders[].aux_price` | string / null | 止損觸發價（十進制數字字符串；無時為 null） |
| `orders[].time_in_force` | integer / null | 訂單期限：`0` 當日有效、`1` 撤單前有效（GTC）；部分賬戶不返回時為 null |
| `orders[].order_trade_time_type` | integer / null | 交易時段：`0` 未設置、`1` 僅盤中、`2` 含盤前盤後；部分賬戶不返回時為 null |
| `orders[].create_time` | string | 創建時間（Unix 微秒時間戳字符串） |
| `orders[].update_time` | string | 更新時間（Unix 微秒時間戳字符串） |
| `orders[].text` | string | 訂單備註（無備註時為空串 `""`） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "orders": [
      {
        "order_id": "9000001",
        "side": 1,
        "market": null,
        "symbol": "000001",
        "stock_name": "Ping An Bank",
        "order_type": 1,
        "status": 5,
        "qty": "100",
        "cum_qty": "0",
        "price": "11.50",
        "avg_fill_price": "0",
        "aux_price": null,
        "time_in_force": null,
        "order_trade_time_type": null,
        "create_time": "1735689600000000",
        "update_time": "1735689601000000",
        "text": "example-order"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 缺少 `market` 或 `market` 不是合法整數 |
| -5 | backend_biz_error | `acc_id` 不存在或業務處理失敗 |
| -5 | internal_error | 無法解析用戶歸屬地或內部調用異常 |
| -9 | permission_denied | 當前訪問策略拒絕 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | quota_unavailable | 限頻服務暫不可用 |
