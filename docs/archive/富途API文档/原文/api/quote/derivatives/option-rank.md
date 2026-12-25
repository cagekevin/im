---
title: 期權合約排行
sidebar_position: 20
---

# 期權合約排行

<Badge type="info" text="GET" /> `/api/v1.0/quote/option-rank`

查詢期權合約排行列表，支持 `US_SECURITY`、`US_INDEX`、`HK_SECURITY`、`HK_INDEX` 四個市場，默認按成交量（`VOLUME`）降序排列，`page_size` 默認 50、最大 200，支持通過 `trading_date` 查詢歷史榜單。返回合約代碼、名稱、方向、成交量額、持倉與日增減倉、隱含波動率、最新價與買賣盤口及希臘字母值；需登錄且具備對應市場期權實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `option_market` | string | 查詢 | 是 | 期權市場，可選 `US_SECURITY`、`US_INDEX`、`HK_SECURITY`、`HK_INDEX` |
| `sort_type` | string | 查詢 | 否 | 排序字段，默認 `VOLUME`；可選 `VOLUME`、`TURNOVER`、`OI`、`OI_INCREMENT`、`OI_DECREMENT`、`OI_MARKET_CAP`、`CHANGE_RATE`、`IV` |
| `is_asc` | boolean | 查詢 | 否 | 是否升序排列，默認 `false`（降序）；`sort_type` 為 `OI_DECREMENT` 時忽略該參數並按減倉量從大到小排序 |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 50，範圍 1~200 |
| `page_flag` | string | 查詢 | 否 | 翻頁遊標；首頁不傳或傳空串，下一頁回傳上一頁響應中的 `pagination.page_flag`，最長 64 字節 |
| `trading_date` | string | 查詢 | 否 | 交易日，格式 `yyyy-MM-dd`（時區隨目標市場）；不傳則返回最新榜單 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/option-rank?option_market=US_SECURITY&page_size=1" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `ranks` | object[] | 合約排行列表；無數據時為空數組 |
| `ranks[].code` | string | 期權合約代碼，如 `US.SPY261120P695000` |
| `ranks[].name` | string | 期權合約名稱；無數據時為 `null` |
| `ranks[].option_type` | string | 期權方向：`CALL`（看漲）、`PUT`（看跌）、`UNKNOWN`（未知） |
| `ranks[].volume` | string | 成交量（張，十進制數字字符串） |
| `ranks[].turnover` | string | 成交額（十進制數字字符串） |
| `ranks[].open_interest` | string | 持倉量（張，十進制數字字符串） |
| `ranks[].oi_increment` | integer | 日增倉量（張，大於等於 0）；無數據時省略 |
| `ranks[].oi_decrement` | integer | 日減倉量（張，大於等於 0）；無數據時省略 |
| `ranks[].iv` | number | 隱含波動率，百分數；無數據時省略 |
| `ranks[].option_price` | string | 期權最新價（十進制數字字符串） |
| `ranks[].change_rate` | number | 漲跌幅，百分數；無數據時省略 |
| `ranks[].mid_price` | string | 買賣中間價（十進制數字字符串）；無數據時省略 |
| `ranks[].bid_price` | string | 買一價（十進制數字字符串）；無數據時省略 |
| `ranks[].ask_price` | string | 賣一價（十進制數字字符串）；無數據時省略 |
| `ranks[].bid_volume` | string | 買一量（張，十進制數字字符串）；無數據時省略 |
| `ranks[].ask_volume` | string | 賣一量（張，十進制數字字符串）；無數據時省略 |
| `ranks[].delta` | number | Delta 希臘字母值；無數據時省略 |
| `ranks[].gamma` | number | Gamma 希臘字母值；無數據時省略 |
| `ranks[].theta` | number | Theta 希臘字母值；無數據時省略 |
| `ranks[].vega` | number | Vega 希臘字母值；無數據時省略 |
| `ranks[].rho` | number | Rho 希臘字母值；無數據時省略 |
| `trading_date` | string | 實際查詢交易日，格式 `YYYY-MM-DD`（UTC）；無數據時省略 |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `completed` | boolean | 是否已到末頁；僅在為 `true` 時停止翻頁 |
| `page_flag` | string | 下一頁遊標；`completed` 為 `false` 時回傳為下一次請求的 `page_flag`，末頁為空串 |
| `total` | integer | 命中合約總數 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "ranks": [
      {
        "code": "US.SPY261120P695000",
        "name": "SPY 261120 695.00P",
        "option_type": "PUT",
        "volume": "1138457",
        "turnover": "152186742",
        "open_interest": "12657",
        "oi_increment": 702,
        "oi_decrement": 0,
        "iv": 292.36,
        "option_price": "2.22",
        "change_rate": 219.424,
        "mid_price": "2.375",
        "bid_price": "2.3",
        "ask_price": "2.45",
        "bid_volume": "2",
        "ask_volume": "1",
        "delta": -0.78603,
        "gamma": 0.11421,
        "theta": -647.93085,
        "vega": 0.00254,
        "rho": 0
      }
    ],
    "trading_date": "2026-11-20"
  },
  "pagination": {
    "page_flag": "10",
    "completed": false,
    "total": 2142283
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如 `page_size` 超出範圍或 `trading_date` 非合法日期 |
| -9 | permission_denied | 未登錄或未開通對應市場期權實時行情權限 |
| -10 | no_data | 指定條件下無排行數據 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數等待後再請求 |
