---
title: "期貨季節性"
sidebar_position: 12
---

# 期貨季節性

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/future/seasonal`

獲取期貨合約各年份及歷史均值的季節性價格序列，支持按月（`MONTH`）或按日（`DAY`）粒度查詢。無數據或非期貨標的時返回空列表。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 期貨代碼，格式 `MARKET.CODE`，如 `US.CLmain`（傳具體月份合約時按所屬品種主連查詢） |
| `period` | string | 查詢 | 否 | 季節性時間粒度，默認 `MONTH`。可選 `MONTH`（按月，每年 12 點）或 `DAY`（按日，每年最多 366 點） |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.CLmain/future/seasonal?period=MONTH" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 按年份分組的季節性序列列表（含最近多年及一組歷史均值）；無數據時為空數組 |
| `items[].year` | integer | 所屬公曆年份（如 2026）；歷史均值組省略該字段 |
| `items[].points` | object[] | 該年或歷史均值的時點列表，按時間倒序排列 |
| `items[].points[].timestamp` | integer | 時點時間戳，Unix 秒（東八區 00:00:00 對齊；歷史均值組使用基準閏年 1972 年對應月日時間戳） |
| `items[].points[].close` | string | 收盤價（合約報價貨幣計價的十進制數字字符串）；尚未發生或缺失時省略 |
| `items[].points[].prev_close` | string | 上一時點收盤價（十進制數字字符串）；尚未發生或缺失時省略 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "year": 2026,
        "points": [
          {
            "timestamp": 1796054400
          },
          {
            "timestamp": 1793462400,
            "close": "82.85",
            "prev_close": "102.95"
          }
        ]
      },
      {
        "points": [
          {
            "timestamp": 91987200,
            "close": "70.28",
            "prev_close": "70.6825"
          },
          {
            "timestamp": 89395200,
            "close": "73.116",
            "prev_close": "80.384"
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
| -3 | invalid_parameter | `symbol` 格式不合法或 `period` 不在 `DAY`、`MONTH` 範圍內 |
| -5 | backend_biz_error / internal_error | 數據查詢或處理異常 |
| -7 | invalid_symbol | `symbol` 對應的標的不存在 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 當年尚未到達的月份或日期仍會保留時間佔位點，但省略 `close` 和 `prev_close`。
- 歷史均值組不返回 `year` 字段，`timestamp` 映射到 1972 年（閏年）對應月日以便跨年對齊（例如 `63043200` 對應 1972-01-01 00:00:00+08:00）。
- 若 `symbol` 為非期貨合法代碼，`items` 返回空數組 `[]`。
