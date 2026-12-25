---
title: 最大可買可賣
sidebar_position: 6
---

# 最大可買可賣

<Badge type="info" text="GET" /> `/api/v1.0/sim-trade/{acc_id}/max-buy-sell`

獲取指定模擬交易賬戶和標的的最大可買、可賣、可賣空、需補回數量及期貨初始保證金要求。需登錄用戶認證，所需權限範圍：`trade:read`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `acc_id` | string | 路徑 | 是 | 模擬交易業務賬戶 ID（完整 64 位數字字符串） |
| `market` | integer | 查詢 | 是 | 賬戶市場 ID，必須與 `acc_id` 對應賬戶的 `market_id` 一致（如 `1` 港股、`100` 美股融資融券） |
| `symbol` | string | 查詢 | 是 | 證券代碼，支持 `MARKET.CODE`（如 `US.AAPL`、`US.AAPL261120C275000`）或不帶前綴的代碼（如 `AAPL`、`00700`） |
| `order_type` | integer | 查詢 | 是 | 訂單類型：`1` 限價單、`3` 市價單 |
| `price` | string | 查詢 | 否 | 委託價格（十進制數字字符串；限價單建議傳入，部分市場未傳時可買數量返回 `"0"`；市價單可不傳） |
| `order_id` | string | 查詢 | 否 | 改單試算時傳原訂單 ID |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/sim-trade/10000001/max-buy-sell?market=100&symbol=US.AAPL&order_type=1&price=200" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `max_cash_buy_qty_round_lot` | string | 按整手計算的現金最大可買股數（十進制數字字符串） |
| `max_margin_buy_qty_round_lot` | string / null | 按整手計算的現金加融資最大可買股數（十進制數字字符串；非融資賬戶為 null） |
| `max_sell_qty_round_lot` | string | 按整手計算的多倉最大可賣股數（十進制數字字符串） |
| `max_sell_short_qty` | string | 最大可賣空股數（十進制數字字符串） |
| `max_buy_back_qty` | string | 賣空需補回股數（十進制數字字符串） |
| `required_im_long` | string / null | 期貨多頭開倉初始保證金要求（十進制數字字符串；非期貨賬戶為 null） |
| `required_im_short` | string / null | 期貨空頭開倉初始保證金要求（十進制數字字符串；非期貨賬戶為 null） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "max_cash_buy_qty_round_lot": "5000",
    "max_margin_buy_qty_round_lot": "10000",
    "max_sell_qty_round_lot": "10",
    "max_sell_short_qty": "0",
    "max_buy_back_qty": "0",
    "required_im_long": null,
    "required_im_short": null
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 缺少必填參數、`market` 或 `order_type` 類型錯誤或取值不在允許範圍 |
| -5 | backend_biz_error | `acc_id` 不存在、`market` 與賬戶不匹配、代碼無效或業務處理失敗 |
| -5 | internal_error | 無法解析用戶歸屬地或內部調用異常 |
| -9 | permission_denied | 當前訪問策略拒絕 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | quota_unavailable | 限頻服務暫不可用 |
