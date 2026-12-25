---
title: 指定市場的機構持倉列表
sidebar_position: 4
---

# 指定市場的機構持倉列表

<Badge type="info" text="GET" /> `/api/v1.0/quote/institution/list`

獲取指定市場最新季度披露的機構持倉列表，支持按持倉市值、市值變動或持股只數排序、按機構名稱模糊搜索與分頁查詢。支持 `HK`、`US`、`SG`、`JP`、`AU`、`CA`、`MY`、`KR` 市場。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `market` | string | 查詢 | 是 | 市場代碼，可選 `HK`、`US`、`SG`、`JP`、`AU`、`CA`、`MY`、`KR` |
| `name` | string | 查詢 | 否 | 機構名稱搜索關鍵字，最多 64 字節；傳入後按名稱搜索，取代默認最新季度榜單 |
| `sort_field` | string | 查詢 | 否 | 排序字段，默認 `POSITION_VALUE`（持倉市值）；可選 `POSITION_VALUE`、`POSITION_VALUE_CHANGE`、`POSITION_COUNT`、`POSITION_COUNT_CHANGE` |
| `sort_dir` | string | 查詢 | 否 | 排序方向，默認 `DESCENDING`（降序）；可選 `DESCENDING`、`ASCENDING` |
| `page_flag` | string | 查詢 | 否 | 翻頁遊標；首頁不傳或傳空串，下一頁回傳上一頁響應中的 `pagination.page_flag`，最多 64 字節 |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 20，範圍 1~200 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/institution/list?market=US&page_size=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 機構持倉概覽列表；無數據時為空數組 |
| `items[].institution_id` | integer | 機構 ID |
| `items[].institution_name` | string | 機構名稱（存在多語言名稱時優先返回簡體中文） |
| `items[].position_value` | string | 最新披露持倉市值（上市貨幣，元，十進制數字字符串） |
| `items[].position_value_change` | string | 持倉市值較上期變動（上市貨幣，元，十進制數字字符串） |
| `items[].position_count` | integer | 最新持股只數 |
| `items[].position_count_change` | integer | 持股只數較上期變動 |
| `items[].disclosure_date` | string | 披露日期，格式 `YYYY-MM-DD`（時區隨請求的 `market`）；無數據時為空串 |
| `items[].currency` | string | 市值幣種代碼，如 `USD`、`HKD`；缺失時可能為 `null` |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `page_flag` | string | 下一頁遊標；`completed` 為 `false` 時回傳為下一次請求的 `page_flag`，末頁為空串 |
| `completed` | boolean | 是否已到末頁；僅在為 `true` 時停止翻頁 |
| `total` | integer | 符合條件的機構總數；傳入 `name` 按名稱搜索時為 `0` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "institution_id": 403413,
        "institution_name": "贝莱德",
        "position_value": "6547589024756.372",
        "position_value_change": "8433980453.571",
        "position_count": 4454,
        "position_count_change": 64,
        "disclosure_date": "2026-11-19",
        "currency": "USD"
      },
      {
        "institution_id": 1951572549,
        "institution_name": "Vanguard Capital Management, LLC",
        "position_value": "5050719087769.321",
        "position_value_change": "28166650830.542",
        "position_count": 4337,
        "position_count_change": 68,
        "disclosure_date": "2026-11-13",
        "currency": "USD"
      }
    ]
  },
  "pagination": {
    "page_flag": "20",
    "completed": false,
    "total": 16928
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 缺少必填參數 `market`，或參數取值、範圍不合法 |
| -5 | backend_biz_error / internal_error | 遊標 `page_flag` 非合法整數或後端服務異常 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 查詢單家機構的持倉概況可使用 [機構持倉概況](./institution-profile)，查詢具體持股明細可使用 [機構持股列表](./institution-holding-list)。
- 傳入 `name` 按名稱搜索時，分頁字段 `pagination.total` 固定返回 `0`，需以 `pagination.completed` 判斷是否末頁。
