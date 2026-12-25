---
title: ARK 基金持倉列表
sidebar_position: 12
---

# ARK 基金持倉列表

<Badge type="info" text="GET" /> `/api/v1.0/quote/ark-fund-holding`

獲取 ARK 基金持倉及變動列表，支持按持倉、增持、減持、建倉或清倉分類篩選（選擇 `POSITION` 時忽略 `cycle_type`），支持近 1/5/10/30/60 日變動週期、單隻 ARK ETF 過濾及遊標分頁，每頁最多 200 條。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `holding_type` | string | 查詢 | 否 | 持倉分類，默認 `POSITION`；可選 `POSITION`（當前持倉）、`INCREASE`（增持）、`DECREASE`（減持）、`NEW`（建倉）、`SOLD_OUT`（清倉） |
| `cycle_type` | string | 查詢 | 否 | 變動週期，默認 `ONE_DAY`（`holding_type=POSITION` 時忽略）；可選 `ONE_DAY`（近 1 天）、`FIVE_DAY`（近 5 天）、`TEN_DAY`（近 10 天）、`THIRTY_DAY`（近 30 天）、`SIXTY_DAY`（近 60 天） |
| `sort_field` | string | 查詢 | 否 | 排序字段，默認 `SHARES`；可選 `SHARES`（持倉股數）、`WEIGHT_CHANGE`（佔比變動）、`SHARES_CHANGE`（持倉變動）、`MARKET_VALUE`（持倉市值）、`WEIGHT`（ETF 持倉佔比） |
| `sort_dir` | string | 查詢 | 否 | 排序方向，默認 `DESCENDING`（降序）；可選 `ASCENDING`（升序） |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 20，範圍 1~200 |
| `page_flag` | string | 查詢 | 否 | 分頁遊標（整數偏移量字符串），最長 20 字符；首頁不傳或傳空串，下一頁回傳上頁響應中的 `pagination.page_flag`，當 `pagination.completed` 為 `true` 時停止翻頁 |
| `fund` | string | 查詢 | 否 | 過濾單隻 ARK ETF 代碼，格式 `MARKET.CODE`（如 `US.ARKK`、`US.ARKW`、`US.ARKG`、`US.ARKQ`、`US.ARKF`、`US.ARKX`），最長 32 字符；不傳或為空時返回全部 ARK 基金合計 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/ark-fund-holding?holding_type=POSITION&page_size=20" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 持倉標的信息列表；無數據時為空數組 |
| `items[].code` | string | 標的代碼，格式 `MARKET.CODE`（如 `US.TSLA`）；未匹配標的主數據的貨幣基金、現金或未上市標的回退原始代碼或名稱 |
| `items[].name` | string | 標的名稱；未匹配標的主數據時回退原始代碼或名稱 |
| `items[].shares` | string | 持倉數量（股），十進制整數字符串；部分記錄（如清倉項）無此值時省略 |
| `items[].shares_change` | string | 持倉數量變動（股），十進制整數字符串（正數為增持，負數為減持）；無此值時省略 |
| `items[].market_value` | string | 持倉市值，單位美元，十進制數字字符串；無此值時省略 |
| `items[].weight` | number | 持倉佔比，百分數（如 `4.49` 表示 `4.49%`）；無此值時省略 |
| `items[].weight_change` | number | 持倉佔比變動，百分數（如 `0.73` 表示增加 `0.73%`）；無此值時省略 |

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
        "code": "US.ACHR",
        "name": "Archer Aviation",
        "shares": "99403773",
        "shares_change": "28232265",
        "market_value": "318092073.6",
        "weight": 1.15,
        "weight_change": 0.14
      },
      {
        "code": "US.RXRX",
        "name": "Recursion Pharmaceuticals",
        "shares": "71601208",
        "shares_change": "-1442336",
        "market_value": "194755285.76",
        "weight": 0.7,
        "weight_change": -0.21
      }
    ]
  },
  "pagination": {
    "completed": false,
    "page_flag": "20"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數不合法，例如枚舉值非法、`page_size` 超出 1~200、或 `fund` 不是 `MARKET.CODE` 格式 |
| -5 | backend_biz_error / internal_error | 服務調用異常，或傳入非整數 `page_flag` |
| -7 | invalid_symbol | `fund` 標的代碼不存在 |
| -11 | rate_limited | 請求頻率超出限制，按 `Retry-After` 秒數等待後再請求 |
