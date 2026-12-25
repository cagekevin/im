---
title: ETF 投資分佈
sidebar_position: 5
---

# ETF 投資分佈

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/etf/investment-distribution`

獲取 ETF 的多維度投資組合分佈明細，包括資產類別、行業、國家/地區、信用評級、貨幣、久期與證券類型等維度下的分類名稱及持倉佔比。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | ETF 代碼，格式 `MARKET.CODE`，如 `US.SPY`、`US.TLT`、`HK.02800`，最長 32 字節 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.SPY/etf/investment-distribution" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `distributions` | object[] | 各維度投資分佈列表 |
| `distributions[].distribution_type` | string | 分佈維度類型，取值見下方枚舉表 |
| `distributions[].update_time` | integer | 該維度數據披露更新時間，Unix 毫秒時間戳 |
| `distributions[].items` | object[] | 該維度下的分類佔比列表；無明細時為空數組 |
| `distributions[].items[].name` | string | 分類名稱（如 `Stock`、`Technology`、`United States`）；缺失時為 `null` |
| `distributions[].items[].weight_pct` | number | 佔比（百分數，如 `99.873` 表示 `99.873%`，保留數據商原值未重新歸一化） |

**`distribution_type` 取值**

| 取值 | 說明 |
| --- | --- |
| `ASSETS_BREAKDOWN` | 資產類別分佈（如股票、債券、現金） |
| `SECTORS` | 行業分佈 |
| `REGIONS` | 國家/地區分佈 |
| `CREDIT_RATING` | 信用評級分佈（常見於債券 ETF） |
| `CURRENCY` | 貨幣分佈 |
| `DURATION` | 久期分佈（常見於債券 ETF） |
| `SECURITIES` | 證券類型分佈（如政府債、公司債） |
| `INVESTMENT` | 投資類型分佈 |
| `OTHER` | 其他未歸類分佈 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "distributions": [
      {
        "distribution_type": "ASSETS_BREAKDOWN",
        "update_time": 1795104000000,
        "items": [
          {
            "name": "Stock",
            "weight_pct": 99.873
          },
          {
            "name": "Cash",
            "weight_pct": 0.127
          }
        ]
      },
      {
        "distribution_type": "SECTORS",
        "update_time": 1795104000000,
        "items": [
          {
            "name": "Technology",
            "weight_pct": 35.148
          },
          {
            "name": "Financial Services",
            "weight_pct": 12.72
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
| -3 | invalid_parameter | `symbol` 缺失或格式非法 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | 標的代碼不存在 |
| -10 | no_data | 該標的暫無 ETF 投資分佈數據（如非 ETF 標的） |
| -11 | rate_limited | 請求頻率超出限制 |
