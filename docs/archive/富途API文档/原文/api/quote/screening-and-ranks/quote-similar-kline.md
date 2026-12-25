---
title: 相似 K 線
sidebar_position: 29
---

# 相似 K 線

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/similar-kline`

查詢與指定標的近期日 K 線走勢相似的歷史樣本統計，返回匹配樣本總數、後續漲跌分佈、歷史最大漲跌幅以及最相似標的列表與相似度評分。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `US.AAPL`、`HK.00700`、`SH.600519`，最長 32 字符 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.AAPL/similar-kline" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `similar_count` | integer | 匹配到的歷史相似 K 線樣本總數 |
| `up_count` | integer | 後續上漲樣本數 |
| `down_count` | integer | 後續下跌樣本數 |
| `max_up_pct` | number | 相似樣本後續最大漲幅（百分數，如 `6.63` 表示 `+6.63%`） |
| `max_down_pct` | number | 相似樣本後續最大跌幅（百分數，如 `-4.86` 表示 `-4.86%`） |
| `similar_stocks` | object[] | 最相似的歷史標的列表 |
| `similar_stocks[].code` | string | 相似標的代碼，格式 `MARKET.CODE` |
| `similar_stocks[].name` | string | 相似標的名稱 |
| `similar_stocks[].similarity` | number | 相似度評分（百分數，如 `86.006` 表示 `86.006%`） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "similar_count": 100,
    "up_count": 48,
    "down_count": 52,
    "max_up_pct": 6.630305,
    "max_down_pct": -4.8602674,
    "similar_stocks": [
      {
        "code": "US.AKZOY",
        "name": "AKZO NOBEL NV SPON ADS EACH REP 1/3 ORD SHS(R/S)",
        "similarity": 86.006
      },
      {
        "code": "US.AXTA",
        "name": "艾仕得涂料系统",
        "similarity": 84.955
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式非法 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | 標的代碼不存在 |
| -10 | no_data | 該標的暫無可用的相似 K 線數據（如歷史 K 線不足或期權等不支持品類） |
| -11 | rate_limited | 請求頻率超出限制 |
