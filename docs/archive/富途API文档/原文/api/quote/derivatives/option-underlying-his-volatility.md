---
title: 期權標的波動率歷史
sidebar_position: 30
---

# 期權標的波動率歷史

<Badge type="info" text="GET" /> `/api/v1.0/quote/{code}/option-underlying-his-volatility`

查詢單個正股或指數標的的每日隱含波動率（IV）與歷史波動率（HV）歷史序列，按交易日降序返回。實時行情接口，需要登錄且具備對應市場實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `code` | string | 路徑 | 是 | 標的代碼（正股或指數），格式 `MARKET.CODE`，不超過 64 字節，如 `US.AAPL` / `HK.00700` / `HK.800000` |
| `count` | integer | 查詢 | 否 | 返回條數，默認 `60`，範圍 `1~260` |
| `end_time` | string | 查詢 | 否 | 結束日期（含），格式 `YYYY-MM-DD`，按標的市場時區解析；不傳則拉取最新交易日數據 |
| `index_option_type` | integer | 查詢 | 否 | 港股恒指/國指等指數期權類型，非負整數，普通正股不傳 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.AAPL/option-underlying-his-volatility?count=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `volatilities` | object[] | 每日 IV/HV 歷史列表，按交易日降序排列；無數據時為空數組 |
| `volatilities[].time` | string | 交易日，格式 `YYYY-MM-DD`，時區隨標的市場 |
| `volatilities[].timestamp` | integer | 交易日零點時間戳（標的市場時區），Unix 微秒 |
| `volatilities[].iv` | number | 隱含波動率（百分數，如 `34.556` 表示 `34.556%`） |
| `volatilities[].hv` | number | 歷史波動率（百分數，如 `26.972` 表示 `26.972%`） |
| `volatilities[].underlying_price` | string | 標的價格（數字字符串，實際價格） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "volatilities": [
      {
        "time": "2026-11-20",
        "timestamp": 1795150800000000,
        "iv": 34.556,
        "hv": 26.972,
        "underlying_price": "342.56"
      },
      {
        "time": "2026-11-19",
        "timestamp": 1795064400000000,
        "iv": 27.712,
        "hv": 26.445,
        "underlying_price": "349.21"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `code` 格式不合法、`count` 超出 1~260 或 `end_time` / `index_option_type` 參數無效 |
| -7 | invalid_symbol | `code` 在證券庫中不存在 |
| -8 | unsupported | 不支持的市場前綴或不支持品類 |
| -9 | permission_denied | 未登錄或無對應市場實時行情權限 |
| -11 | rate_limited | 觸發接口限頻，可按 `Retry-After` 響應頭等待後再次請求 |

## 說明

- 獲取單標的或多標的最新的 IV/HV 快照，請調用批量標的最新期權統計接口。
