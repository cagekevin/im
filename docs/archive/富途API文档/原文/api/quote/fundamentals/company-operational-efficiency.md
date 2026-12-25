---
title: 經營效率
sidebar_position: 4
---

# 經營效率

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/company/operational-efficiency`

獲取公司歷史經營效率指標，包括員工人數、人均收入、人均營業利潤、人均淨利潤及各自同比增長率，按財報期返回。支持 `financial_type` 切換年報（`7`，默認）與累計季報（`102`），並通過頂層 `pagination.next_key` 遊標翻頁。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `HK.00700`、`US.AAPL` |
| `limit` | integer | 查詢 | 否 | 返回的財報期條數，默認 `10`，最大 `100` |
| `next_key` | string | 查詢 | 否 | 翻頁遊標，首頁留空；下一頁原樣回傳上一次響應的 `pagination.next_key`，當 `pagination.has_more` 為 `false` 時停止 |
| `currency_code` | string | 查詢 | 否 | 貨幣代碼（ISO 4217 大寫字母），如 `CNY`、`USD`；不傳則返回最新一期財報默認貨幣 |
| `financial_type` | integer | 查詢 | 否 | 財報口徑：`7` = 年報（默認，僅年度數據），`102` = 累計季報（含 Q1/Q6/Q9/FY 等各期） |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/company/operational-efficiency?limit=1" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `currency_code` | string | 指標貨幣代碼（ISO 4217），如 `CNY`、`USD`；缺省時為 `null` |
| `item_list` | object[] | 按財報期排列的經營效率記錄列表 |
| `item_list[].fiscal_year` | integer | 財年，如 `2025` |
| `item_list[].financial_type` | integer | 財報類型枚舉：`1`=Q1、`5`=Q6（半年）、`6`=Q9、`7`=年報 FY、`70`=馬股單季報、`71`=馬股累計季報 |
| `item_list[].period_text` | string | 財報期文本（財年 + 財報類型縮寫），如 `2025/FY`、`2025/Q6` |
| `item_list[].end_date` | integer | 財報期截止日，Unix 毫秒時間戳 |
| `item_list[].end_date_str` | string | 財報期截止日（市場時區日期串），格式 `YYYY-MM-DD` |
| `item_list[].employee_num` | integer | 員工人數；無數據時為 `null` |
| `item_list[].employee_num_yoy` | number | 員工人數同比增長率（百分數，如 `4.7857` 表示 `4.7857%`）；無同比數據時省略 |
| `item_list[].income_per_capita` | number | 人均收入（原始貨幣單位）；無數據時省略 |
| `item_list[].income_per_capita_yoy` | number | 人均收入同比增長率（百分數）；無同比數據時省略 |
| `item_list[].profit_per_capita` | number | 人均營業利潤（原始貨幣單位）；部分金融類公司無該口徑時省略 |
| `item_list[].profit_per_capita_yoy` | number | 人均營業利潤同比增長率（百分數）；無數據時省略 |
| `item_list[].net_profit_per_capita` | number | 人均淨利潤（原始貨幣單位）；無數據時省略 |
| `item_list[].net_profit_per_capita_yoy` | number | 人均淨利潤同比增長率（百分數）；無同比數據時省略 |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `has_more` | boolean | 是否還有下一頁 |
| `next_key` | string | 下一頁遊標，下次請求傳入 `next_key` 參數；無更多頁時為 `"-1"` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "currency_code": "CNY",
    "item_list": [
      {
        "employee_num": 115849,
        "employee_num_yoy": 4.7857,
        "end_date": 1767110400000,
        "end_date_str": "2025-12-31",
        "financial_type": 7,
        "fiscal_year": 2025,
        "income_per_capita": 6489188.5126,
        "income_per_capita_yoy": 8.6594,
        "net_profit_per_capita": 1983625.2362,
        "net_profit_per_capita_yoy": 11.6246,
        "period_text": "2025/FY",
        "profit_per_capita": 2085145.3184,
        "profit_per_capita_yoy": 10.7787
      }
    ]
  },
  "pagination": {
    "has_more": true,
    "next_key": "1767110400"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式非法、`limit` 超過 `100` 或 `financial_type` 不在 `{7, 102}` 中 |
| -7 | invalid_symbol | 標的代碼不存在或未在證券庫中匹配到 |
| -8 | unsupported | 非公司品類（如部分期貨/期權/外匯/指數）或不支持的市場前綴 |
| -10 | no_data | 合法標的但無經營效率數據（如 ETF、指數或未披露該指標的公司） |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 支持市場：HK / US / SH / SZ / BJ / SG / JP / CA / AU / KR / MY（`BMS.*`）。
- 支持品類：披露公開財報的公司類標的；部分金融類公司（如銀行）不返回 `profit_per_capita` 與 `profit_per_capita_yoy`，缺乏對比期時省略對應 `_yoy` 字段。
- 完整財務報表請使用[財務報表](./statements)。
