---
title: 股票篩選
sidebar_position: 1
---

# 股票篩選

<Badge type="tip" text="POST" /> `/api/v1.0/quote/stock-screen`

組合多個篩選條件對全市場標的進行過濾、排序與分頁，並按 `retrieve_queries` 返回指定因子的取值結果。窩輪篩選與期權篩選請分別使用 `/api/v1.0/quote/warrant-screen` 與 `/api/v1.0/quote/option-screen`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `screen_queries` | object[] | 請求體 | 是 | 篩選條件數組（1~10000 項）。每項為以下 11 種查詢對象之一：`simple_field_query`、`plate_query`、`simple_property_query`、`cumulative_property_query`、`financial_property_query`、`indicator_positional_query`、`indicator_pattern_query`、`featured_property_query`、`broker_holdings_query`、`kline_shape_query`、`option_query`。區間條件使用 `lower={value, includes}` 與 `upper={value, includes}`，`value` 需按因子倍率預放大 |
| `retrieve_queries` | object[] | 請求體 | 否 | 取值因子數組（最多 10000 項）。每項為以下 9 種取值對象之一：`basic_property`、`simple_property`、`cumulative_property`、`financial_property`、`featured_property`、`indicator_property`、`broker_property`、`kline_shape_property`、`option_property`。返回 `results` 按該數組順序對齊 |
| `sort` | object | 請求體 | 否 | 單字段排序對象（與 `sorts` 同時傳入時 `sorts` 優先），結構如 `{direction, simple_property: {name}}`（也可使用 `cumulative_property`、`financial_property`、`featured_property`）。`direction`：`1` 升序、`2` 降序（缺省默認值）、`3` 絕對值升序、`4` 絕對值降序 |
| `sorts` | object[] | 請求體 | 否 | 多級排序條件列表（最多 10000 項），按數組順序分主次；每項省略 `direction` 時默認降序（`2`） |
| `next_key` | string | 請求體 | 否 | 翻頁遊標；首頁不傳或傳空串，後續回傳上一頁響應中的 `pagination.next_key`，最長 1000 字符，格式 `^(-?[0-9]+)?$` |
| `limit` | integer | 請求體 | 否 | 單頁返回條數，默認 `200`，有效範圍 `0~300` |
| `watchlist_stock_ids` | integer[] | 請求體 | 否 | 自選股 `stock_id` 列表（最多 10000 項），僅在配合自選範圍篩選時傳入；頂層數組項須為 JSON 整數 |
| `holding_stock_ids` | integer[] | 請求體 | 否 | 持倉股 `stock_id` 列表（最多 10000 項），僅在配合持倉範圍篩選時傳入；頂層數組項須為 JSON 整數 |
| `user_stock_list_mode` | integer | 請求體 | 否 | 選股範圍限定：`0`（不限制）、`1`（僅自選）、`2`（僅持倉） |

## 請求示例

