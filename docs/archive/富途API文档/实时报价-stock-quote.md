---
title: 實時報價
sidebar_position: 2
---

# 實時報價

<Badge type="info" text="POST" /> `/api/v1.0/quote/stock-quote`

批量查詢最多 400 個標的的實時基礎報價與延伸擴展數據，包括常規量價、上市日期、期權擴展數據、期貨擴展數據、事件合約結算數據及美股/科創板盤前盤後夜盤數據。所需權限範圍：`quote:read`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `code_list` | string[] | 請求體 | 是 | 標的代碼列表，格式 `{market}.{code}`；數字貨幣綜合報價傳 `CC.{code}`（如 `CC.BTC`、`CC.BTCUSD`），指定交易所傳 `CC.{EX}.{code}`（如 `CC.HSK.BTCUSD`）。單次 `1` 到 `400` 個，需具備對應市場行情權限 |

## 請求示例

```bash
curl -s -X POST "https://webapi.futunn.com/api/v1.0/quote/stock-quote" \
  -H "Authorization: Bearer <AccessToken>" \
  -H "Content-Type: application/json" \
  -d '{"code_list":["HK.00700"]}'
```

## 響應字段

下表字段路徑均相對 `data`。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `quote_list` | object[] | 標的實時報價列表，按可查詢標的依次返回 |
| `quote_list[].code` | string | 標的代碼，格式 `{market}.{code}` |
| `quote_list[].name` | string | 標的英文名稱 |
| `quote_list[].sc_name` | string | 標的簡體中文名稱（無簡體名稱時可能與 `name` 相同） |
| `quote_list[].tc_name` | string | 標的繁體中文名稱（無繁體名稱時可能與 `name` 相同） |
| `quote_list[].data_time` | integer | 交易所常規報價更新時間戳（Unix 毫秒）；無數據時為 `0` |
| `quote_list[].data_date` | string | `data_time` 對應的市場當地日期，格式 `YYYY-MM-DD`（非交易日歸屬日期；夜盤時段仍按時間戳所在當地日曆日格式化）；`data_time` 為 `0` 時為 `""` |
| `quote_list[].last_price` | number | 當前行情價格（交易貨幣；當日無成交時仍可能返回前收價，不能僅憑該字段非零判斷當日有成交） |
| `quote_list[].open_price` | number | 今日開盤價（交易貨幣；未開盤或無數據時為 `0`） |
| `quote_list[].high_price` | number | 今日最高價（交易貨幣；未開盤或無數據時為 `0`） |
| `quote_list[].low_price` | number | 今日最低價（交易貨幣；未開盤或無數據時為 `0`） |
| `quote_list[].prev_close_price` | number | 昨日收盤價（交易貨幣；無數據時為 `0`） |
| `quote_list[].volume` | integer | 當日成交量；實際成交量 = 返回值 ÷ `10^volume_precision`（常規股票精度為 `0` 時直接對應股/份/張，數字貨幣如 `CC.BTCUSD` 精度可能為 `3`；本接口不返回 `volume_precision`，可從同一標的的[分時數據](./rt-data)接口獲取）；無該數據塊時為 `null`，有數據塊但無成交時為 `0` |
| `quote_list[].turnover` | number | 當日成交額（交易貨幣）；無成交時為 `0` |
| `quote_list[].turnover_rate` | number | 換手率，百分數形式（如 `0.209` 表示 `0.209%`）；不適用或無數據時為 `0` |
| `quote_list[].amplitude` | number | 振幅，百分數形式（如 `2.442` 表示 `2.442%`）；無數據時為 `0` |
| `quote_list[].sec_status` | string | 證券交易狀態（如 `NORMAL`、`LISTING`、`SUSPENDED`、`DELISTED`、`DARK_TRADING`、`N/A` 等，見下文取值與[命名詞典](../naming-dictionary#sec-status)） |
| `quote_list[].suspension` | boolean | 是否停牌（`true` 停牌，`false` 非停牌） |
| `quote_list[].dark_status` | string | 暗盤交易狀態（`N/A`、`TRADING`、`END`，見[命名詞典](../naming-dictionary#dark-status)） |
| `quote_list[].listing_date` | string | 上市日期，按對應市場當地時區格式化為 `YYYY-MM-DD`（如 `"2004-06-16"`）；期權、期貨、指數等無上市日期的品種為 `""` |
| `quote_list[].option_ex_data` | object | 期權擴展行情對象；始終返回，非期權時數值默認 `0`、字符串默認 `""` |
| `quote_list[].option_ex_data.strike_price` | number | 期權行權價（交易貨幣）；非期權或無數據時為 `0` |
| `quote_list[].option_ex_data.contract_size` | integer | 期權每張合約對應的正股股數/單位數；非期權或無數據時為 `0` |
| `quote_list[].option_ex_data.open_interest` | integer | 期權未平倉合約總張數；非期權或無數據時為 `0` |
| `quote_list[].option_ex_data.implied_volatility` | number | 期權隱含波動率，百分數形式（如 `363.763` 表示 `363.763%`）；非期權或無數據時為 `0` |
| `quote_list[].option_ex_data.premium` | number | 期權溢價率，百分數形式（如 `1.873` 表示 `1.873%`）；非期權或無數據時為 `0` |
| `quote_list[].option_ex_data.delta` | number | 期權 Delta 值；非期權或無數據時為 `0` |
| `quote_list[].option_ex_data.gamma` | number | 期權 Gamma 值；非期權或無數據時為 `0` |
| `quote_list[].option_ex_data.vega` | number | 期權 Vega 值；非期權或無數據時為 `0` |
| `quote_list[].option_ex_data.theta` | number | 期權 Theta 值；非期權或無數據時為 `0` |
| `quote_list[].option_ex_data.rho` | number | 期權 Rho 值；非期權或無數據時為 `0` |
| `quote_list[].option_ex_data.net_open_interest` | integer | 期權淨未平倉合約數；非期權或無數據時為 `0` |
| `quote_list[].option_ex_data.contract_nominal_value` | number | 期權單張合約名義價值（交易貨幣）；非期權或無數據時為 `0` |
| `quote_list[].option_ex_data.owner_lot_multiplier` | integer | 期權每手對應合約乘數整數倍率（如港股期權通常為 `1000`）；非期權或無數據時為 `0` |
| `quote_list[].option_ex_data.contract_multiplier` | integer | 期權合約乘數（如標準港股、美股期權為 `100`）；非期權或無數據時為 `0` |
| `quote_list[].option_ex_data.option_type` | string | 期權方向類型（`CALL`、`PUT`，非期權為 `""`），見[命名詞典](../naming-dictionary#option-type) |
| `quote_list[].option_ex_data.index_option_type` | integer | 期權所屬期權市場類別（`0` 非期權、`1` 港股期權、`2` 美股期權、`4` 日股期權；全部期權品種均按所屬期權市場賦值） |
| `quote_list[].option_ex_data.expiry_date_distance` | integer | 距離期權到期日的自然日天數（按標的所在市場當地時區日曆日計算，到期當日為 `0`，已過期為負值）；非期權為 `0` |
| `quote_list[].option_ex_data.option_area_type` | string | 期權行權方式（`AMERICAN`、`EUROPEAN`、`BERMUDA`，非期權為 `""`），見[命名詞典](../naming-dictionary#option-area-type) |
| `quote_list[].future_ex_data` | object | 期貨擴展行情對象；始終返回，非期貨時各子字段默認 `0` |
| `quote_list[].future_ex_data.last_settle_price` | number | 期貨上一交易日結算價（交易貨幣）；非期貨時為 `0` |
| `quote_list[].future_ex_data.position` | integer | 期貨當前持倉量（手/張）；非期貨時為 `0` |
| `quote_list[].future_ex_data.position_change` | integer | 期貨日內持倉量變化（相對於昨持倉增減，可為負值）；非期貨時為 `0` |
| `quote_list[].event_contract_ex_data` | object | 事件合約擴展行情對象；始終返回，非事件合約或未結算時數值默認 `0`、字符串默認 `""` |
| `quote_list[].event_contract_ex_data.settle_result` | integer | 事件合約結算結果（`0` 未結算/非事件合約、`1` 是/命中、`2` 否/未命中、`3` 其他特殊結算） |
| `quote_list[].event_contract_ex_data.settle_value` | number | 事件合約最終結算值；未結算或非事件合約時為 `0` |
| `quote_list[].event_contract_ex_data.settle_time` | integer | 事件合約結算時間戳（Unix 毫秒）；未結算或非事件合約時為 `0` |
| `quote_list[].event_contract_ex_data.open_interest` | string | 事件合約未平倉量（高精度十進制字符串，如 `"1640286.25"`）；無數據時為 `""` |
| `quote_list[].event_contract_ex_data.liquidity` | string | 事件合約流動性規模（高精度十進制字符串，如 `"21204.9504"`）；無數據時為 `""` |
| `quote_list[].pre_market` | object | 盤前交易行情對象（主要適用美股）；始終返回，無數據時各子字段默認 `0` |
| `quote_list[].pre_market.price` | number | 盤前最新成交價（交易貨幣）；無數據時為 `0` |
| `quote_list[].pre_market.high_price` | number | 盤前最高價（交易貨幣）；無數據時為 `0` |
| `quote_list[].pre_market.low_price` | number | 盤前最低價（交易貨幣）；無數據時為 `0` |
| `quote_list[].pre_market.volume` | integer | 盤前成交量（股/張）；無數據時為 `0` |
| `quote_list[].pre_market.turnover` | number | 盤前成交額（交易貨幣）；無數據時為 `0` |
| `quote_list[].pre_market.change_val` | number | 盤前漲跌額（交易貨幣）；無數據時為 `0` |
| `quote_list[].pre_market.change_rate` | number | 盤前漲跌幅，百分數形式（如 `1.25` 表示 `1.25%`）；無數據時為 `0` |
| `quote_list[].pre_market.amplitude` | number | 盤前振幅，百分數形式（如 `1.5348` 表示 `1.5348%`）；無數據時為 `0` |
| `quote_list[].after_market` | object | 盤後交易行情對象（適用美股盤後及上交所科創板盤後固定價格交易）；始終返回，無數據時各子字段默認 `0` |
| `quote_list[].after_market.price` | number | 盤後最新成交價（交易貨幣）；無數據時為 `0` |
| `quote_list[].after_market.high_price` | number | 盤後最高價（交易貨幣）；無數據時為 `0` |
| `quote_list[].after_market.low_price` | number | 盤後最低價（交易貨幣）；無數據時為 `0` |
| `quote_list[].after_market.volume` | integer | 盤後成交量（股/張）；上交所科創板自動取科創板盤後成交量，無數據時為 `0` |
| `quote_list[].after_market.turnover` | number | 盤後成交額（交易貨幣）；上交所科創板自動取科創板盤後成交額，無數據時為 `0` |
| `quote_list[].after_market.change_val` | number | 盤後漲跌額（交易貨幣）；無數據時為 `0` |
| `quote_list[].after_market.change_rate` | number | 盤後漲跌幅，百分數形式（如 `0.85` 表示 `0.85%`）；無數據時為 `0` |
| `quote_list[].after_market.amplitude` | number | 盤後振幅，百分數形式（如 `0.42` 表示 `0.42%`）；無數據時為 `0` |
| `quote_list[].overnight` | object | 夜盤交易行情對象（適用支持夜盤交易的美股等標的）；始終返回，無數據時各子字段默認 `0` |
| `quote_list[].overnight.price` | number | 夜盤最新成交價（交易貨幣）；無數據時為 `0` |
| `quote_list[].overnight.high_price` | number | 夜盤最高價（交易貨幣）；無數據時為 `0` |
| `quote_list[].overnight.low_price` | number | 夜盤最低價（交易貨幣）；無數據時為 `0` |
| `quote_list[].overnight.volume` | integer | 夜盤成交量（股/張）；無數據時為 `0` |
| `quote_list[].overnight.turnover` | number | 夜盤成交額（交易貨幣）；無數據時為 `0` |
| `quote_list[].overnight.change_val` | number | 夜盤漲跌額（交易貨幣）；無數據時為 `0` |
| `quote_list[].overnight.change_rate` | number | 夜盤漲跌幅，百分數形式（如 `0.62` 表示 `0.62%`）；無數據時為 `0` |
| `quote_list[].overnight.amplitude` | number | 夜盤振幅，百分數形式（如 `0.31` 表示 `0.31%`）；無數據時為 `0` |

### 跳過標的（頂層 skipped）

批量請求中若部分標的無法查詢而其餘標的可正常返回，響應頂層會攜帶 `skipped` 數組列出被跳過的標的及原因：

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `skipped[].code` | string | 被跳過的標的代碼 |
| `skipped[].reason` | string | 跳過原因：`permission_denied`（無權限）、`unsupported`（市場或品種不支持）、`invalid_symbol`（標的代碼無效） |

**常用枚舉取值補充**

| 字段 | 常見取值 |
| --- | --- |
| `sec_status` | 常見如 `NORMAL`、`LISTING`、`PURCHASING`、`SUBSCRIBING`、`DARK_TRADING`、`SUSPENDED`、`CALLED`、`EXPIRED`、`DELISTED`、`N/A`；完整列表見[命名詞典](../naming-dictionary#sec-status) |
| `dark_status` | `N/A`（非暗盤狀態）、`TRADING`（暗盤交易中）、`END`（暗盤已結束） |
| `option_ex_data.option_type` | `CALL`（認購/看漲）、`PUT`（認沽/看跌）、`""`（非期權） |
| `option_ex_data.option_area_type` | `AMERICAN`（美式）、`EUROPEAN`（歐式）、`BERMUDA`（百慕大）、`""`（非期權） |
| `option_ex_data.index_option_type` | `0`（非期權）、`1`（港股期權）、`2`（美股期權）、`4`（日股期權） |
| `event_contract_ex_data.settle_result` | `0`（未結算/非事件合約）、`1`（是/命中）、`2`（否/未命中）、`3`（其他特殊結算） |

## 響應示例

成功響應：

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "quote_list": [
      {
        "code": "HK.00700",
        "name": "TENCENT",
        "sc_name": "腾讯控股",
        "tc_name": "騰訊控股",
        "data_time": 1795406397000,
        "data_date": "2026-11-23",
        "last_price": 337.8,
        "open_price": 335,
        "high_price": 341.4,
        "low_price": 333,
        "prev_close_price": 344,
        "volume": 19037190,
        "turnover": 6395959548,
        "turnover_rate": 0.209,
        "amplitude": 2.442,
        "sec_status": "NORMAL",
        "suspension": false,
        "dark_status": "N/A",
        "listing_date": "2004-06-16",
        "option_ex_data": {
          "strike_price": 0,
          "contract_size": 0,
          "open_interest": 0,
          "implied_volatility": 0,
          "premium": 0,
          "delta": 0,
          "gamma": 0,
          "vega": 0,
          "theta": 0,
          "rho": 0,
          "net_open_interest": 0,
          "contract_nominal_value": 0,
          "owner_lot_multiplier": 0,
          "contract_multiplier": 0,
          "option_type": "",
          "index_option_type": 0,
          "expiry_date_distance": 0,
          "option_area_type": ""
        },
        "future_ex_data": {
          "last_settle_price": 0,
          "position": 0,
          "position_change": 0
        },
        "event_contract_ex_data": {
          "settle_result": 0,
          "settle_value": 0,
          "settle_time": 0,
          "open_interest": "",
          "liquidity": ""
        },
        "pre_market": {
          "price": 0,
          "high_price": 0,
          "low_price": 0,
          "volume": 0,
          "turnover": 0,
          "change_val": 0,
          "change_rate": 0,
          "amplitude": 0
        },
        "after_market": {
          "price": 0,
          "high_price": 0,
          "low_price": 0,
          "volume": 0,
          "turnover": 0,
          "change_val": 0,
          "change_rate": 0,
          "amplitude": 0
        },
        "overnight": {
          "price": 0,
          "high_price": 0,
          "low_price": 0,
          "volume": 0,
          "turnover": 0,
          "change_val": 0,
          "change_rate": 0,
          "amplitude": 0
        }
      }
    ]
  }
}
```

錯誤響應：

```json
{
  "ret_code": -3,
  "ret_msg": "missing required field in body: code_list",
  "error": {
    "code": "invalid_parameter",
    "message": "missing required field in body: code_list"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| `-3` | `invalid_parameter` | 參數錯誤，如 `code_list` 缺失、為空或超過 400 個 |
| `-5` | `internal_error` | 服務內部錯誤 |
| `-7` | `invalid_symbol` | 請求中的全部標的代碼無效或無法識別 |
| `-8` | `unsupported` | 請求中的全部標的不受當前接口支持（如未支持的市場或美股期貨期權） |
| `-9` | `permission_denied` | 請求中的全部標的均無行情權限 |
| `-11` | `rate_limited` | 請求頻率超過當前接口限流閾值 |
| `-13` | `quota_unavailable` | 額度或限頻服務暫不可用，請稍後重試 |

## 說明

- 支持市場與品種範圍：
  - 港股（`HK`）：正股、ETF、REIT、渦輪、牛熊證、界內證、指數、板塊、股票/指數期權、期貨
  - 美股（`US`）：正股、ETF、REIT、渦輪、指數、股票/指數期權、期貨（美股期貨期權暫不支持）
  - A 股（`SH` / `SZ` / `BJ`）：正股、ETF、REIT、可轉債、指數
  - 新加坡（`SG`）：正股、ETF、REIT、期貨
  - 日本（`JP`）：正股、ETF、股票/指數期權、期貨
  - 韓國（`KR`）：正股
  - 澳大利亞（`AU`）、加拿大（`CA`）：正股、ETF
  - 馬來西亞（`BMS` / `BMD`）：正股（`BMS`）、馬來西亞期貨（`BMD`）
  - 外匯（`FX`）與環球指數（`GI`）：外匯貨幣對與環球指數行情
  - 數字貨幣（`CC`）：綜合報價（如 `CC.BTC`、`CC.BTCUSD`）與交易所報價（如 `CC.HSK.BTCUSD`）
  - 事件合約（`KS`）：事件合約行情與結算狀態
- 與[行情快照](./market-snapshot)接口對比：
  - 本接口輕量聚焦當前交易量價及盤前/盤後/夜盤、期權、期貨、事件合約擴展結構；不包含 52 周/歷史高低價、階段歷史收盤價、估值與財務指標、渦輪/基金擴展字段及買賣一檔盤口。
  - 本接口全部嵌套擴展對象始終返回（不適用子字段為 `0` 或 `""`）；時間戳字段為 `data_time`（僅常規盤時間），`listing_date` 為市場本地時區 `YYYY-MM-DD` 字符串，`option_ex_data.owner_lot_multiplier` 為未縮放整數，`option_ex_data.expiry_date_distance` 按市場當地時區日曆日計算。
