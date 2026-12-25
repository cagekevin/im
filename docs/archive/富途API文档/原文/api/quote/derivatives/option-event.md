---
title: 期權大單/異動列表
sidebar_position: 18
---

# 期權大單/異動列表

<Badge type="info" text="GET" /> `/api/v1.0/quote/option-event`

查詢期權大單及異動成交列表，支持 `US_SECURITY`、`US_INDEX`、`HK_SECURITY`、`HK_INDEX` 四個市場，並支持按標的 `code` 過濾。返回成交時間、買賣方向、價量額、合約與標的信息、行權價、到期日、隱含波動率及希臘字母值；`page_size` 默認 50、最大 300，需登錄且具備對應市場期權實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `option_market` | string | 查詢 | 是 | 期權市場，可選 `US_SECURITY`、`US_INDEX`、`HK_SECURITY`、`HK_INDEX` |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 50，範圍 1~300 |
| `page_flag` | string | 查詢 | 否 | 翻頁遊標；首頁不傳或傳空串，下一頁回傳上一頁響應中的 `pagination.page_flag`，最長 256 字節 |
| `code` | string | 查詢 | 否 | 可選標的代碼過濾，格式為 `MARKET.CODE`，如 `US.TSLA`，最長 64 字節 |
| `sort_field` | string | 查詢 | 否 | 排序字段：`TIME`（成交時間，默認）、`VOLUME`（單筆成交量）、`TURNOVER`（單筆成交額）、`IV`（隱含波動率），見[命名詞典](../naming-dictionary#option-event-sort-field) |
| `is_asc` | boolean | 查詢 | 否 | 是否升序：`false` 為降序（默認），`true` 為升序 |

服務端先對所有匹配記錄排序，再按 `page_flag` 分頁。續頁時保持篩選條件、`sort_field` 和 `is_asc` 不變；更改篩選條件或排序時清空 `page_flag`，從首頁重新查詢。

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/option-event?option_market=US_SECURITY&code=US.TLT&sort_field=VOLUME&is_asc=false&page_size=1" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `events` | object[] | 大單/異動成交事件列表；無數據時為空數組 |
| `events[].option` | string | 期權合約代碼；無對應合約代碼時為空串 |
| `events[].owner` | string | 標的代碼；無對應標的代碼時為空串 |
| `events[].symbol` | string | 標的展示代碼（純代碼，如 `TLT`）；無數據時為 `null` |
| `events[].fill_timestamp` | integer | 成交時間戳，Unix 微秒 |
| `events[].ticker_type` | string | 成交方向：`BUY`（買方主動）、`SELL`（賣方主動）、`NEUTRAL`（中性） |
| `events[].price` | string | 成交價（十進制數字字符串） |
| `events[].volume` | string | 本筆成交量（張，十進制數字字符串） |
| `events[].turnover` | string | 本筆成交額（十進制數字字符串） |
| `events[].option_type` | string | 期權方向：`CALL`（看漲）、`PUT`（看跌）、`UNKNOWN`（未知） |
| `events[].strike_price` | string | 行權價（十進制數字字符串） |
| `events[].strike_timestamp` | integer | 到期日時間戳，Unix 微秒 |
| `events[].dte` | integer | 距到期天數 |
| `events[].underlying_price` | string | 成交時標的價格（十進制數字字符串） |
| `events[].otm` | number | 價外比率，百分數（負值表示價內） |
| `events[].bid_price` | string | 買一價（十進制數字字符串） |
| `events[].ask_price` | string | 賣一價（十進制數字字符串） |
| `events[].iv` | number | 隱含波動率，百分數 |
| `events[].total_volume` | string | 合約當日累計成交量（張，十進制數字字符串） |
| `events[].total_open_interest` | string | 合約當日持倉量（張，十進制數字字符串） |
| `events[].vo_ratio` | string | 量倉比，百分數（十進制數字字符串，如 `"408.097"` 表示 `408.097%`） |
| `events[].delta` | number | Delta 希臘字母值 |
| `events[].gamma` | number | Gamma 希臘字母值 |
| `events[].vega` | number | Vega 希臘字母值 |
| `events[].theta` | number | Theta 希臘字母值 |
| `events[].rho` | number | Rho 希臘字母值 |
| `update_timestamp` | integer | 列表更新時間戳，Unix 微秒 |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `completed` | boolean | 是否已到末頁；僅在為 `true` 時停止翻頁 |
| `page_flag` | string | 下一頁遊標；`completed` 為 `false` 時回傳為下一次請求的 `page_flag`，末頁為空串 |
| `total` | integer | 命中事件總數 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "events": [
      {
        "option": "US.TLT261127C81500",
        "owner": "US.TLT",
        "symbol": "TLT",
        "fill_timestamp": 1795209256000000,
        "ticker_type": "SELL",
        "price": "0.43",
        "volume": "4201",
        "turnover": "180643",
        "option_type": "CALL",
        "strike_price": "81.5",
        "strike_timestamp": 1795755600000000,
        "dte": 5,
        "underlying_price": "81.35",
        "otm": 0.184,
        "bid_price": "0.43",
        "ask_price": "0.45",
        "iv": 10.818,
        "total_volume": "37496",
        "total_open_interest": "9188",
        "vo_ratio": "408.097",
        "delta": 0.477819667,
        "gamma": 0.329738573,
        "vega": 0.044477729,
        "theta": -0.040760046,
        "rho": 0.007239047
      }
    ],
    "update_timestamp": 1795209842000000
  },
  "pagination": {
    "page_flag": "",
    "completed": true,
    "total": 1
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如 `page_size` 超出範圍、`code` 格式非 `MARKET.CODE`、`sort_field` 不在允許範圍內或 `is_asc` 不是布爾值 |
| -7 | invalid_symbol | 傳入的 `code` 不存在 |
| -8 | unsupported | 不支持的 `option_market` 或 `code` 所屬市場 |
| -9 | permission_denied | 未登錄或未開通對應市場期權實時行情權限 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數等待後再請求 |
