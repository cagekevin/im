---
title: 按機構 ID 獲取機構持倉概況
sidebar_position: 5
---

# 按機構 ID 獲取機構持倉概況

<Badge type="info" text="GET" /> `/api/v1.0/quote/institution/profile`

按機構 ID 獲取機構持倉概況，返回機構簡介、最新持倉市值與變動比例、新建倉/清倉/增持/減持只數、前十大持倉佔比與披露日期。支持 `HK`、`US`、`SG`、`JP`、`AU`、`CA`、`MY`、`KR` 市場。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `market` | string | 查詢 | 是 | 市場代碼，可選 `HK`、`US`、`SG`、`JP`、`AU`、`CA`、`MY`、`KR` |
| `institution_id` | integer | 查詢 | 是 | 機構 ID，最小值為 `1`，可從 [指定市場的機構持倉列表](./institution-list) 獲取 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/institution/profile?market=US&institution_id=255251" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `institution_id` | integer | 機構 ID |
| `institution_name` | string | 機構名稱；缺失時可能為 `null` |
| `description` | string | 機構簡介；無數據時為空串或 `null` |
| `position_value` | string | 本期持倉市值（`currency` 幣種，元，十進制數字字符串） |
| `last_position_value` | string | 上期持倉市值（`currency` 幣種，元，十進制數字字符串） |
| `new_position_num` | integer | 本期新建倉持股只數 |
| `sold_out_position_num` | integer | 本期清倉持股只數 |
| `increase_position_num` | integer | 本期增持持股只數 |
| `decrease_position_num` | integer | 本期減持持股只數 |
| `top10_percent_portfolio` | number | 前十大持倉佔組合市值比例，百分數（如 `80.5181` 表示 `80.5181%`） |
| `top10_percent_portfolio_change` | number | 前十大持倉佔比較上期變動，百分點 |
| `disclosure_date` | string | 披露日期，格式 `YYYY-MM-DD`（時區隨請求的 `market`）；無數據時為空串 |
| `currency` | string | 市值幣種代碼，如 `USD`、`HKD`；缺失時可能為 `null` |
| `all_holding_count` | integer | 當前總持股只數 |
| `holding_change_count` | integer | 持股只數較上期變動 |
| `percent_position_value_change` | string | 持倉市值較上期變動比例，百分數（十進制數字字符串，如 `"-0.453"` 表示 `-0.453%`） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "all_holding_count": 28,
    "currency": "USD",
    "decrease_position_num": 6,
    "description": "Berkshire Hathaway is run by legendary billionaire investor Warren Buffett, who is  known as the \"God of Stocks\" for his value investing.",
    "disclosure_date": "2026-11-16",
    "holding_change_count": 0,
    "increase_position_num": 4,
    "institution_id": 255251,
    "institution_name": "Berkshire Hathaway Inc.",
    "last_position_value": "303848348284.857",
    "new_position_num": 1,
    "percent_position_value_change": "-0.453",
    "position_value": "302471880356.53",
    "sold_out_position_num": 1,
    "top10_percent_portfolio": 80.5181,
    "top10_percent_portfolio_change": 0.0904
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 缺少必填參數，或 `market`、`institution_id` 不合法（如 `institution_id` 小於 1） |
| -5 | backend_biz_error / internal_error | 機構在該市場不存在記錄或後端服務異常 |
| -10 | no_data | 返回數據中無有效機構 ID |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 獲取市場機構清單可使用 [指定市場的機構持倉列表](./institution-list)，查詢行業持倉分佈可使用 [指定機構的持倉行業分佈](./institution-distribution)。
