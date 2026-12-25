---
title: 資金流向（歷史）
sidebar_position: 2
---

# 資金流向（歷史）

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/capital-flow/history`

獲取標的按日、周或月聚合的歷史資金流入流出時間序列，包括整體淨流入、主力淨流入、特大單/大單/中單/小單淨流入、主力成交佔比及累計主力淨流入。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `HK.00700`、`US.AAPL`、`CC.BTCUSD` |
| `period_type` | string | 查詢 | 否 | 聚合週期，默認 `DAY`；可選 `DAY`（日）、`WEEK`（周）、`MONTH`（月） |
| `start` | string | 查詢 | 否 | 起始日期，格式 `yyyy-MM-dd`（含當日）；不傳時不限下界 |
| `end` | string | 查詢 | 否 | 結束日期，格式 `yyyy-MM-dd`（含當日），首次請求時配合 `count` 從 `end` 往前取；翻頁時改用 `next_time` |
| `count` | integer | 查詢 | 否 | 最大返回數據點數，默認 `365`，範圍 `1~1000` |
| `next_time` | integer | 查詢 | 否 | 向更早時間翻頁的遊標（Unix 毫秒時間戳），回傳上一頁返回的 `data.next_time`；傳入非 `0` 值時優先級高於 `end`，`0` 表示不使用 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/capital-flow/history?period_type=DAY&count=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `flow_list` | object[] | 歷史資金流向記錄列表，按時間升序排列；無數據時為空數組 |
| `flow_list[].capital_flow_item_time` | integer | 數據時間，Unix 毫秒時間戳（按 `period_type` 對齊到日/周/月） |
| `flow_list[].in_flow` | number | 整體淨流入金額，單位為標的市場計價貨幣 |
| `flow_list[].main_in_flow` | number | 主力淨流入金額（特大單與大單合計），單位為標的市場計價貨幣 |
| `flow_list[].super_in_flow` | number | 特大單淨流入金額，單位為標的市場計價貨幣 |
| `flow_list[].big_in_flow` | number | 大單淨流入金額，單位為標的市場計價貨幣 |
| `flow_list[].mid_in_flow` | number | 中單淨流入金額，單位為標的市場計價貨幣 |
| `flow_list[].sml_in_flow` | number | 小單淨流入金額，單位為標的市場計價貨幣 |
| `flow_list[].main_deal_ratio` | number | 主力成交佔比（小數比率，如 `0.3457` 表示 `34.57%`）；缺省時省略 |
| `flow_list[].acc_main_in_flow` | number | 累計主力淨流入金額，單位為標的市場計價貨幣；缺省時省略 |
| `next_time` | integer | 下一頁遊標（Unix 毫秒時間戳，半開區間，已排除本頁最早一條）；僅當 `pagination.has_more` 為 `true` 時返回 |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `has_more` | boolean | 是否還有更早的數據可繼續翻頁；為 `false` 時停止 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "flow_list": [
      {
        "capital_flow_item_time": 1787846400000,
        "in_flow": 1611625460,
        "main_in_flow": 1376518700,
        "super_in_flow": 671901320,
        "big_in_flow": 704617380,
        "mid_in_flow": 118625760,
        "sml_in_flow": 116481000,
        "main_deal_ratio": 0.3457,
        "acc_main_in_flow": 1376518700
      },
      {
        "capital_flow_item_time": 1788105600000,
        "in_flow": 779770420,
        "main_in_flow": 316142660,
        "super_in_flow": 22870000,
        "big_in_flow": 293272660,
        "mid_in_flow": 96354280,
        "sml_in_flow": 367273480,
        "main_deal_ratio": 0.2021,
        "acc_main_in_flow": 1692661360
      }
    ],
    "next_time": 1787846399000
  },
  "pagination": {
    "has_more": true
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式非法、`period_type` 不在枚舉內、`start`/`end` 非合法日期或 `count` 越界 |
| -7 | invalid_symbol | 標的代碼不存在，或所屬市場/品類不支持歷史資金流向（如指數、港股窩輪/牛熊證） |
| -8 | unsupported | 當前市場不支持歷史資金流向查詢 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 支持 HK、US、SH、SZ、BJ、SG、JP、KR、BMS、AU、CA 市場的股票、ETF、REIT（含美股窩輪）及加密貨幣（`CC.*`）；指數與港股窩輪/牛熊證返回 `-7 invalid_symbol`。
- 翻頁規則：當 `pagination.has_more` 為 `true` 時，將響應 `data.next_time` 回傳至請求參數 `next_time` 即可獲取更早一頁數據；`has_more` 為 `false` 時省略 `data.next_time`。
- 日內分鐘級時間序列請使用[資金流向（日內）](./capital-flow)，當日分檔累計快照請使用[資金分佈](./capital-distribution)。
