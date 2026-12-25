---
title: 公司高管
sidebar_position: 2
---

# 公司高管

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/company/executives`

獲取公司當前在任高管列表及任職基本信息，包括姓名、職位、性別、年齡、任職起始日、信息發佈日、最高學歷、持股數與年薪。不含詳細簡歷，無高管數據時返回 `-10 no_data`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `HK.00700`、`US.AAPL` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/company/executives" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `executives` | object[] | 當前在任高管列表 |
| `executives[].leader_name` | string | 高管姓名（HK/A 股多為中文，US/KR/MY 等多含稱謂前綴），查詢高管背景時須原樣傳入該值；缺省時為 `null` |
| `executives[].display_leader_name` | string | 客戶端展示用姓名；缺省時為 `null` |
| `executives[].position_name` | string | 職位名稱（英文自由文本）；缺省時為 `null` |
| `executives[].leader_gender` | string | 性別（英文，如 `male`、`female`）；缺省時為 `null` |
| `executives[].leader_age` | string | 年齡字符串，如 `"54"`；無數據時為 `null` |
| `executives[].begin_date` | integer | 任職起始日，Unix 毫秒時間戳；無數據時省略該字段 |
| `executives[].begin_date_str` | string | 任職起始日（市場時區日期串），格式 `YYYY-MM-DD`；無數據時省略該字段 |
| `executives[].issue_date` | integer | 信息發佈日，Unix 毫秒時間戳；無數據時省略該字段 |
| `executives[].issue_date_str` | string | 信息發佈日（市場時區日期串），格式 `YYYY-MM-DD`；無數據時省略該字段 |
| `executives[].highest_education` | string | 最高學歷（英文），如 `Bachelor`、`Master`、`Doctor`；無數據時為 `null` |
| `executives[].shares` | string | 持股數量（股），十進制數字字符串；無數據時為 `null` |
| `executives[].annual_salary` | string | 年薪數值，十進制數字字符串（貨幣見 `annual_salary_currency`）；無數據時為 `null` |
| `executives[].annual_salary_currency` | string | 年薪貨幣代碼（ISO 4217），如 `CNY`、`USD`、`JPY`；無數據時為 `null` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "executives": [
      {
        "annual_salary": null,
        "annual_salary_currency": "CNY",
        "begin_date": 909849600000,
        "begin_date_str": "1998-11-01",
        "display_leader_name": "huateng ma",
        "highest_education": "Bachelor",
        "issue_date": 1779161536000,
        "issue_date_str": "2026-05-19",
        "leader_age": "54",
        "leader_gender": "male",
        "leader_name": "马化腾",
        "position_name": "Chairman of the Board, Chief Executive Officer, Executive Director, Chair of the Nominating Committee, Investment Committee Member, Founder",
        "shares": "804859700"
      },
      {
        "annual_salary": null,
        "annual_salary_currency": null,
        "begin_date": 1451577600000,
        "begin_date_str": "2016-01-01",
        "display_leader_name": "chiping liu",
        "highest_education": "Master",
        "issue_date": 1779161536000,
        "issue_date_str": "2026-05-19",
        "leader_age": "52",
        "leader_gender": "male",
        "leader_name": "刘炽平",
        "position_name": "President, Chairman of the Investment Committee",
        "shares": "17215853"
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
| -8 | unsupported | 不支持的市場前綴 |
| -10 | no_data | 合法標的但無高管數據（如指數、ETF、期貨等） |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 支持市場：HK / US / SH / SZ / BJ / SG / JP / CA / AU / KR / MY（`BMS.*`）。
- 僅正股等公司類標的具備高管數據；ETF、指數、期貨等返回 `-10 no_data`。
- 需查詢單個高管的詳細簡歷時，請使用[高管背景](./company-executive-background)，並原樣傳入本接口返回的 `leader_name`。
