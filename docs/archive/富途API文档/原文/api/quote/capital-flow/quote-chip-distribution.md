---
title: 個股籌碼分佈
sidebar_position: 19
---

# 個股籌碼分佈

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/chip-distribution`

獲取標的的日線籌碼分佈，包括價格-持倉量直方圖、獲利比例、平均成本及 70%/90% 籌碼成本區間。支持 A 股、港股、美股及加密貨幣等主要市場，可按指定日期向前連續查詢最多 20 個週期。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `SH.600519`、`HK.00700`、`US.AAPL`，最長 32 字符 |
| `date` | string | 查詢 | 否 | 查詢截止日期，格式 `yyyy-MM-dd`（按 UTC 0 點截斷，美股等西半球市場當地 0 點晚於同日 UTC 0 點，傳入該日會返回前一交易日及之前的週期）；不傳或傳空串則取最新 |
| `count` | integer | 查詢 | 否 | 自 `date` 向前獲取的週期數，默認 `1`，範圍 1~20 |
| `ktype` | integer | 查詢 | 否 | K 線週期，默認 `2`（日 K）。當前線上僅支持 `2`（日 K），傳入其他枚舉值會返回 `-3 invalid_parameter` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/SH.600519/chip-distribution?date=2026-11-20&count=1&ktype=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `update_interval` | integer | 建議刷新間隔（秒），例如 `300` |
| `items` | object[] | 按時間倒序排列的籌碼分佈週期列表；無數據時為空數組 |
| `items[].timestamp` | integer | 該週期對應交易日 0 點，Unix 秒時間戳（市場本地時區） |
| `items[].current_price` | string | 查詢時標的最新價（十進制數字字符串） |
| `items[].avg_cost` | string | 全部籌碼平均成本價；無籌碼統計時省略 |
| `items[].high_avg_cost` | string | 現價上方籌碼均價（套牢盤均價）；為空或無數據時省略 |
| `items[].low_avg_cost` | string | 現價下方籌碼均價（獲利盤均價）；為空或無數據時省略 |
| `items[].profit_ratio` | string | 獲利比例百分數，如 `"92.75"` 表示 `92.75%`；無籌碼統計時省略 |
| `items[].interpretation` | string | 獲利狀態英文解讀說明；為空或無數據時省略 |
| `items[].seventy_begin` | string | 70% 籌碼集中區間下限價；為空或無數據時省略 |
| `items[].seventy_end` | string | 70% 籌碼集中區間上限價；為空或無數據時省略 |
| `items[].ninety_begin` | string | 90% 籌碼集中區間下限價；為空或無數據時省略 |
| `items[].ninety_end` | string | 90% 籌碼集中區間上限價；為空或無數據時省略 |
| `items[].interval_overlap` | string | 70% 與 90% 籌碼區間重合度百分數，如 `"78.62"` 表示 `78.62%`；為空或無數據時省略 |
| `items[].price_precision` | string | 直方圖價位分桶步長，如 `"2"` 表示相鄰柱價位相差 `2`；為空或無數據時省略 |
| `items[].histogram` | object[] | 價格-持倉量直方圖，按價位升序排列；無直方圖數據時為空數組 |
| `items[].histogram[].price` | string | 價位（十進制數字字符串） |
| `items[].histogram[].volume` | integer | 該價位對應的籌碼數量（股） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "update_interval": 300,
    "items": [
      {
        "timestamp": 1795363200,
        "current_price": "1444.84",
        "avg_cost": "1306",
        "high_avg_cost": "1458",
        "low_avg_cost": "1294",
        "profit_ratio": "92.75",
        "interpretation": "risk area, sharp gains in large amount of stocks, need to pay attention to the risk.",
        "seventy_begin": "1220",
        "seventy_end": "1426",
        "ninety_begin": "1188",
        "ninety_end": "1450",
        "interval_overlap": "78.62",
        "price_precision": "2",
        "histogram": [
          {
            "price": "1152",
            "volume": 465284
          },
          {
            "price": "1154",
            "volume": 146092
          }
        ]
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數格式或取值不合法（如 `date` 非合法日曆日、`count` 超出 1~20，或 `ktype` 不為 `2`） |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | 標的代碼不存在 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 參數枚舉聲明包含 `1`（1 分）、`2`（日）、`3`（周）、`4`（月）、`5`（年）、`6`（5 分）、`7`（15 分）、`8`（30 分）、`9`（60 分）、`10`（3 分）、`11`（季），但當前僅 `ktype=2`（日 K）可正常返回數據，傳入其餘週期會返回 `-3 invalid_parameter`。
- 期權等無籌碼數據的標的，會返回僅含 `timestamp`、`current_price`、`high_avg_cost`、`low_avg_cost`、`price_precision` 與空 `histogram` 的記錄，其餘籌碼統計字段省略。
