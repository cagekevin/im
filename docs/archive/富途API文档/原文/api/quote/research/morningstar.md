---
title: 晨星報告
sidebar_position: 7
---

# 晨星報告

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/research/morningstar`

獲取單個標的的晨星評級報告，包含星級、公允價值、經濟護城河、不確定性、資本配置、財務健康評級及各維度英文分析文本。部分字段隨標的定量或定性覆蓋情況按需返回或省略；標的未被晨星覆蓋時返回 `-10`（`no_data`）。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`（如 `HK.00700`、`US.AAPL`），最多 32 字節 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/research/morningstar" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `rating_type` | integer | 評級類型：`1`=定量評級，`2`=定性評級（分析師覆蓋） |
| `star_rating` | integer | 晨星星級（1~5 星）；未評級時為 `null` |
| `star_update_time` | integer | 星級更新時間，Unix 秒級時間戳；缺失時省略 |
| `star_update_time_str` | string | 星級更新日期字符串（標的市場時區，格式 `YYYY-MM-DD`）；缺失時省略 |
| `fair_value` | number | 公允價值估值，按報告幣種計價；缺失時省略 |
| `pdf_url` | string | 晨星報告 PDF 下載鏈接；部分標的未提供時為 `null` |
| `economic_moat_label` | string | 經濟護城河英文標籤，取值：`Wide`、`Narrow`、`None`；未評級時省略 |
| `economic_moat_type` | integer | 經濟護城河枚舉：`1`=Wide、`2`=Narrow、`3`=None；未評級時省略 |
| `uncertainty_label` | string | 不確定性評級英文標籤，取值：`Low`、`Medium`、`High`、`Very High`、`Extreme`；未評級時省略 |
| `uncertainty_type` | integer | 不確定性枚舉：`1`=Low、`2`=Medium、`3`=High、`4`=Very High、`5`=Extreme；未評級時省略 |
| `capital_allocation_label` | string | 資本配置英文標籤，取值：`Exemplary`、`Standard`、`Poor`、`Not Rated`；未評級時省略 |
| `capital_allocation_type` | integer | 資本配置枚舉：`1`=Exemplary、`2`=Standard、`3`=Poor、`4`=Not Rated；未評級時省略 |
| `financial_health_label` | string | 財務健康英文標籤，取值：`Strong`、`Moderate`、`Weak`；未評級時省略 |
| `financial_health_type` | integer | 財務健康枚舉：`1`=Strong、`2`=Moderate、`3`=Weak；未評級時省略 |
| `analyst_report_by_line` | string[] | 分析師署名列表，定性評級為分析師姓名，定量評級通常為 `["Quantitative Equity Report"]`；缺失時為 `null` |
| `analyst_report_update_time` | integer | 分析師報告更新時間，Unix 秒級時間戳；缺失時省略 |
| `analyst_report_update_time_str` | string | 分析師報告更新日期字符串（標的市場時區，格式 `YYYY-MM-DD`）；缺失時省略 |
| `fair_value_content` | object | 公允價值分析文本對象；缺失時省略 |
| `fair_value_content.context` | string | 公允價值分析英文正文 |
| `fair_value_content.update_time` | integer | 更新時間，Unix 秒級時間戳 |
| `fair_value_content.update_time_str` | string | 更新日期字符串（UTC 時區，格式 `YYYY-MM-DD`） |
| `economic_moat_content` | object | 經濟護城河分析文本對象；缺失時省略 |
| `economic_moat_content.context` | string | 經濟護城河分析英文正文 |
| `economic_moat_content.update_time` | integer | 更新時間，Unix 秒級時間戳 |
| `economic_moat_content.update_time_str` | string | 更新日期字符串（UTC 時區，格式 `YYYY-MM-DD`） |
| `uncertainty_content` | object | 不確定性評級分析文本對象；缺失時省略 |
| `uncertainty_content.context` | string | 不確定性評級分析英文正文 |
| `uncertainty_content.update_time` | integer | 更新時間，Unix 秒級時間戳 |
| `uncertainty_content.update_time_str` | string | 更新日期字符串（UTC 時區，格式 `YYYY-MM-DD`） |
| `capital_allocation_content` | object | 資本配置分析文本對象；缺失時省略 |
| `capital_allocation_content.context` | string | 資本配置分析英文正文 |
| `capital_allocation_content.update_time` | integer | 更新時間，Unix 秒級時間戳 |
| `capital_allocation_content.update_time_str` | string | 更新日期字符串（UTC 時區，格式 `YYYY-MM-DD`） |
| `financial_health_content` | object | 財務健康分析文本對象；缺失時省略 |
| `financial_health_content.context` | string | 財務健康分析英文正文 |
| `financial_health_content.update_time` | integer | 更新時間，Unix 秒級時間戳 |
| `financial_health_content.update_time_str` | string | 更新日期字符串（UTC 時區，格式 `YYYY-MM-DD`） |
| `investment_thesis_content` | object | 投資論點文本對象；缺失時省略 |
| `investment_thesis_content.context` | string | 投資論點英文正文 |
| `investment_thesis_content.update_time` | integer | 更新時間，Unix 秒級時間戳 |
| `investment_thesis_content.update_time_str` | string | 更新日期字符串（UTC 時區，格式 `YYYY-MM-DD`） |
| `fundamentals_content` | object | 基本面分析文本對象；多數標的不返回，缺失時省略 |
| `fundamentals_content.context` | string | 基本面分析英文正文；可能為空字符串 |
| `fundamentals_content.update_time` | integer | 更新時間，Unix 秒級時間戳 |
| `fundamentals_content.update_time_str` | string | 更新日期字符串（UTC 時區，格式 `YYYY-MM-DD`） |
| `valuation_content` | object | 估值分析文本對象；多數標的不返回，缺失時省略 |
| `valuation_content.context` | string | 估值分析英文正文 |
| `valuation_content.update_time` | integer | 更新時間，Unix 秒級時間戳 |
| `valuation_content.update_time_str` | string | 更新日期字符串（UTC 時區，格式 `YYYY-MM-DD`） |
| `analyst_note_title` | object | 分析師備註標題對象；缺失時省略 |
| `analyst_note_title.context` | string | 分析師備註英文標題 |
| `analyst_note_title.update_time` | integer | 更新時間，Unix 秒級時間戳 |
| `analyst_note_title.update_time_str` | string | 更新日期字符串（UTC 時區，格式 `YYYY-MM-DD`） |
| `analyst_note_content` | object | 分析師備註正文對象；缺失時省略 |
| `analyst_note_content.context` | string | 分析師備註英文正文 |
| `analyst_note_content.update_time` | integer | 更新時間，Unix 秒級時間戳 |
| `analyst_note_content.update_time_str` | string | 更新日期字符串（UTC 時區，格式 `YYYY-MM-DD`） |
| `bull_say` | object[] | 看多觀點列表；缺失時省略 |
| `bull_say[].context` | string | 單條看多觀點英文正文 |
| `bull_say[].update_time` | integer | 更新時間，Unix 秒級時間戳 |
| `bull_say[].update_time_str` | string | 更新日期字符串（UTC 時區，格式 `YYYY-MM-DD`） |
| `bear_say` | object[] | 看空觀點列表；缺失時省略 |
| `bear_say[].context` | string | 單條看空觀點英文正文 |
| `bear_say[].update_time` | integer | 更新時間，Unix 秒級時間戳 |
| `bear_say[].update_time_str` | string | 更新日期字符串（UTC 時區，格式 `YYYY-MM-DD`） |
| `ai_analysis` | object | 晨星 AI 分析對象；部分標的不返回，缺失時省略 |
| `ai_analysis.summary` | string | AI 分析要點總結（英文） |
| `ai_analysis.analysis` | string | AI 分析詳細解析（英文 Markdown 文本） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "rating_type": 2,
    "star_rating": 5,
    "star_update_time": 1795195320,
    "star_update_time_str": "2026-11-21",
    "fair_value": 780,
    "pdf_url": "https://foss-quote-hk-public-1321201288.cos.ap-hongkong.myqcloud.com/morningstar_rating_sync/prod/qualitative/49649823542279.pdf",
    "economic_moat_label": "Wide",
    "economic_moat_type": 1,
    "uncertainty_label": "High",
    "uncertainty_type": 3,
    "capital_allocation_label": "Exemplary",
    "capital_allocation_type": 1,
    "analyst_report_by_line": [
      "Ivan Su"
    ],
    "analyst_report_update_time": 1786557180,
    "analyst_report_update_time_str": "2026-08-13",
    "fair_value_content": {
      "context": "Our fair value estimate for Tencent is HKD 782 per share.",
      "update_time": 1786558140,
      "update_time_str": "2026-08-12"
    },
    "economic_moat_content": {
      "context": "We assign Tencent a wide economic moat, built primarily on the network effects and intangible assets surrounding WeChat and its games portfolio.",
      "update_time": 1786557180,
      "update_time_str": "2026-08-12"
    },
    "uncertainty_content": {
      "context": "Our Morningstar Uncertainty Rating for Tencent is High on account of regulatory risks.",
      "update_time": 1786557180,
      "update_time_str": "2026-08-12"
    },
    "capital_allocation_content": {
      "context": "We assign Tencent an Exemplary Morningstar Capital Allocation Rating.",
      "update_time": 1786557180,
      "update_time_str": "2026-08-12"
    },
    "financial_health_content": {
      "context": "Tencent's balance sheet is strong, ending 2025 in a net cash position.",
      "update_time": 1786557180,
      "update_time_str": "2026-08-12"
    },
    "investment_thesis_content": {
      "context": "Over the past decade, Tencent has ridden the mobile gaming boom with hits like Honor of Kings.",
      "update_time": 1786469580,
      "update_time_str": "2026-08-11"
    },
    "analyst_note_title": {
      "context": "Tencent Earnings: AI Spending Has Peaked and the Selloff Is Overdone; Shares Undervalued",
      "update_time": 1795056427,
      "update_time_str": "2026-11-19"
    },
    "analyst_note_content": {
      "context": "Tencent's third-quarter revenue grew 8% year over year, while adjusted operating profit fell 6%.",
      "update_time": 1795056427,
      "update_time_str": "2026-11-19"
    },
    "bull_say": [
      {
        "context": "Several Tencent products remain early in their monetization cycles, offering meaningful long-term growth optionality.",
        "update_time": 1786557180,
        "update_time_str": "2026-08-12"
      }
    ],
    "bear_say": [
      {
        "context": "Chinese regulators have become more assertive.",
        "update_time": 1786557180,
        "update_time_str": "2026-08-12"
      }
    ],
    "ai_analysis": {
      "summary": "Morningstar believes that Tencent's current share price is undervalued.",
      "analysis": "**1. Valuation & Rating**\n* Current stock price is 372.80 HKD (as of Nov 18, 2026), trading at a steep discount to the fair value of 780.00 HKD."
    }
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式非法或長度超過 32 字節 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | 標的代碼不存在 |
| -10 | no_data | 該標的未被晨星評級覆蓋（例如指數、ETF、期權、期貨或未覆蓋正股） |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 定量評級標的（`rating_type=1`）通常返回較精簡的字段子集，可能包含 `valuation_content` 或 `fundamentals_content`，但不一定包含 `bull_say`、`bear_say`、`analyst_note_title` 等文本字段。
- `star_update_time_str` 與 `analyst_report_update_time_str` 按標的市場所在時區格式化，`*_content` 與 `bull_say` / `bear_say` 內的 `update_time_str` 按 UTC 時區格式化。
