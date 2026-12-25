---
title: 機構持股列表
sidebar_position: 3
---

# 機構持股列表

<Badge type="info" text="GET" /> `/api/v1.0/quote/institution/holdings`

獲取指定機構在指定市場的持股列表，支持按變動類型篩選、多維度排序、關鍵詞搜索與分頁查詢。支持 `HK`、`US`、`SG`、`JP`、`AU`、`CA`、`MY`、`KR` 市場。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `market` | string | 查詢 | 是 | 市場代碼，可選 `HK`、`US`、`SG`、`JP`、`AU`、`CA`、`MY`、`KR` |
| `institution_id` | integer | 查詢 | 是 | 機構 ID，最小值為 `1` |
| `change_type` | string | 查詢 | 否 | 變動類型篩選，不傳返回全部持倉；可選 `NEW`（建倉）、`SOLD_OUT`（清倉）、`INCREASE`（增持）、`DECREASE`（減持） |
| `sort_field` | string | 查詢 | 否 | 排序字段，默認 `HOLDING_VALUE`（持股市值）；可選 `HOLDING_VALUE`、`HOLDING_PCT`、`LAST_HOLDING_PCT`、`CHANGE_SHARES`、`CHANGE_PCT`、`PORTFOLIO_PCT`、`INDUSTRY`、`HOLDING_DATE` |
| `sort_dir` | string | 查詢 | 否 | 排序方向，默認 `DESCENDING`（降序）；可選 `DESCENDING`、`ASCENDING` |
| `keyword` | string | 查詢 | 否 | 代碼或名稱搜索關鍵詞，最多 64 字節 |
| `page_flag` | string | 查詢 | 否 | 翻頁遊標；首頁不傳或傳空串，下一頁回傳上一頁響應中的 `pagination.page_flag`，最多 64 字節 |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 20，範圍 1~200 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/institution/holdings?market=US&institution_id=255251&page_size=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 持股明細列表；無數據時為空數組 |
| `items[].code` | string | 標的代碼，格式 `MARKET.CODE`，如 `US.AAPL` |
| `items[].name` | string | 標的名稱（優先返回簡體中文名稱，無則回退英文名稱） |
| `items[].industry_name` | string | 所屬行業名稱；缺失時可能為 `null` |
| `items[].holding_value` | string | 持股市值（`currency` 幣種，元，十進制數字字符串） |
| `items[].holding_pct` | number | 佔該股總股本比例，百分數（如 `1.5683` 表示 `1.5683%`） |
| `items[].last_holding_pct` | number | 上期佔該股總股本比例，百分數 |
| `items[].change_shares` | string | 持股變動股數（十進制整數字符串，正為增持，負為減持） |
| `items[].change_pct` | number | 持股變動比例，百分數 |
| `items[].portfolio_pct` | number | 佔該機構投資組合市值比例，百分數 |
| `items[].holding_date` | string | 持倉日期，格式 `YYYY-MM-DD`（時區隨請求的 `market`）；無數據時為空串 |
| `items[].source` | string | 披露來源，如 `13F`、`Annual Report`、`Exchange Announcement`；缺失時可能為 `null` |
| `items[].currency` | string | 市值幣種代碼，如 `USD`、`HKD`；缺失時可能為 `null` |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `page_flag` | string | 下一頁遊標；`completed` 為 `false` 時回傳為下一次請求的 `page_flag`，末頁為空串 |
| `completed` | boolean | 是否已到末頁；僅在為 `true` 時停止翻頁 |
| `total` | integer | 符合查詢條件的持倉標的數 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "change_pct": 0,
        "change_shares": "0",
        "code": "US.AAPL",
        "currency": "USD",
        "holding_date": "2026-09-29",
        "holding_pct": 1.5683,
        "holding_value": "78075524308.48",
        "industry_name": "Computer",
        "last_holding_pct": 1.5683,
        "name": "苹果",
        "portfolio_pct": 22.7323,
        "source": "13F"
      },
      {
        "change_pct": 0,
        "change_shares": "0",
        "code": "US.AXP",
        "currency": "USD",
        "holding_date": "2026-09-29",
        "holding_pct": 22.6098,
        "holding_value": "45740948190",
        "industry_name": "Non-Bank Financials",
        "last_holding_pct": 22.5947,
        "name": "美国运通",
        "portfolio_pct": 13.3178,
        "source": "13F"
      }
    ]
  },
  "pagination": {
    "completed": false,
    "page_flag": "20",
    "total": 28
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 缺少必填參數，或參數取值、範圍不合法 |
| -5 | backend_biz_error / internal_error | 遊標 `page_flag` 非合法整數或後端服務異常 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 查詢單獨的增減倉/建倉/清倉變動列表可使用 [指定機構的持倉變動明細](./institution-holding-change)。
