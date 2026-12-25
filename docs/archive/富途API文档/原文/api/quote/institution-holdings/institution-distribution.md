---
title: 指定機構的持倉行業分佈
sidebar_position: 1
---

# 指定機構的持倉行業分佈

<Badge type="info" text="GET" /> `/api/v1.0/quote/institution/distribution`

獲取指定機構在指定市場的持倉行業分佈，按行業佔組合比例降序返回各行業的持倉市值與權重。支持 `HK`、`US`、`SG`、`JP`、`AU`、`CA`、`MY`、`KR` 市場。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `market` | string | 查詢 | 是 | 市場代碼，可選 `HK`、`US`、`SG`、`JP`、`AU`、`CA`、`MY`、`KR` |
| `institution_id` | integer | 查詢 | 是 | 機構 ID，最小值為 `1` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/institution/distribution?market=US&institution_id=255251" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 按行業佔比降序排列的持倉分佈列表；無數據時為空數組 |
| `items[].industry_id` | integer | 行業 ID |
| `items[].industry_name` | string | 行業名稱；缺失時可能為 `null` |
| `items[].position_value` | string | 該行業持倉市值（對應市場上市貨幣，元，十進制數字字符串） |
| `items[].portfolio_pct` | number | 佔該機構投資組合市值比例，百分數（如 `26.6941` 表示 `26.6941%`） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "industry_id": 26,
        "industry_name": "Computer",
        "portfolio_pct": 26.6941,
        "position_value": "80742160520.55"
      },
      {
        "industry_id": 19,
        "industry_name": "Non-Bank Financials",
        "portfolio_pct": 23.5355,
        "position_value": "71188541944.97"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 缺少必填參數，或 `market`、`institution_id` 不合法（如 `institution_id` 小於 1） |
| -5 | backend_biz_error / internal_error | 後端服務或處理異常 |
| -11 | rate_limited | 請求頻率超出限制 |
