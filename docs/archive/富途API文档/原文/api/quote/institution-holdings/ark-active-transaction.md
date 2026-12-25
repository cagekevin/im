---
title: ARK 主動交易聚合榜
sidebar_position: 10
---

# ARK 主動交易聚合榜

<Badge type="info" text="GET" /> `/api/v1.0/quote/ark-active-transaction`

獲取 ARK 基金主動交易聚合排行榜，按指定週期彙總各標的的淨變動金額與股數（不含逐日收盤價）。支持按變動類型、統計週期、單隻標的及單隻 ARK ETF 篩選，默認按變動金額降序返回，每頁最多 200 條。如需帶披露日與收盤價的逐條明細，請使用 `/api/v1.0/quote/ark-active-transaction-query`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `holding_type` | string | 查詢 | 否 | 變動類型篩選，默認 `INCREASE`；可選 `ALL`（全部）、`INCREASE`（增持）、`DECREASE`（減持）、`NEW`（建倉）、`SOLD_OUT`（清倉），當前傳入 `NEW` 或 `SOLD_OUT` 時按 `ALL` 統計 |
| `cycle_type` | string | 查詢 | 否 | 統計週期，默認 `ONE_DAY`；可選 `ONE_DAY`（近 1 天）、`FIVE_DAY`（近 5 天）、`TEN_DAY`（近 10 天）、`THIRTY_DAY`（近 30 天）、`SIXTY_DAY`（近 60 天） |
| `sort_field` | string | 查詢 | 否 | 排序字段，默認 `CHANGE_AMOUNT`；可選 `CHANGE_AMOUNT`（變動金額）、`SHARES_CHANGE`（變動股數）、`DATE`（日期）、`MARKET_VALUE`（市值）、`WEIGHT`（佔比）、`SHARES`（持倉數量） |
| `sort_dir` | string | 查詢 | 否 | 排序方向，默認 `DESCENDING`（降序，淨買入在前）；可選 `ASCENDING`（升序） |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 50，範圍 1~200 |
| `page_flag` | string | 查詢 | 否 | 分頁遊標（整數偏移量字符串），最長 20 字符；首頁不傳或傳空串，下一頁回傳上頁響應中的 `pagination.page_flag`，當 `pagination.completed` 為 `true` 時停止翻頁 |
| `code` | string | 查詢 | 否 | 過濾單隻標的，格式 `MARKET.CODE`（如 `US.TSLA`），最長 32 字符；不傳或為空時不限標的 |
| `fund` | string | 查詢 | 否 | 過濾單隻 ARK ETF 代碼，格式 `MARKET.CODE`（如 `US.ARKK`），最長 32 字符；不傳或為空時返回全部 ARK 基金合計 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/ark-active-transaction?cycle_type=FIVE_DAY&holding_type=INCREASE&page_size=20" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 主動交易聚合記錄列表；無數據時為空數組 |
| `items[].code` | string | 標的代碼，格式 `MARKET.CODE`（如 `US.TSLA`）；未匹配標的主數據時回退原始代碼或名稱 |
| `items[].name` | string | 標的名稱；未匹配標的主數據時回退原始名稱或代碼 |
| `items[].holding_type` | string | 變動類型：`INCREASE`（增持）、`DECREASE`（減持）、`NEW`（建倉）、`SOLD_OUT`（清倉）、`POSITION`（持倉）、`UNKNOWN`（未知） |
| `items[].change_amount` | string | 淨變動金額，單位美元，十進制數字字符串（正數為淨買入，負數為淨賣出） |
| `items[].change_shares` | string | 淨變動股數，十進制整數字符串（正數為增持，負數為減持） |
| `update_time` | integer | 數據更新時間，Unix 微秒時間戳 |
| `update_date` | string | 數據更新日期，格式 `YYYY-MM-DD`（美東時區） |
| `max_abs_value_change` | string | 當前篩選條件下的變動金額絕對值最大值，單位美元，十進制數字字符串；無數據時為 `"0"` |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `completed` | boolean | 是否已到末頁；僅在為 `true` 時停止翻頁 |
| `page_flag` | string | 下一頁分頁遊標；`completed` 為 `false` 時回傳給下一次請求的 `page_flag`，末頁為空串 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "code": "US.ANT",
        "name": "Anthropic",
        "holding_type": "INCREASE",
        "change_amount": "153619695",
        "change_shares": "1640950"
      },
      {
        "code": "US.SPCX",
        "name": "SpaceX",
        "holding_type": "INCREASE",
        "change_amount": "74354918",
        "change_shares": "553506"
      }
    ],
    "update_time": 1795132800000000,
    "update_date": "2026-11-19",
    "max_abs_value_change": "153619695"
  },
  "pagination": {
    "completed": true,
    "page_flag": ""
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數不合法，例如枚舉值非法、`page_size` 超出 1~200、或 `code` / `fund` 不是 `MARKET.CODE` 格式 |
| -5 | backend_biz_error / internal_error | 服務調用異常，或傳入非整數 `page_flag` |
| -7 | invalid_symbol | `code` 或 `fund` 標的代碼不存在 |
| -11 | rate_limited | 請求頻率超出限制，按 `Retry-After` 秒數等待後再請求 |
