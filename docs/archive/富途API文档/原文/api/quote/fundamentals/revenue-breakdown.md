---
title: 營收構成
sidebar_position: 8
---

# 營收構成

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/financials/revenue-breakdown`

獲取公司在指定財報期下按產品、行業、地區或業務維度的主營營收構成明細，並隨附可選財報期列表。僅返回有數據的維度，不傳 `date` 時默認返回最新一期。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `HK.00700`、`US.AAPL` |
| `date` | integer | 查詢 | 否 | 財報期截止日，Unix 秒級時間戳，`0` 表示取最新一期；可選自響應 `screen_date_list[].date` |
| `financial_type` | integer | 查詢 | 否 | 財報期類型代碼，默認 `0`（自動匹配）；`1`=Q1、`2`=Q2、`3`=Q3、`4`=Q4、`5`=半年報、`6`=Q9、`7`=年報、`8`=聚合季報（僅美股生效，用於區分同日 Q4 與 FY） |
| `currency_code` | string | 查詢 | 否 | 貨幣代碼（ISO 4217 大寫字母），如 `CNY`、`USD`、`HKD`；不傳則返回報表原始幣種 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/financials/revenue-breakdown" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `period` | string | 財報期文本，如 `2026/H1`、`2025/FY` |
| `currency_code` | string | 貨幣代碼（ISO 4217），如 `CNY`、`USD` |
| `breakdown_list` | object[] | 按維度分組的營收構成列表（僅返回有數據的維度） |
| `breakdown_list[].type` | integer | 構成維度類型：`1`=產品、`2`=行業、`4`=地區、`8`=業務 |
| `breakdown_list[].item_list` | object[] | 該維度下的營收構成明細列表 |
| `breakdown_list[].item_list[].name` | string | 構成項名稱（優先英文，缺英文時回退數據商原文，部分標的可能為中文） |
| `breakdown_list[].item_list[].main_oper_income` | number | 該構成項營業收入金額（對應 `currency_code` 貨幣單位） |
| `breakdown_list[].item_list[].ratio` | number | 佔當期主營收入比例（百分數，如 `48.4803` 表示 `48.4803%`） |
| `screen_date_list` | object[] | 可選的財報期列表，可用於指定 `date` 與 `financial_type` 再次查詢 |
| `screen_date_list[].date` | integer | 財報期截止日，Unix 秒級時間戳 |
| `screen_date_list[].period_text` | string | 財報期文本，如 `2026/H1`、`2025/FY` |
| `screen_date_list[].financial_type` | integer | 對應的財報期類型代碼 |

**`breakdown_list[].type` 取值**

| 取值 | 說明 |
| --- | --- |
| `1` | 按產品 |
| `2` | 按行業 |
| `4` | 按地區 |
| `8` | 按業務 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "period": "2026/H1",
    "currency_code": "CNY",
    "breakdown_list": [
      {
        "type": 1,
        "item_list": [
          {
            "name": "Value-added services",
            "main_oper_income": 194524000000,
            "ratio": 48.4803
          },
          {
            "name": "Financial technology and corporate services",
            "main_oper_income": 120171000000,
            "ratio": 29.9496
          }
        ]
      },
      {
        "type": 4,
        "item_list": [
          {
            "name": "The mainland of China",
            "main_oper_income": 662119000000,
            "ratio": 88.0751
          },
          {
            "name": "Other",
            "main_oper_income": 89647000000,
            "ratio": 11.9248
          }
        ]
      }
    ],
    "screen_date_list": [
      {
        "date": 1782748800,
        "period_text": "2026/H1",
        "financial_type": 5
      },
      {
        "date": 1767110400,
        "period_text": "2025/FY",
        "financial_type": 7
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式非法、`date` 越界或 `financial_type` 取值非法 |
| -7 | invalid_symbol | 標的代碼不存在或未在證券庫中匹配到 |
| -8 | unsupported | 不支持的市場前綴 |
| -10 | no_data | 合法標的但無營收構成數據（如 ETF、指數、期貨等非正股或未披露分部數據） |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 支持市場：HK / US / SH / SZ / BJ / SG / JP / CA / AU / KR / MY（`BMS.*`）。
- 支持品類：正股（含 REIT、ADR 等類正股）；ETF、指數、期權、期貨等返回 `-10 no_data`。
- 不同市場數據商披露的維度有所差異；非美股市場建議 `financial_type` 保持默認 `0`。
