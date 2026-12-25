---
title: 持倉列表
sidebar_position: 3
---

# 持倉列表

<Badge type="info" text="GET" /> `/api/v1.0/sim-trade/{acc_id}/positions`

獲取指定模擬交易賬戶的持倉列表，包含標的代碼、持倉方向、數量、成本價、當前價、市值及盈虧。`market` 為必填查詢參數，請傳入賬戶列表中該賬戶對應的 `market_id`。需登錄用戶認證，所需權限範圍：`trade:read`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `acc_id` | string | 路徑 | 是 | 模擬交易業務賬戶 ID（完整 64 位數字字符串，來自賬戶列表接口的 `account_id`） |
| `market` | integer | 查詢 | 是 | 賬戶市場 ID，必須與 `acc_id` 對應賬戶的 `market_id` 一致（如 `1` 港股、`100` 美股融資融券） |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/sim-trade/10000001/positions?market=100" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `positions` | object[] | 持倉列表；當前無持倉時為空數組 |
| `positions[].pstn_id` | string | 持倉 ID |
| `positions[].pstn_type` | integer | 持倉方向：`0` 多倉、`1` 空倉 |
| `positions[].market` | integer | 持倉所屬市場編號（已確認響應值如 `1` 港股、`3` A 股、`100` 美股融資融券，其餘市場請以實際返回為準；與今日/歷史訂單中的 `market` 並非同一枚舉） |
| `positions[].symbol` | string | 證券代碼（不帶市場前綴，如 `00700`、`AAPL`） |
| `positions[].stock_name` | string | 證券名稱 |
| `positions[].qty` | string | 持倉數量（十進制數字字符串，空倉為負，如 `"-50"`） |
| `positions[].qty_avbl` | string | 可用數量（十進制數字字符串，空倉為負，如 `"-50"`） |
| `positions[].cost_price` | string | 成本價（十進制數字字符串） |
| `positions[].buy_avg_price` | string | 平均買入價（十進制數字字符串） |
| `positions[].cur_price` | string | 當前價（十進制數字字符串） |
| `positions[].mv` | string | 持倉市值（十進制數字字符串，空倉為負，如 `"-4250.00"`） |
| `positions[].profit` | string | 盈虧金額（十進制數字字符串） |
| `positions[].profit_ratio` | string | 盈虧比例（十進制數字字符串，百分數形式，如 `"2.27"` 表示 `2.27%`） |
| `positions[].unrealized_profit` | string / null | 未實現盈虧（十進制數字字符串；無數據時為 null） |
| `positions[].realized_profit` | string / null | 已實現盈虧（十進制數字字符串；無數據時為 null） |
| `positions[].today_turnover` | string / null | 今日成交額（十進制數字字符串；無數據時為 null） |
| `positions[].today_buy_qty` | string / null | 今日買入數量（十進制數字字符串；無數據時為 null） |
| `positions[].today_sell_qty` | string / null | 今日賣出數量（十進制數字字符串；無數據時為 null） |
| `positions[].today_buy_turnover` | string / null | 今日買入成交額（十進制數字字符串；無數據時為 null） |
| `positions[].today_buy_avg_price` | string / null | 今日買入均價（十進制數字字符串；無數據時為 null） |
| `positions[].today_sell_turnover` | string / null | 今日賣出成交額（十進制數字字符串；無數據時為 null） |
| `positions[].today_sell_avg_price` | string / null | 今日賣出均價（十進制數字字符串；無數據時為 null） |
| `positions[].today_profit` | string / null | 今日盈虧（十進制數字字符串；無數據時為 null） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "positions": [
      {
        "pstn_id": "200001",
        "pstn_type": 0,
        "market": 100,
        "symbol": "AAPL",
        "stock_name": "Apple",
        "qty": "10",
        "qty_avbl": "10",
        "cost_price": "220.00",
        "buy_avg_price": "220.00",
        "cur_price": "225.00",
        "mv": "2250.00",
        "profit": "50.00",
        "profit_ratio": "2.27",
        "unrealized_profit": null,
        "realized_profit": null,
        "today_turnover": "0",
        "today_buy_qty": null,
        "today_sell_qty": null,
        "today_buy_turnover": null,
        "today_buy_avg_price": null,
        "today_sell_turnover": null,
        "today_sell_avg_price": null,
        "today_profit": null
      },
      {
        "pstn_id": "200002",
        "pstn_type": 1,
        "market": 100,
        "symbol": "FUTU",
        "stock_name": "Futu Holdings Ltd",
        "qty": "-50",
        "qty_avbl": "-50",
        "cost_price": "90.00",
        "buy_avg_price": "90.00",
        "cur_price": "85.00",
        "mv": "-4250.00",
        "profit": "250.00",
        "profit_ratio": "5.56",
        "unrealized_profit": null,
        "realized_profit": null,
        "today_turnover": "0",
        "today_buy_qty": null,
        "today_sell_qty": null,
        "today_buy_turnover": null,
        "today_buy_avg_price": null,
        "today_sell_turnover": null,
        "today_sell_avg_price": null,
        "today_profit": null
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 缺少 `market` 或 `market` 不是合法整數 |
| -5 | backend_biz_error | `acc_id` 不存在或業務處理失敗（部分市場組合下 `market` 與賬戶不符也可能返回此錯誤） |
| -5 | internal_error | 無法解析用戶歸屬地或內部調用異常 |
| -9 | permission_denied | 當前訪問策略拒絕 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | quota_unavailable | 限頻服務暫不可用 |
