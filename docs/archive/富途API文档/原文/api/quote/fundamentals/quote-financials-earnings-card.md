---
title: 財報預期對比
sidebar_position: 9
---

# 財報預期對比

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/financials/earnings-card`

獲取標的最新一期財報核心指標的實際值與市場一致預期對比（`BEAT` / `MISS` / `MEET`），包括營業收入、基本每股收益、淨利潤與歸普淨利潤，以及可選的財報摘要字段。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `US.AAPL`、`HK.00700` |
| `currency_code` | string | 查詢 | 否 | 貨幣代碼（ISO 4217 大寫字母），如 `USD`、`HKD`、`CNY`；不傳或無法識別時返回最新財報原始披露幣種 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.AAPL/financials/earnings-card" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `fiscal_year` | integer | 財年，如 `2026` |
| `period` | string | 財報週期：`Q1`、`Q2`、`Q3`、`Q4`、`H1`、`Q9`、`FY` |
| `currency_code` | string | 本次返回金額使用的幣種代碼（ISO 4217），如 `USD`、`CNY`、`JPY`；請求未指定或無法識別時默認使用財報原始披露幣種，缺省時為 `null` |
| `publish_time` | integer | 財報發佈時間，Unix 毫秒時間戳；無數據時省略 |
| `publish_type` | string | 發佈時段：`PRE_MARKET`（盤前）、`AFTER_HOURS`（盤後）、`REGULAR`（當天）；無數據時省略 |
| `scheme` | string | 財報詳情頁鏈接（直接打開接口返回的 URL，勿硬編碼域名）；無數據時省略 |
| `highlights_content` | string | AI 財報亮點總結文本；無數據時省略 |
| `performance_insights` | string[] | AI 業績洞察要點列表；無數據時省略 |
| `indicators` | object[] | 核心財務指標實際值與一致預期對比列表；無指標對比數據時為空數組 `[]` |
| `indicators[].indicator_type` | string | 指標類型：`OPERATING_REVENUE`、`BASIC_EPS`、`NET_INCOME`、`NET_INCOME_COMMON_SHAREHOLDER`、`OTHER` |
| `indicators[].actual_value` | string | 公佈實際值（十進制數字字符串）；僅有預測值時（`is_only_predict=true`）省略 |
| `indicators[].actual_yoy` | number | 實際值同比增長率（百分數，如 `11.72` 表示 `11.72%`）；無數據時為 `0` |
| `indicators[].predict_value` | string | 分析師一致預期值（十進制數字字符串）；無預期數據時省略 |
| `indicators[].predict_yoy` | number | 一致預期同比增長率（百分數）；無數據時為 `0` |
| `indicators[].last_year_actual_value` | string | 去年同期實際值（十進制數字字符串）；無數據時省略 |
| `indicators[].surprise_diff` | string | 實際值與預期值差額（`actual - predict`，十進制數字字符串）；缺實際或預期時省略 |
| `indicators[].surprise_pct` | number | 超預期或不及預期幅度（百分數，`(actual - predict) / abs(predict) * 100`）；缺實際或預期時省略 |
| `indicators[].surprise_label` | string | 業績預期達成標籤：`BEAT`（超預期）、`MISS`（不及預期）、`MEET`（符合預期）、`NONE`；無數據時省略 |
| `indicators[].is_only_predict` | boolean | 是否尚未公佈實際值（`true` 表示僅有預測值） |

**`indicator_type` 取值**

| 取值 | 說明 |
| --- | --- |
| `OPERATING_REVENUE` | 營業收入 |
| `BASIC_EPS` | 基本每股收益 |
| `NET_INCOME` | 淨利潤 |
| `NET_INCOME_COMMON_SHAREHOLDER` | 歸屬於普通股股東淨利潤 |
| `OTHER` | 其他指標 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "currency_code": "USD",
    "fiscal_year": 2026,
    "indicators": [
      {
        "actual_value": "114477000000",
        "actual_yoy": 11.72,
        "indicator_type": "OPERATING_REVENUE",
        "is_only_predict": false,
        "last_year_actual_value": "102466000000",
        "predict_value": "113353533600",
        "predict_yoy": 10.63,
        "surprise_diff": "1123466400",
        "surprise_label": "BEAT",
        "surprise_pct": 0.99
      },
      {
        "actual_value": "30711000000",
        "actual_yoy": 11.81,
        "indicator_type": "NET_INCOME",
        "is_only_predict": false,
        "last_year_actual_value": "27466000000",
        "predict_value": "29059677170",
        "predict_yoy": 5.8,
        "surprise_diff": "1651322830",
        "surprise_label": "BEAT",
        "surprise_pct": 5.68
      },
      {
        "actual_value": "2.1",
        "actual_yoy": 13.51,
        "indicator_type": "BASIC_EPS",
        "is_only_predict": false,
        "last_year_actual_value": "1.85",
        "predict_value": "1.9848",
        "predict_yoy": 7.29,
        "surprise_diff": "0.1152",
        "surprise_label": "BEAT",
        "surprise_pct": 5.8
      }
    ],
    "period": "Q4",
    "publish_time": 1793653200000,
    "publish_type": "AFTER_HOURS",
    "scheme": "https://earningshub.futunn.com/company?futusource=earnings_calendar&id=3008529396706414534&period=2026Q3&stock_id=205189"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 或 `currency_code` 格式非法 |
| -7 | invalid_symbol | 標的代碼不存在或未在證券庫中匹配到 |
| -8 | unsupported | 不支持的市場前綴 |
| -10 | no_data | 合法標的但無財報預期對比數據（如 ETF、指數、期貨） |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 支持市場：HK / US / SH / SZ / SG / JP / CA / AU / KR / MY（`BMS.*`）。
- 僅正股等公司類標的具備財報預期卡片；ETF、指數、期貨等返回 `-10 no_data`。
- 實際值公佈前，對應指標會返回 `is_only_predict: true` 並省略 `actual_value` 與 `surprise_*` 字段；部分 A 股僅返回期數基本信息與空 `indicators: []`。