```bash
curl -s -X POST "https://webapi.futunn.com/api/v1.0/quote/stock-screen" \
  -H "Authorization: Bearer <AccessToken>" \
  -H "Content-Type: application/json" \
  -d '{
    "screen_queries": [
      {
        "simple_field_query": {
          "simple_field": "MARKET",
          "screen_value_list": [1]
        }
      }
    ],
    "retrieve_queries": [
      {
        "simple_property": {
          "name": "MARKET_CAP"
        }
      },
      {
        "simple_property": {
          "name": "PE_TTM"
        }
      }
    ],
    "sort": {
      "direction": "DESC",
      "simple_property": {
        "name": 2301
      }
    },
    "limit": 10
  }'
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 篩選命中的股票列表；無匹配結果時為空數組 |
| `items[].code` | string | 股票代碼（含市場前綴），如 `HK.00700` |
| `items[].name` | string | 股票英文簡稱，如 `TENCENT` |
| `items[].sc_name` | string | 股票簡體中文名稱，如 `腾讯控股` |
| `items[].tc_name` | string | 股票繁體中文名稱，如 `騰訊控股` |
| `items[].results` | object[] | 按 `retrieve_queries` 順序返回的因子取值結果列表；未傳 `retrieve_queries` 或無返回結果時為 `null`。每項結構由請求因子類型決定（如 `simple_property_result`、`financial_property_result` 等） |
| `items[].results[].simple_property_result` | object | 行情/估值因子取值結果對象（其他因子類型使用對應的結果對象名稱） |
| `items[].results[].simple_property_result.property.name` | integer | 因子 ID，與 `retrieve_queries` 中的 `name` 對應 |
| `items[].results[].simple_property_result.res.result_type` | integer | 結果類型：`1`（double）、`2`（int）、`3`（string） |
| `items[].results[].simple_property_result.res.ival` | string | 整數原始值（十進制數字字符串，含因子倍率） |
| `items[].results[].simple_property_result.res.dval` | number | 浮點原始值（含因子倍率） |
| `items[].results[].simple_property_result.res.sval` | string | 字符串原始值 |
| `items[].results[].simple_property_result.value` | string | 與 `res` 對應的原始值字符串 |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `has_more` | boolean | 是否還有下一頁 |
| `next_key` | string | 下一頁遊標；`has_more` 為 `true` 時原樣回傳為下一次請求的 `next_key` |
| `total` | integer | 符合篩選條件的標的記錄總數 |

## 響應示例

以下響應示例對應上述請求中篩選結果的第一條記錄：

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "code": "HK.00700",
        "name": "TENCENT",
        "results": [
          {
            "simple_property_result": {
              "value": "3071495423236200",
              "property": {
                "name": 2301
              },
              "res": {
                "result_type": 2,
                "ival": "3071495423236200"
              }
            }
          },
          {
            "simple_property_result": {
              "value": "1117285",
              "property": {
                "name": 2303
              },
              "res": {
                "result_type": 2,
                "ival": "1117285"
              }
            }
          }
        ],
        "sc_name": "腾讯控股",
        "tc_name": "騰訊控股"
      }
    ]
  },
  "pagination": {
    "has_more": true,
    "next_key": "10",
    "total": 2816
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如 `screen_queries` 為空、`limit` 超出 `0~300`、`next_key` 格式非法、頂層 `watchlist_stock_ids`/`holding_stock_ids` 包含非整數，或嵌套枚舉字段傳入無法識別的字符串別名 |
| -5 | backend_biz_error / internal_error | 篩選服務返回業務錯誤或內部異常 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數等待後再請求 |

## 說明

- **支持市場與查詢範圍**：按市場篩選時（`simple_field=1`），支持 `1`（香港）、`2`（美國）、`3`（A 股）、`4`（新加坡）、`5`（加拿大）、`6`（澳大利亞）、`7`（日本）、`8`（馬來西亞）。`broker_holdings_query` 與 `kline_shape_query` 僅適用於香港市場；`option_query` 需標的具備期權。
- **11 類篩選與 9 類取值對象**：
  - 篩選對象（`screen_queries`）：`simple_field_query`、`plate_query`、`simple_property_query`、`cumulative_property_query`、`financial_property_query`、`indicator_positional_query`、`indicator_pattern_query`、`featured_property_query`、`broker_holdings_query`、`kline_shape_query`、`option_query`。
  - 取值對象（`retrieve_queries`）：`basic_property`、`simple_property`、`cumulative_property`、`financial_property`、`featured_property`、`indicator_property`、`broker_property`、`kline_shape_property`、`option_property`。對應結果字段分別為 `basic_property_result`、`simple_property_result`、`cumulative_property_result`、`financial_property_result`、`featured_property_result`、`indicator_property_result`、`broker_property_result`、`kline_shape_property_results` 與 `option_property_results`。其中 `basic_property` 的 `1101` 返回標的代碼、`1102` 返回英文名稱、`1103` 返回空串；`option_property_results` 為僅含 `property` 與 `res` 的對象（不含 `value` 字段）；因子無數據時 `res` 僅含 `result_type` 且 `value` 返回 `"0"`。
- **因子數值倍率還原**：根據 `property.name` 對應倍率還原原始整數值。例如市值 `2301` 與普通最新價 `2201` 除以 `1000`（上例中 `3071495423236200 / 1000 = 3071495423236.2` 港元），滾動市盈率 `2303` 除以 `100000`（`1117285 / 100000 = 11.17285`），高精度價格與漲跌額 `2220~2227` 除以 `10^9`。
- **請求參數規範化規則**：
  - 支持 snake_case 與 camelCase 字段名；嵌套列表字段 `screen_value_list`、`plate_id_list`、`value_set` 接受整數、整數字符串或布爾值（`true` 轉為 `1`，`false` 轉為 `0`），傳入非整數字符串會返回 `-3 invalid_parameter`。
  - 布爾字段 `period_average` 接受布爾值（`true` 轉為 `1`，`false` 轉為 `0`）或整數；其他未排除的標量字段若傳入十進制整數字符串會自動轉為整數。
  - `sort` 與 `sorts` 中的項省略 `direction` 時默認取 `2`（降序）。
  - 以下枚舉字段支持大小寫不敏感字符串別名（連字符與空格視同下劃線），傳入未支持的非數字字符串將返回 `-3 invalid_parameter`：
    - `simple_field`：`MARKET`(1)、`EXCHANGE`(2)、`INDEX_ID`(3)、`USE_WATCHLIST_STOCKS`(4)、`HAS_ADR`(5)、`HAS_OPTION`(6)、`HAS_WARRANT`(7)、`HAS_FUTURE`(8)、`HAS_AH_STOCK`(9)、`IS_ISLAMIC`(10)、`NORTH_BOUND_ID`(11)、`MM_EXCLUSIVE_ID`(12)
    - `direction`：`ASC`/`ASCEND`/`ASCENDING`/`UP`(1)、`DESC`/`DESCEND`/`DESCENDING`/`DOWN`(2)、`ABS_ASC`/`ABS_ASCENDING`(3)、`ABS_DESC`/`ABS_DESCENDING`(4)
    - `position`：`ABOVE`/`OVER`(1)、`BELOW`/`UNDER`(2)、`CROSS_UP`/`CROSSUP`/`GOLDEN_CROSS`(3)、`CROSS_DOWN`/`CROSSDOWN`/`DEATH_CROSS`(4)
    - `period` / `period_type`：`1MIN`/`1M`(1)、`3MIN`(2)、`5MIN`(3)、`15MIN`(4)、`H`/`HOUR`/`1H`/`60MIN`/`60M`(5)、`30MIN`(6)、`D`/`DAY`/`DAILY`/`DAY_K`/`K_DAY`(11)、`W`/`WEEK`/`WEEKLY`(21)、`M`/`MONTH`/`MONTHLY`(31)
    - `name`：`LAST_PRICE`/`PRICE`(2201)、`MARKET_CAP`(2301)、`PE_TTM`/`PE`(2303)、`PB`/`PB_RATIO`(2304)、`DIVIDEND_YIELD`/`DIVIDEND_RATIO_TTM`(2305)、`NET_PROFIT`(4101)、`GROSS_MARGIN`(4108)、`DEBT_ASSET_RATIO`/`DEBT_TO_ASSET`/`DEBT_TO_ASSET_RATIO`(4109)、`ROE`(4110)、`BETA`(5203)；其他因子 ID 需傳入整數或整數字符串。
