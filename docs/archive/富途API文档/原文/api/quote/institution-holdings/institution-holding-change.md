---
title: 指定機構的持倉變動明細
sidebar_position: 2
---

# 指定機構的持倉變動明細

<Badge type="info" text="GET" /> `/api/v1.0/quote/institution/holding-change`

按變動類型（建倉、清倉、增持、減持）查詢指定機構在指定市場的持倉變動明細，默認返回建倉記錄（`NEW`），支持排序與分頁。支持 `HK`、`US`、`SG`、`JP`、`AU`、`CA`、`MY`、`KR` 市場。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `market` | string | 查詢 | 是 | 市場代碼，可選 `HK`、`US`、`SG`、`JP`、`AU`、`CA`、`MY`、`KR` |
| `institution_id` | integer | 查詢 | 是 | 機構 ID，最小值為 `1` |
| `change_type` | string | 查詢 | 否 | 變動類型，默認 `NEW`（建倉）；可選 `NEW`（建倉）、`SOLD_OUT`（清倉）、`INCREASE`（增持）、`DECREASE`（減持） |
| `sort_field` | string | 查詢 | 否 | 排序字段，默認 `CHANGE_PCT`（變動比例）；可選 `CHANGE_PCT`、`CHANGE_SHARES`、`HOLDING_DATE` |
| `sort_dir` | string | 查詢 | 否 | 排序方向，默認 `DESCENDING`（降序）；可選 `DESCENDING`、`ASCENDING` |
| `page_flag` | string | 查詢 | 否 | 翻頁遊標；首頁不傳或傳空串，下一頁回傳上一頁響應中的 `pagination.page_flag`，最多 64 字節 |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 20，範圍 1~100 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/institution/holding-change?market=US&institution_id=255251&change_type=INCREASE" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 持倉變動明細列表；無數據時為空數組 |
| `items[].code` | string | 標的代碼，格式 `MARKET.CODE`，如 `US.DAL` |
| `items[].name` | string | 標的名稱（優先返回簡體中文名稱，無則回退英文名稱） |
| `items[].portfolio_pct` | number | 期末佔該股總股本比例，百分數（如 `9.8493` 表示機構持有該股總股本的 `9.8493%`；接口沿用了 `portfolio_pct` 字段名，並非佔機構組合市值比例） |
| `items[].change_shares` | string | 變動股數（十進制整數字符串，建倉或增持為正，減持或清倉為負） |
| `items[].change_pct` | number | 持股變動比例（百分數，如 `1.0896` 表示 `1.0896%`）；請直接使用接口返回值，勿用前後期 `portfolio_pct` 相減推算 |
| `items[].holding_date` | string | 持倉日期，格式 `YYYY-MM-DD`（時區隨請求的 `market`）；無數據時為空串 |
| `items[].source` | string | 披露來源，如 `13F`、`Form 4`、`Multiple`、`Aggregated Mutual Funds`；無來源時為空串或 `null` |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `page_flag` | string | 下一頁遊標；`completed` 為 `false` 時回傳為下一次請求的 `page_flag`，末頁為空串 |
| `completed` | boolean | 是否已到末頁；僅在為 `true` 時停止翻頁 |
| `total` | integer | 符合查詢條件的變動記錄總數 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "change_pct": 1.0896,
        "change_shares": "7130000",
        "code": "US.DAL",
        "holding_date": "2026-09-29",
        "name": "达美航空",
        "portfolio_pct": 9.8493,
        "source": "13F"
      },
      {
        "change_pct": 1.0166,
        "change_shares": "2418637",
        "code": "US.LEN",
        "holding_date": "2026-10-01",
        "name": "莱纳建筑",
        "portfolio_pct": 12.1925,
        "source": "Form 4"
      }
    ]
  },
  "pagination": {
    "completed": true,
    "page_flag": "",
    "total": 4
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

- 本接口的 `portfolio_pct` 按**佔該股總股本比例**返回（非佔機構組合權重）；`change_pct` 為獨立返回的持股變動比例，請直接使用返回值，勿用前後期 `portfolio_pct` 相減推算。
- 獲取佔機構投資組合比例與持倉市值明細，請使用 [機構持股列表](./institution-holding-list)。
