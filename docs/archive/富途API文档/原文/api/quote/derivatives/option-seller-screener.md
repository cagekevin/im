---
title: 期權賣方策略篩選
sidebar_position: 21
---

# 期權賣方策略篩選

<Badge type="info" text="GET" /> `/api/v1.0/quote/option-seller-screener`

篩選符合期權賣方策略（`COVERED_CALL` 股票擔保看漲或 `CASH_SECURED_PUT` 現金擔保看跌）的美股或港股期權合約，最多返回 1000 條記錄，`total` 可能封頂為 1000。返回合約代碼、行權價與到期信息、權利金、價外程度、區間與年化收益率及行權概率；需登錄且具備對應市場期權實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `option_market` | string | 查詢 | 是 | 期權市場：`US_SECURITY`（美股股票）、`HK_SECURITY`（港股股票） |
| `seller_type` | string | 查詢 | 是 | 賣方策略：`COVERED_CALL`（備兌看漲）、`CASH_SECURED_PUT`（現金擔保看跌） |
| `sort_type` | string | 查詢 | 否 | 排序字段，默認 `ANNUALIZED_RETURN`；可選 `ANNUALIZED_RETURN`、`INTERVAL_RETURN`、`ITM_PROBABILITY`、`PREMIUM` |
| `is_asc` | boolean | 查詢 | 否 | 是否升序排列，默認 `false`（降序） |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/option-seller-screener?option_market=US_SECURITY&seller_type=COVERED_CALL" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 命中的期權合約列表，最多 1000 條；無數據時為空數組 |
| `items[].code` | string | 期權合約代碼，如 `US.TQQQ261123C42000` |
| `items[].name` | string | 期權合約名稱；無數據時為 `null` |
| `items[].option_type` | string | 期權方向：`CALL`（看漲）、`PUT`（看跌）、`UNKNOWN`（未知） |
| `items[].strike_price` | string | 行權價（十進制數字字符串） |
| `items[].strike_timestamp` | integer | 到期日時間戳，Unix 微秒 |
| `items[].left_days` | integer | 距到期天數 |
| `items[].option_price` | string | 期權價格（十進制數字字符串） |
| `items[].stock_price` | string | 標的現價（十進制數字字符串） |
| `items[].premium` | string | 單張合約權利金（十進制數字字符串） |
| `items[].otm_degree` | number | 價外程度（小數比率，非百分數；如 `0.01941` 表示 `1.941%`，不同於下方百分數字段） |
| `items[].iv` | number | 隱含波動率（IV），百分數 |
| `items[].interval_return` | number | 區間收益率，百分數 |
| `items[].annualized_return` | number | 年化收益率，百分數 |
| `items[].itm_probability` | number | 到期處於價內（被行權）概率，百分數 |
| `items[].striked_interval_return` | number | 被行權區間收益率，百分數（僅 `COVERED_CALL` 返回，`CASH_SECURED_PUT` 時省略） |
| `items[].striked_annualized_return` | number | 被行權年化收益率，百分數（僅 `COVERED_CALL` 返回，`CASH_SECURED_PUT` 時省略） |
| `items[].owner` | string | 標的代碼，如 `US.TQQQ`；標的未知時省略 |
| `total` | integer | 命中總數（可能封頂為 1000） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "code": "US.TQQQ261123C42000",
        "name": "TQQQ 261123 42.00C",
        "option_type": "CALL",
        "strike_price": "42",
        "strike_timestamp": 1795410000000000,
        "left_days": 1,
        "option_price": "1.75",
        "stock_price": "41.2",
        "premium": "175",
        "otm_degree": 0.01941,
        "iv": 292.447,
        "interval_return": 4.435,
        "annualized_return": 2354.475,
        "itm_probability": 37.453,
        "striked_interval_return": 6.463,
        "striked_annualized_return": 3430.807,
        "owner": "US.TQQQ"
      }
    ],
    "total": 1000
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如缺少 `seller_type` 或枚舉值無效 |
| -9 | permission_denied | 未登錄或未開通對應市場期權實時行情權限 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數等待後再請求 |

## 說明

默認篩選條件為：標的市值大於 100 億、最新價大於 1 美元、標的期權總成交量與總持倉量均大於 0；合約距到期天數大於 0、買一價與賣一價均大於 0.01、價外程度大於 0%、合約成交量與持倉量均大於 0。
