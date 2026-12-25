---
title: 評級走勢
sidebar_position: 55
---

# 評級走勢

<Badge type="info" text="GET" /> `/api/v1.0/quote/{code}/research/rating-plot`

獲取指定機構或分析師在單個標的上的歷史收盤價走勢點位（最多 500 個點），用於配合評級記錄繪製歷史走勢。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `code` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，例如 `US.AAPL` |
| `uid` | string | 查詢 | 是 | 機構或分析師唯一 ID（例如機構 UUID 或分析師 40 位十六進制 ID） |
| `dimension` | string | 查詢 | 否 | 查詢維度，默認 `INSTITUTION`；可選值：`INSTITUTION`（機構）、`ANALYST`（分析師） |
| `count` | integer | 查詢 | 否 | 返回點位數，默認 `50`，範圍 1~500 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.AAPL/research/rating-plot?uid=f5ec822c-d561-4db3-a09d-a1e71a9a832f&dimension=INSTITUTION&count=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 歷史收盤價走勢點位列表；無數據時為空數組 |
| `items[].timestamp` | integer | 點位時間，Unix 微秒時間戳 |
| `items[].close_price` | string | 該時間點的標的實際收盤價字符串；缺失時為 `"0"` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "close_price": "332.827",
        "timestamp": 1789358400000000
      },
      {
        "close_price": "331.088",
        "timestamp": 1789444800000000
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `code` 格式非法、缺少 `uid`、`dimension` 不在 `INSTITUTION`/`ANALYST` 枚舉內或 `count` 超出 1~500 |
| -5 | backend_biz_error / internal_error | 服務調用異常、超時或 `uid` 無效 |
| -7 | invalid_symbol | 標的代碼不存在 |
| -11 | rate_limited | 請求頻率超出限制 |
