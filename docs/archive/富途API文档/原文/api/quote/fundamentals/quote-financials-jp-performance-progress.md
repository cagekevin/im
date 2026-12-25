---
title: 日股業績達成率
sidebar_position: 11
---

# 日股業績達成率

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/financials/jp-performance-progress`

獲取日股（`JP.*`）公司業績預告概覽、最新一期四大指標業績達成率，以及營業收入、營業利潤、經常利潤與歸普淨利潤的實際值、公司預測值及分析師一致預期對比。僅支持 JP 市場，非 `JP.*` 標的返回 `-8 unsupported`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 日股代碼（僅支持 `JP.*`），如 `JP.7203`、`JP.6758` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/JP.7203/financials/jp-performance-progress" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `currency_code` | string | 貨幣代碼（ISO 4217），通常為 `JPY`；缺省時為 `null` |
| `overview` | object | 最新一期經常利潤與達成率概覽 |
| `overview.fy_end` | integer | 財年截止年月，格式 `YYYYMM`，如 `202703` |
| `overview.ordinary_profit` | string | 經常利潤實際值（十進制數字字符串） |
| `overview.performance_rate` | number | 業績達成率（百分數，如 `59.5646` 表示 `59.5646%`） |
| `overview.announcement_date` | string | 發佈日期（東京時區），格式 `YYYY-MM-DD` |
| `current_progress_rate` | object | 最新一期四大指標業績達成率彙總 |
| `current_progress_rate.fy_end` | integer | 財年截止年月，格式 `YYYYMM` |
| `current_progress_rate.sales_progress_rate` | number | 營業收入達成率（百分數） |
| `current_progress_rate.op_progress_rate` | number | 營業利潤達成率（百分數） |
| `current_progress_rate.rp_progress_rate` | number | 經常利潤達成率（百分數） |
| `current_progress_rate.np_progress_rate` | number | 歸普淨利潤達成率（百分數） |
| `sales_items` | object[] | 營業收入各期達成進度與預測對比列表 |
| `sales_items[].fy_end` | integer | 財年截止年月，格式 `YYYYMM`；部分預測行（如 `period_type` 為 `8` 或 `11`）省略 |
| `sales_items[].period_type` | integer | 週期類型代碼：`1`=Q1、`2`=Q2、`3`=Q3、`4`=Q4、`7`=H1、`8`=Q9、`11`=FY |
| `sales_items[].actual_value` | string | 公司實際業績值（十進制數字字符串）；尚未披露實際值時省略 |
| `sales_items[].progress_rate` | number | 公司業績達成率（百分數）；無實際值時省略 |
| `sales_items[].initial_company_forecast` | string | 初始公司業績預測值（十進制數字字符串）；通常在全年度行（`period_type=11`）返回，其餘行省略 |
| `sales_items[].latest_company_forecast` | string | 最新公司業績預測值（十進制數字字符串）；通常在全年度行（`period_type=11`）返回，其餘行省略 |
| `sales_items[].analyst_consensus` | string | 分析師一致預測值（十進制數字字符串）；無一致預測時省略 |
| `operating_profit_items` | object[] | 營業利潤各期達成進度與預測對比列表（子字段同 `sales_items`） |
| `operating_profit_items[].fy_end` | integer | 財年截止年月，格式 `YYYYMM`；部分預測行省略 |
| `operating_profit_items[].period_type` | integer | 週期類型代碼：`1`=Q1、`2`=Q2、`3`=Q3、`4`=Q4、`7`=H1、`8`=Q9、`11`=FY |
| `operating_profit_items[].actual_value` | string | 公司實際業績值（十進制數字字符串）；無實際值時省略 |
| `operating_profit_items[].progress_rate` | number | 公司業績達成率（百分數）；無實際值時省略 |
| `operating_profit_items[].initial_company_forecast` | string | 初始公司業績預測值（十進制數字字符串）；未披露時省略 |
| `operating_profit_items[].latest_company_forecast` | string | 最新公司業績預測值（十進制數字字符串）；未披露時省略 |
| `operating_profit_items[].analyst_consensus` | string | 分析師一致預測值（十進制數字字符串）；無數據時省略 |
| `ordinary_profit_items` | object[] | 經常利潤各期達成進度與預測對比列表（子字段同 `sales_items`） |
| `ordinary_profit_items[].fy_end` | integer | 財年截止年月，格式 `YYYYMM`；部分預測行省略 |
| `ordinary_profit_items[].period_type` | integer | 週期類型代碼：`1`=Q1、`2`=Q2、`3`=Q3、`4`=Q4、`7`=H1、`8`=Q9、`11`=FY |
| `ordinary_profit_items[].actual_value` | string | 公司實際業績值（十進制數字字符串）；無實際值時省略 |
| `ordinary_profit_items[].progress_rate` | number | 公司業績達成率（百分數）；無實際值時省略 |
| `ordinary_profit_items[].initial_company_forecast` | string | 初始公司業績預測值（十進制數字字符串）；未披露時省略 |
| `ordinary_profit_items[].latest_company_forecast` | string | 最新公司業績預測值（十進制數字字符串）；未披露時省略 |
| `ordinary_profit_items[].analyst_consensus` | string | 分析師一致預測值（十進制數字字符串）；無數據時省略 |
| `net_profit_items` | object[] | 歸普淨利潤各期達成進度與預測對比列表（子字段同 `sales_items`） |
| `net_profit_items[].fy_end` | integer | 財年截止年月，格式 `YYYYMM`；部分預測行省略 |
| `net_profit_items[].period_type` | integer | 週期類型代碼：`1`=Q1、`2`=Q2、`3`=Q3、`4`=Q4、`7`=H1、`8`=Q9、`11`=FY |
| `net_profit_items[].actual_value` | string | 公司實際業績值（十進制數字字符串）；無實際值時省略 |
| `net_profit_items[].progress_rate` | number | 公司業績達成率（百分數）；無實際值時省略 |
| `net_profit_items[].initial_company_forecast` | string | 初始公司業績預測值（十進制數字字符串）；未披露時省略 |
| `net_profit_items[].latest_company_forecast` | string | 最新公司業績預測值（十進制數字字符串）；未披露時省略 |
| `net_profit_items[].analyst_consensus` | string | 分析師一致預測值（十進制數字字符串）；無數據時省略 |

**`period_type` 取值**

| 取值 | 說明 |
| --- | --- |
| `1` | Q1（第一季度） |
| `2` | Q2（第二季度） |
| `3` | Q3（第三季度） |
| `4` | Q4（第四季度） |
| `7` | H1（半年度累計） |
| `8` | Q9（前三季度累計） |
| `11` | FY（全財年） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "currency_code": "JPY",
    "current_progress_rate": {
      "fy_end": 202703,
      "np_progress_rate": 62.6455,
      "op_progress_rate": 56.1827,
      "rp_progress_rate": 59.5646,
      "sales_progress_rate": 50.3971
    },
    "net_profit_items": [
      {
        "actual_value": "1477044000000",
        "analyst_consensus": "983740000000",
        "fy_end": 202703,
        "period_type": 1,
        "progress_rate": 41.3738
      },
      {
        "analyst_consensus": "3754008330000",
        "initial_company_forecast": "3000000000000",
        "latest_company_forecast": "3570000000000",
        "period_type": 11
      }
    ],
    "operating_profit_items": [
      {
        "actual_value": "1063473000000",
        "analyst_consensus": "1056511110000",
        "fy_end": 202703,
        "period_type": 1,
        "progress_rate": 27.2685
      },
      {
        "analyst_consensus": "3902791670000",
        "initial_company_forecast": "3000000000000",
        "latest_company_forecast": "3900000000000",
        "period_type": 11
      }
    ],
    "ordinary_profit_items": [
      {
        "actual_value": "1963862000000",
        "analyst_consensus": "1414800000000",
        "fy_end": 202703,
        "period_type": 1,
        "progress_rate": 39.594
      },
      {
        "analyst_consensus": "5191091670000",
        "initial_company_forecast": "4230000000000",
        "latest_company_forecast": "4960000000000",
        "period_type": 11
      }
    ],
    "overview": {
      "announcement_date": "2026-11-05",
      "fy_end": 202703,
      "ordinary_profit": "2954403000000",
      "performance_rate": 59.5646
    },
    "sales_items": [
      {
        "actual_value": "13525400000000",
        "analyst_consensus": "12854600000000",
        "fy_end": 202703,
        "period_type": 1,
        "progress_rate": 25.2811
      },
      {
        "analyst_consensus": "53328283330000",
        "initial_company_forecast": "51000000000000",
        "latest_company_forecast": "53500000000000",
        "period_type": 11
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 缺失或格式非法 |
| -7 | invalid_symbol | 標的代碼不存在或未在證券庫中匹配到 |
| -8 | unsupported | 非 `JP.*` 市場代碼 |
| -10 | no_data | 合法日股標的但無業績達成率數據 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 僅支持 `JP.*` 市場正股；傳入其他市場代碼返回 `-8 unsupported`。
- 日股歷次業績預告上調/下調修正記錄請使用[日股業績預告修正](./quote-financials-jp-performance-revised)。
