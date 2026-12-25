---
title: 期權篩選
sidebar_position: 3
---

# 期權篩選

<Badge type="tip" text="POST" /> `/api/v1.0/quote/option-screen`

在指定的市場品類（美股、港股、日股 × 股票、指數、期貨）下，按 `strategy` 表達的多組篩選條件（標的、行權價、到期日、期權方向、希臘字母、隱含波動率、期權鏈統計等）從期權市場合約中篩選，支持排序、按需返回字段（`field_filter`）與分頁。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `strategy` | object | 請求體 | 是 | 篩選策略（最大 JSON 長度 100000 字節），結構 `{market_category_list, filter_group_list}`。`market_category_list`：`0`=US_STOCK、`1`=US_INDEX、`2`=US_FUTURE、`3`=HK_STOCK、`4`=HK_INDEX、`5`=JP_STOCK、`6`=JP_INDEX（多項取並集，傳入未支持值返回 `-5 backend_biz_error`）。`filter_group_list` 多組取交集，組內僅能在 `underlying_list`、`option_list`、`chain_list`、`combo_list` 中擇一非空（同字段指標數組取並集） |
| `strategy_param` | object | 請求體 | 否 | 策略附加參數（最大 JSON 長度 10000 字節）；僅當策略以自選股或股票篩選結果作為標的來源時必傳：`watch_stock_id_list` 或 `stock_screener_stock_id_list` |
| `field_filter` | object | 請求體 | 否 | 聲明需要返回的合約與標的字段；未傳或傳 `{}` 時僅 `code` 為非空值，可空字段返回 `null`，嵌套統計對象返回 `{}`，`price`/`change_ratio` 等數值字段省略。整型佔位字段支持 `1`、布爾或字符串，但 `option_name` 與 `product_code` 必須傳字符串（如 `"x"`）；嵌套對象按 `underlying_info`、`chain`、`vol_avg`、`oi_avg` 聲明，`strike_price` 與 `change_ratio` 需分別傳 `hp_strike_price: 1` 與 `chg_ratio: 1` |
| `sort_obj` | object | 請求體 | 否 | 排序方式（最大 JSON 長度 10000 字節），結構 `{sort_field, is_asc}`；`sort_field` 僅設置 1 個字段（如 `{"volume": 1}`），`is_asc` 支持布爾值或整數（`true`/非 `0` 升序，`false`/`0`/不傳降序）。不傳時默認按成交量降序 |
| `next_key` | string | 請求體 | 否 | 翻頁遊標；首頁不傳或傳空串，後續回傳上一頁響應中的 `pagination.next_key`，最長 1000 字符，格式 `^(-?[0-9]+)?$` |
| `limit` | integer | 請求體 | 否 | 單頁返回條數，默認 `100`，範圍 `0~1000` |
| `request_exact_data` | integer | 請求體 | 否 | 是否返回合約明細，默認 `1`：`0`（僅返回命中數，`option_list` 為空，且 `match_count` 與 `pagination.total` 封頂 `9999`）、`1`（返回合約明細） |

## 請求示例

