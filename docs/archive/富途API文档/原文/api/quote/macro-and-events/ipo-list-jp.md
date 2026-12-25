---
title: 日股新股
sidebar_position: 16
---

# 日股新股

<Badge type="info" text="GET" /> `/api/v1.0/quote/ipo-list/jp`

獲取全部待上市日股近期新股 IPO 列表，包含招股價區間、公開發行量、ISIN 及申購日期等，不含已完成交易的歷史 IPO；不支持按認購狀態篩選。無需實時行情權限。

## 請求參數

無請求參數。

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/ipo-list/jp" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

`data` 為對象數組，以下為數組元素字段（無記錄時返回 `[]`）。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `[].code` | string | 股票代碼，格式 `JP.CODE`，如 `JP.664A` |
| `[].name` | string | 英文名稱 |
| `[].sc_name` | string | 簡體中文名稱 |
| `[].tc_name` | string | 繁體中文名稱 |
| `[].list_time` | string | 上市日期字符串（按 UTC 格式化），格式 `YYYY-MM-DD`；無數據時為空串 `""` |
| `[].list_timestamp` | integer | 上市時間，Unix 微秒時間戳；無數據時為 `0` |
| `[].ipo_price_min` | number | 招股價區間下限（JPY）；未定價或無數據時為 `0` |
| `[].ipo_price_max` | number | 招股價區間上限（JPY）；未定價或無數據時為 `0` |
| `[].issue_size` | integer | 公開發行量（股）；無數據時為 `0` |
| `[].issued_shares` | string | 本次 IPO 前已發行股本（股，十進制數字字符串）；無數據時為 `"0"` |
| `[].lot_size` | integer | 每手股數；無數據時為 `0` |
| `[].isin` | string | ISIN 國際證券識別碼；無數據時為空串 `""` |
| `[].industry` | string | 行業板塊名稱；無數據時為空串 `""` |
| `[].market_segment` | string | 上市板塊（如 `Prime`、`Standard`、`Growth`）；無數據時為空串 `""` |
| `[].apply_start_timestamp` | integer | 申購開始時間，Unix 微秒時間戳；無數據時為 `0` |
| `[].apply_end_timestamp` | integer | 申購截止時間，Unix 微秒時間戳；無數據時為 `0` |
| `[].lucky_timestamp` | integer | 中籤公佈時間，Unix 微秒時間戳；無數據時為 `0` |
| `[].draw_timestamp` | integer | 抽籤時間，Unix 微秒時間戳；無數據時為 `0` |
| `[].is_subscribe_status` | boolean | 當前是否處於可申購狀態（當前時間位於申購起止時間區間內） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": [
    {
      "apply_end_timestamp": 1795100400000000,
      "apply_start_timestamp": 1794841200000000,
      "code": "JP.664A",
      "draw_timestamp": 0,
      "industry": "Information & Communication",
      "ipo_price_max": 1620,
      "ipo_price_min": 1620,
      "is_subscribe_status": false,
      "isin": "JP3623600008",
      "issue_size": 617300,
      "issued_shares": "9778320",
      "list_time": "2026-11-24",
      "list_timestamp": 1795532400000000,
      "lot_size": 100,
      "lucky_timestamp": 0,
      "market_segment": "Growth",
      "name": "TOKIUM Inc.",
      "sc_name": "TOKIUM Inc.",
      "tc_name": "TOKIUM Inc."
    }
  ]
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 查詢其他市場近期新股列表，請使用對應市場接口：港股 `GET /api/v1.0/quote/ipo-list/hk`、美股 `GET /api/v1.0/quote/ipo-list/us`、A 股 `GET /api/v1.0/quote/ipo-list/cn`、新加坡 `GET /api/v1.0/quote/ipo-list/sg`、馬來西亞 `GET /api/v1.0/quote/ipo-list/my`。
