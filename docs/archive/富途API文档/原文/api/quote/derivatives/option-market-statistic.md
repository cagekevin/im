---
title: 期權全市場每日成交量或持倉量統計
sidebar_position: 19
---

# 期權全市場每日成交量或持倉量統計

<Badge type="info" text="GET" /> `/api/v1.0/quote/option-market-statistic`

查詢期權全市場每日成交量（`VOLUME`）或持倉量（`OPEN_INTEREST`）統計，支持 `US_SECURITY`、`US_INDEX`、`HK_SECURITY`、`HK_INDEX`。返回各交易日 Call、Put、合計數量及 Put/Call 比值，按交易日降序排列；`begin_time` 與 `end_time` 間隔不超過 365 天，持倉量為延遲披露。需登錄且具備對應市場期權實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `option_market` | string | 查詢 | 是 | 期權市場：`US_SECURITY`（美股股票）、`US_INDEX`（美股指數）、`HK_SECURITY`（港股股票）、`HK_INDEX`（港股指數） |
| `data_type` | string | 查詢 | 是 | 統計類型：`VOLUME`（成交量）、`OPEN_INTEREST`（持倉量，延遲披露） |
| `begin_time` | string | 查詢 | 是 | 開始日期，格式 `yyyy-MM-dd`，時區隨目標市場 |
| `end_time` | string | 查詢 | 是 | 結束日期，格式 `yyyy-MM-dd`，須不早於 `begin_time` 且間隔不超過 365 天，時區隨目標市場 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/option-market-statistic?option_market=US_SECURITY&data_type=VOLUME&begin_time=2026-08-18&end_time=2026-09-18" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `statistics` | object[] | 按交易日降序排列的每日統計列表；無數據時為空數組 |
| `statistics[].time` | string | 交易日，格式 `YYYY-MM-DD`（按目標市場當地時區） |
| `statistics[].timestamp` | integer | 交易日時間戳，Unix 微秒 |
| `statistics[].call_value` | string | 看漲期權（Call）合計成交量或持倉量（張，十進制數字字符串） |
| `statistics[].put_value` | string | 看跌期權（Put）合計成交量或持倉量（張，十進制數字字符串） |
| `statistics[].total_value` | string | Call 與 Put 總合計（張，十進制數字字符串） |
| `statistics[].ratio` | string | Put/Call 比值（十進制數字字符串）；Call 為 0 時返回 `"0"` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "statistics": [
      {
        "time": "2026-09-18",
        "timestamp": 1789704000000000,
        "call_value": "41598631",
        "put_value": "29401003",
        "total_value": "70999634",
        "ratio": "0.706778139"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如日期格式非 `yyyy-MM-dd`、`end_time` 早於 `begin_time` 或跨度超過 365 天 |
| -9 | permission_denied | 未登錄或未開通對應市場期權實時行情權限 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數等待後再請求 |
