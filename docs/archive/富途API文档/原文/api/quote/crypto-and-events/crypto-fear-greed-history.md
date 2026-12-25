---
title: 加密貨幣恐貪指數歷史與概覽
sidebar_position: 1
---

# 加密貨幣恐貪指數歷史與概覽

<Badge type="info" text="GET" /> `/api/v1.0/quote/crypto/fear-greed/history`

獲取指定時間範圍內的加密貨幣恐貪指數歷史序列與概覽數據（最新、昨日、上週、上月及區間歷史百分位）。支持 `24H`、`1W`、`1M`、`3M`、`1Y`、`ALL` 六種時間範圍。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `time_range` | string | 查詢 | 否 | 時間範圍，可選 `24H`、`1W`、`1M`、`3M`、`1Y`、`ALL`，默認 `1M` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/crypto/fear-greed/history?time_range=1Y" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 恐貪指數時間序列列表；無數據時為空數組 |
| `items[].timestamp` | integer | 序列時間，Unix 微秒時間戳 |
| `items[].index` | integer | 該時間點的恐貪指數（0~100） |
| `items[].latest_index` | integer | 最新恐貪指數（0~100）；缺失時為 `0` |
| `items[].yesterday_index` | integer | 昨日恐貪指數（0~100）；缺失時為 `0` |
| `items[].last_week_index` | integer | 上週恐貪指數（0~100）；缺失時為 `0` |
| `items[].last_month_index` | integer | 上月恐貪指數（0~100）；缺失時為 `0` |
| `items[].percentile` | number | 最新值在所選時間範圍內的歷史百分位，百分數（如 `2.19` 表示 2.19%）；缺失時為 `0` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "timestamp": 1795392000000000,
        "index": 9,
        "latest_index": 9,
        "yesterday_index": 8,
        "last_week_index": 13,
        "last_month_index": 46,
        "percentile": 2.19
      },
      {
        "timestamp": 1795305600000000,
        "index": 8,
        "latest_index": 9,
        "yesterday_index": 8,
        "last_week_index": 13,
        "last_month_index": 46,
        "percentile": 2.19
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `time_range` 取值不在允許範圍內 |
| -5 | backend_biz_error / internal_error | 服務端業務錯誤或內部調用異常 |
| -9 | permission_denied | 訪問策略拒絕 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | quota_unavailable | 限頻服務暫不可用 |
