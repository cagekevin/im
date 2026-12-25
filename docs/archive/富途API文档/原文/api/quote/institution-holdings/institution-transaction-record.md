---
title: 機構個股持倉變動
sidebar_position: 9
---

# 機構個股持倉變動

<Badge type="info" text="GET" /> `/api/v1.0/quote/institution/transaction-record`

查詢指定機構在單隻股票上最多 10 個報告期的持倉變動記錄與對應股價，包含報告期起止日期、對應股價及持股變動指標。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `institution_id` | integer | 查詢 | 是 | 機構 ID，最小值為 `1`，如 `255251` |
| `code` | string | 查詢 | 是 | 標的代碼，格式 `MARKET.CODE`，最多 32 字節，如 `US.AAPL`、`US.TSLA` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/institution/transaction-record?institution_id=255251&code=US.AAPL" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 最多 10 個報告期的持倉與對應股價記錄列表（可能包含尚未結束或暫無持倉數據的報告期）；無數據時為空數組 |
| `items[].period_id` | integer | 報告期序號 ID |
| `items[].start_date` | string | 報告期起始日期，格式 `YYYY-MM-DD`（UTC）；無日期時為空串 |
| `items[].end_date` | string | 報告期結束日期，格式 `YYYY-MM-DD`（UTC）；無日期時為空串 |
| `items[].kline_price` | number | 對應報告期股票價格（標的上市貨幣；已結束報告期通常為期末收盤價，尚未結束報告期非最終收盤價） |
| `items[].share_held` | string | 報告期末持股數量（股，十進制整數字符串）；未持有或當期無持倉數據時為 `"0"` |
| `items[].change_shares` | string | 當期持股變動股數（股，十進制整數字符串，正為增持，負為減持）；無變動或當期無數據時為 `"0"` |
| `items[].change_value` | string | 當期持倉變動金額（上市貨幣，元，十進制數字字符串）；無變動或當期無數據時為 `"0"` |
| `items[].portfolio_pct` | number | 期末持股佔該股總股本比例，百分數；未持有或當期無持倉數據時為 `0`（接口沿用了 `portfolio_pct` 字段名，並非佔機構組合市值比例） |
| `items[].change_pct` | number | 持股變動比例（百分數，如 `-0.6615` 表示 `-0.6615%`）；請直接使用接口返回值，勿用相鄰報告期的 `portfolio_pct` 相減推算；無變動或當期無數據時為 `0` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "change_pct": -0.6615,
        "change_shares": "-100000000",
        "change_value": "-23106700000",
        "end_date": "2024-09-29",
        "kline_price": 230.891635658,
        "period_id": 83,
        "portfolio_pct": 1.9845,
        "share_held": "300000000",
        "start_date": "2024-06-30"
      },
      {
        "change_pct": 0,
        "change_shares": "0",
        "change_value": "0",
        "end_date": "2024-12-30",
        "kline_price": 248.42702667,
        "period_id": 84,
        "portfolio_pct": 0,
        "share_held": "0",
        "start_date": "2024-09-30"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 缺少必填參數、`institution_id` 小於 1，或 `code` 格式不合法 |
| -7 | invalid_symbol | `code` 對應的標的未找到 |
| -5 | backend_biz_error / internal_error | 後端服務或處理異常 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 本接口的 `portfolio_pct` 按**佔該股總股本比例**返回（非佔機構組合權重）；`change_pct` 為獨立返回的持股變動比例，請直接使用返回值，勿用前後期 `portfolio_pct` 相減推算。查詢機構組合權重請使用 [機構持股列表](./institution-holding-list)。
- 列表可能包含尚未結束或暫無持倉數據的報告期，缺失的持股量、變動股數、變動金額及比例會被填充為 `"0"` 或 `0`，零值不能單獨用於判斷未持有、清倉或無變動。