```bash
curl -s -X POST "https://webapi.futunn.com/api/v1.0/quote/option-screen" \
  -H "Authorization: Bearer <AccessToken>" \
  -H "Content-Type: application/json" \
  -d '{
    "strategy": {
      "market_category_list": [0],
      "filter_group_list": [
        {
          "underlying_list": [
            {
              "indicator_type": 101,
              "indicator_value": {
                "value_list": [205189]
              }
            }
          ]
        },
        {
          "option_list": [
            {
              "indicator_type": 1003,
              "indicator_value": {
                "value_list": [1]
              }
            }
          ]
        }
      ]
    },
    "field_filter": {
      "option_name": "x",
      "hp_strike_price": 1,
      "strike_date": 1,
      "option_type": 1,
      "left_day": 1,
      "price": 1,
      "chg_ratio": 1,
      "volume": 1,
      "open_interest": 1,
      "implied_volatility": 1,
      "delta": 1,
      "product_code": "x",
      "underlying_info": {
        "stock_id": 1,
        "price": 1,
        "iv": 1,
        "hv": 1,
        "iv_rank": 1
      }
    },
    "sort_obj": {
      "sort_field": {
        "volume": 1
      }
    },
    "limit": 2
  }'
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `option_list` | object[] | 篩選命中的期權合約列表；無數據或 `request_exact_data=0` 時為空數組 |
| `option_list[].code` | string | 期權合約代碼，如 `US.AAPL261123C355000` |
| `option_list[].option_name` | string | 期權合約名稱，如 `AAPL 261123 355.00C`（需傳 `option_name: "x"`，否則為 `null`） |
| `option_list[].strike_price` | number | 行權價，如 `355`（需在 `field_filter` 中傳 `hp_strike_price: 1`） |
| `option_list[].strike_date` | string | 行權日期，格式 `yyyyMMdd`（十進制數字字符串，如 `"20261123"`） |
| `option_list[].option_type` | string | 期權方向：`CALL`（認購）、`PUT`（認沽） |
| `option_list[].exercise_type` | string | 行權方式：`AMERICAN`（美式）、`EUROPEAN`（歐式）、`BERMUDA`（百慕大） |
| `option_list[].expiration_type` | string | 到期週期：`MONTH`（月）、`WEEK`（周）、`END_OF_MONTH`（月末）、`QUARTERLY`（季）、`WEEKMON`/`WEEKTUE`/`WEEKWED`/`WEEKTHU`/`WEEKFRI`（週一至週五結算） |
| `option_list[].in_the_money` | string | 價內外狀態：`IN_THE_MONEY`（實值/價內）、`OUT_OF_THE_MONEY`（虛值/價外） |
| `option_list[].left_day` | integer | 距離到期天數 |
| `option_list[].price` | number | 最新價 |
| `option_list[].mid_price` | number | 買賣中間價 |
| `option_list[].bid_price` | number | 買一價 |
| `option_list[].ask_price` | number | 賣一價 |
| `option_list[].bid_ask_spread` | number | 買賣價差 |
| `option_list[].bid_volume` | string | 買一量（張，十進制數字字符串） |
| `option_list[].ask_volume` | string | 賣一量（張，十進制數字字符串） |
| `option_list[].bid_ask_volume_ratio` | number | 買賣量比，百分數 |
| `option_list[].change_ratio` | number | 漲跌幅，百分數（需在 `field_filter` 中傳 `chg_ratio: 1`） |
| `option_list[].volume` | string | 成交量（張，十進制數字字符串） |
| `option_list[].turnover` | number | 成交額 |
| `option_list[].open_interest` | string | 未平倉量（張，十進制數字字符串） |
| `option_list[].open_interest_market_cap` | number | 未平倉市值 |
| `option_list[].oi_day_chg` | string | 持倉量日變化量（張，正值增倉、負值減倉，十進制數字字符串） |
| `option_list[].oi_week_chg` | string | 持倉量周變化量（張，正值增倉、負值減倉，十進制數字字符串） |
| `option_list[].vol_day_chg_ratio` | number | 成交量日變化率，百分數 |
| `option_list[].oi_day_chg_ratio` | number | 持倉量日變化率，百分數 |
| `option_list[].vol_week_chg_ratio` | number | 成交量周變化率，百分數 |
| `option_list[].oi_week_chg_ratio` | number | 持倉量周變化率，百分數 |
| `option_list[].vol_oi_ratio` | number | 成交量/持倉量比，百分數 |
| `option_list[].oi_day_market_cap_chg` | number | 持倉市值日變化（正值增倉市值、負值減倉市值） |
| `option_list[].oi_week_market_cap_chg` | number | 持倉市值周變化（正值增倉市值、負值減倉市值） |
| `option_list[].vol_avg` | object | 多日成交量均值（需在 `field_filter` 中聲明 `vol_avg: {five: 1, ten: 1, twenty: 1, thirty: 1}`） |
| `option_list[].vol_avg.five` | number | 近 5 日成交量均值 |
| `option_list[].vol_avg.ten` | number | 近 10 日成交量均值 |
| `option_list[].vol_avg.twenty` | number | 近 20 日成交量均值 |
| `option_list[].vol_avg.thirty` | number | 近 30 日成交量均值 |
| `option_list[].oi_avg` | object | 多日持倉量均值（需在 `field_filter` 中聲明 `oi_avg: {five: 1, ten: 1, twenty: 1, thirty: 1}`） |
| `option_list[].oi_avg.five` | number | 近 5 日持倉量均值 |
| `option_list[].oi_avg.ten` | number | 近 10 日持倉量均值 |
| `option_list[].oi_avg.twenty` | number | 近 20 日持倉量均值 |
| `option_list[].oi_avg.thirty` | number | 近 30 日持倉量均值 |
| `option_list[].premium` | number | 權利金（期權金） |
| `option_list[].implied_volatility` | number | 隱含波動率（IV），百分數 |
| `option_list[].history_volatility` | number | 歷史波動率（HV），百分數 |
| `option_list[].iv_hv_ratio` | number | IV/HV 比率，百分數 |
| `option_list[].delta` | number | Delta 希臘字母值 |
| `option_list[].gamma` | number | Gamma 希臘字母值 |
| `option_list[].vega` | number | Vega 希臘字母值 |
| `option_list[].theta` | number | Theta 希臘字母值 |
| `option_list[].rho` | number | Rho 希臘字母值 |
| `option_list[].leverage_ratio` | number | 槓桿比率 |
| `option_list[].effective_gearing` | number | 實際槓桿 |
| `option_list[].buy_to_bep` | number | 買方距打和點距離，百分數 |
| `option_list[].sell_to_bep` | number | 賣方距打和點距離，百分數 |
| `option_list[].buy_profit_probability` | number | 買方盈利概率，百分數 |
| `option_list[].sell_profit_probability` | number | 賣方盈利概率，百分數 |
| `option_list[].intrinsic_value_per` | number | 內在價值佔比，百分數 |
| `option_list[].time_value_per` | number | 時間價值佔比，百分數 |
| `option_list[].itm_degree` | number | 實值程度，百分數 |
| `option_list[].otm_degree` | number | 虛值程度，百分數 |
| `option_list[].itm_probability` | number | 到期實值概率，百分數 |
| `option_list[].otm_probability` | number | 到期虛值概率，百分數 |
| `option_list[].sell_annualized_return` | number | 賣方年化收益率，百分數 |
| `option_list[].interval_return` | number | 區間收益率，百分數 |
| `option_list[].striked_interval_return` | number | 行權後區間收益率，百分數 |
| `option_list[].striked_annualized_return` | number | 行權後年化收益率，百分數 |
| `option_list[].multiplier` | number | 合約乘數 |
| `option_list[].contract_share_size` | number | 每張合約股數 |
| `option_list[].strike_date_timestamp` | integer | 行權日時間戳，Unix 毫秒 |
| `option_list[].is_first_expiry_after_earnings` | boolean | 是否為下一次財報發佈後 30 天內首個到期的期權到期日；為 `false` 或無數據時省略 |
| `option_list[].underlying_instrument_type_v2` | integer | 標的品類（證券品類數值），用於區分正股、ETF、指數、期貨等 |
| `option_list[].product_code` | string | 期權鏈 `product_code`（部分市場為標的股票代碼，如 `AAPL`；需在 `field_filter` 中傳字符串佔位如 `product_code: "x"`） |
| `option_list[].spread_table_code` | integer | 價位表代碼（靜態展示字段） |
| `option_list[].composite_score` | string | 期權綜合評分（賣方指標） |
| `option_list[].chain` | object | 期權鏈統計信息（需在 `field_filter` 中按 `chain: {expect_move: 1, ivx: 1, call_volume: 1, put_volume: 1, volume: 1}` 聲明） |
| `option_list[].chain.expect_move` | number | 按標的幣種計價的預期波動金額 × `100`（實際預期波動金額 = 返回值 / `100`，如 `685.6` 表示 `6.856`；按 `indicator_type=20000` 篩選時傳入金額 × `10^5`） |
| `option_list[].chain.ivx` | number | 到期日 IVX，百分數 |
| `option_list[].chain.call_volume` | string | Call 成交量（張，十進制數字字符串） |
| `option_list[].chain.put_volume` | string | Put 成交量（張，十進制數字字符串） |
| `option_list[].chain.volume` | string | 總成交量（張，十進制數字字符串） |
| `option_list[].underlying` | object | 標的資產期權統計（需在 `field_filter` 中按 `underlying_info: {...}` 聲明） |
| `option_list[].underlying.stock_id` | string | 標的 `stock_id`（十進制數字字符串） |
| `option_list[].underlying.volume` | string | 標的全部期權總成交量（張，十進制數字字符串） |
| `option_list[].underlying.open_interest` | string | 標的全部期權總持倉量（張，十進制數字字符串） |
| `option_list[].underlying.iv` | number | 標的 IV，百分數 |
| `option_list[].underlying.hv` | number | 標的 30 日曆史波動率（HV），百分數 |
| `option_list[].underlying.iv_rank` | number | IV Rank，百分數 |
| `option_list[].underlying.iv_percentile` | number | IV Percentile，百分數 |
| `option_list[].underlying.iv_chg` | number | 標的 IV 變化量，百分點 |
| `option_list[].underlying.iv_chg_ratio` | number | 標的 IV 變化率，百分數 |
| `option_list[].underlying.iv_hv_ratio` | number | 標的 IV/HV 比值，百分數（如 IV=30%、HV=15% 返回 `200`） |
| `option_list[].underlying.iv_hv_spread` | number | 標的 IV 與 HV 差值，百分點 |
| `option_list[].underlying.market_cap` | number | 標的市值（僅股票/ETF 有效） |
| `option_list[].underlying.price` | number | 標的最新價 |
| `option_list[].underlying.change_ratio` | number | 標的漲跌幅，百分數 |
| `option_list[].underlying.index_type` | integer / null | 指數類型數值（與 `stock_id` 共同區分大小恒指、國指、日經等指數期權；請求該字段時非指數標的返回 `0`，未請求時為 `null`） |
| `option_list[].underlying.earnings` | object | 標的財報波動統計（需在 `field_filter` 的 `underlying_info.earnings` 中聲明所需子字段） |
| `option_list[].underlying.earnings.report_timestamp` | integer | 最新財報發佈時間戳，Unix 毫秒 |
| `option_list[].underlying.earnings.iv_crush_avg_one` | number | 近 1 次財報 IV Crush 均值，百分數 |
| `option_list[].underlying.earnings.iv_crush_avg_two` | number | 近 2 次財報 IV Crush 均值，百分數 |
| `option_list[].underlying.earnings.iv_crush_avg_three` | number | 近 3 次財報 IV Crush 均值，百分數 |
| `option_list[].underlying.earnings.iv_crush_avg_four` | number | 近 4 次財報 IV Crush 均值，百分數 |
| `match_count` | integer | 滿足篩選條件的期權真實總數（`request_exact_data=1` 時不受 `1000` 上限限制；`request_exact_data=0` 時封頂 `9999`） |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `has_more` | boolean | 是否還有下一頁 |
| `next_key` | string | 下一頁遊標；`has_more` 為 `true` 時原樣回傳為下一次請求的 `next_key`，無更多頁時為 `"-1"` |
| `total` | integer | 可枚舉記錄數（`request_exact_data=1` 時最多枚舉前 `1000` 條，`total <= 1000`；`request_exact_data=0` 時封頂 `9999`） |

## 響應示例

以下示例為請求全部主要期權與標的統計字段時的實際響應首條記錄（未聲明或無數據的字段會省略或返回 `null`/`{}`）：

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "match_count": 1727,
    "option_list": [
      {
        "ask_price": 0.38,
        "ask_volume": "99",
        "bid_ask_spread": 0.09,
        "bid_ask_volume_ratio": 1.01,
        "bid_price": 0.29,
        "bid_volume": "1",
        "buy_profit_probability": 1.172,
        "buy_to_bep": 3.415,
        "chain": {
          "call_volume": "49559",
          "expect_move": 685.6,
          "ivx": 35.241,
          "put_volume": "87960",
          "volume": "137519"
        },
        "change_ratio": -73.745,
        "code": "US.AAPL261123C355000",
        "composite_score": null,
        "contract_share_size": 100,
        "delta": 0.08888,
        "effective_gearing": 91.168,
        "exercise_type": "AMERICAN",
        "expiration_type": "WEEK",
        "gamma": 0.01955,
        "implied_volatility": 55.934,
        "in_the_money": "OUT_OF_THE_MONEY",
        "interval_return": 0.097,
        "intrinsic_value_per": 0,
        "itm_degree": -3.317,
        "itm_probability": 1.381,
        "left_day": 0,
        "leverage_ratio": 1025.671,
        "mid_price": 0.335,
        "multiplier": 100,
        "oi_avg": {},
        "oi_day_chg": "518",
        "oi_day_chg_ratio": 69.717,
        "oi_day_market_cap_chg": 17612,
        "oi_week_chg": "942",
        "oi_week_chg_ratio": 295.297,
        "oi_week_market_cap_chg": 32028,
        "open_interest": "1261",
        "open_interest_market_cap": 42874,
        "option_name": "AAPL 261123 355.00C",
        "option_type": "CALL",
        "otm_degree": 3.317,
        "otm_probability": 98.619,
        "premium": 33.5,
        "price": 0.34,
        "product_code": "AAPL",
        "rho": 0.00055,
        "sell_annualized_return": 55.073,
        "sell_profit_probability": 98.827,
        "spread_table_code": 81,
        "strike_date": "20261123",
        "strike_date_timestamp": 1795410000000,
        "strike_price": 355,
        "striked_annualized_return": 1929.214,
        "striked_interval_return": 3.418,
        "theta": -0.9693,
        "time_value_per": 100,
        "turnover": 642556,
        "underlying": {
          "change_ratio": -1.904,
          "earnings": {
            "iv_crush_avg_four": 5.85,
            "iv_crush_avg_one": 6.06,
            "iv_crush_avg_three": 5.283,
            "iv_crush_avg_two": 4.998,
            "report_timestamp": 1793653200000
          },
          "hv": 26.972,
          "index_type": 0,
          "iv": 34.556,
          "iv_chg": 6.844,
          "iv_chg_ratio": 24.696,
          "iv_hv_ratio": 128.118,
          "iv_hv_spread": 7.584,
          "iv_percentile": 99.206,
          "iv_rank": 92.893,
          "market_cap": 4978144265920,
          "open_interest": "5799806",
          "price": 342.56,
          "stock_id": "205189",
          "volume": "1370206"
        },
        "underlying_instrument_type_v2": null,
        "vega": 0.02366,
        "vol_avg": {},
        "vol_oi_ratio": 702.141,
        "volume": "8854"
      }
    ]
  },
  "pagination": {
    "has_more": true,
    "next_key": "2",
    "total": 1000
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如缺少 `strategy`、`limit` 超出 `0~1000`、非法 `next_key`、`request_exact_data` 非 `0`/`1`、`market_category_list`/`value_list` 包含非數字字符串，或 `field_filter`/`sort_field` 中 `option_name`/`product_code` 傳了非字符串 |
| -5 | backend_biz_error / internal_error | 篩選服務返回業務錯誤或內部異常，例如 `market_category_list` 傳入未支持的枚舉值 |
| -9 | permission_denied | 當前賬號缺少期權篩選權限 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數等待後再請求 |

## 說明

- **市場與策略約束**：`strategy.market_category_list` 支持 `0`（US_STOCK）、`1`（US_INDEX）、`2`（US_FUTURE）、`3`（HK_STOCK）、`4`（HK_INDEX）、`5`（JP_STOCK）、`6`（JP_INDEX）；傳入未支持枚舉值（如 `99`）返回 `-5 backend_biz_error`。`filter_group_list` 中每組只能在 `underlying_list`、`option_list`、`chain_list`、`combo_list` 中擇一非空。
- **按需返回字段（`field_filter`）**：不傳 `field_filter` 或傳 `{}` 時，響應僅保留 `code` 為非空值，其他可空標量返回 `null`，`vol_avg`、`oi_avg`、`chain`、`underlying.earnings` 返回 `{}`，`price`、`change_ratio`、`implied_volatility` 等數值字段省略。若需行權價、漲跌幅或標的信息，請在 `field_filter` 中分別聲明 `hp_strike_price: 1`、`chg_ratio: 1` 與 `underlying_info: {...}`。
- **請求參數規範化規則**：
  - 嵌套字段同時支持 snake_case 與 camelCase（如 `marketCategoryList`、`valueList`、`filterGroupList`、`fieldFilter`、`sortObj`、`sortField`、`isAsc`、`optionName`、`productCode`）。
  - `strategy.market_category_list` 與 `value_list` 僅接受整數、十進制整數字符串或布爾值（`true` 轉為 `1`，`false` 轉為 `0`）；傳入非數字字符串（包括 `indicator_type=1006` 傳 `"AAPL"`）將被攔截並返回 `-3 invalid_parameter`，按標的篩選建議使用 `indicator_type=101` 傳 `stock_id`。
  - `field_filter` 與 `sort_obj.sort_field` 中大多數整型佔位字段支持 `1`、布爾或字符串，但 `option_name` 與 `product_code` 必須傳字符串（如 `"x"`），傳數字會返回 `-3 invalid_parameter`。
  - `sort_obj.is_asc` 支持布爾值（`true` 轉為 `1`，`false` 轉為 `0`）或整數。
  - 篩選區間值（`min_value` / `max_value`，例如放大 `10^9` 倍的行權價）超過 `2^53` 時請傳十進制整數字符串，避免浮點精度丟失。
- **分頁與數量統計**：單次篩選最多隻能分頁枚舉前 `1000` 條合約（`pagination.total <= 1000`），而 `data.match_count` 返回不受 `1000` 限制的真實命中總數；當 `request_exact_data=0` 時，不返回合約明細且 `data.match_count` 與 `pagination.total` 均封頂 `9999`。
