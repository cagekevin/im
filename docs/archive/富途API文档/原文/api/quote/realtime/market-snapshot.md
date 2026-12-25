---
title: 行情快照
sidebar_position: 1
---

# 行情快照

<Badge type="info" text="POST" /> `/api/v1.0/quote/snapshot`

批量查詢最多 400 個標的的實時行情快照，包含基礎量價、歷史階段收盤價、買賣一檔盤口、估值與財務指標、渦輪/牛熊證參數、基金指標、期權希臘字母、估值與槓桿、期貨持倉及事件合約結算等信息。所需權限範圍：`quote:read`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `code_list` | string[] | 請求體 | 是 | 標的代碼列表，格式 `{market}.{code}`；數字貨幣綜合報價傳 `CC.{code}`（如 `CC.BTC`、`CC.BTCUSD`），指定交易所傳 `CC.{EX}.{code}`（如 `CC.HSK.BTCUSD`）。單次 `1` 到 `400` 個，需具備對應市場行情權限 |

## 請求示例

```bash
curl -s -X POST "https://webapi.futunn.com/api/v1.0/quote/snapshot" \
  -H "Authorization: Bearer <AccessToken>" \
  -H "Content-Type: application/json" \
  -d '{"code_list":["HK.00700","US.AAPL270115C200000"]}'
```

## 響應字段

下表字段路徑均相對 `data`。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `snapshot_list` | object[] | 標的快照列表，按可查詢標的依次返回 |
| `snapshot_list[].code` | string | 標的代碼，格式 `{market}.{code}` |
| `snapshot_list[].name` | string | 標的英文名稱 |
| `snapshot_list[].sc_name` | string | 標的簡體中文名稱（無簡體名稱時可能與 `name` 相同） |
| `snapshot_list[].tc_name` | string | 標的繁體中文名稱（無繁體名稱時可能與 `name` 相同） |
| `snapshot_list[].update_time` | integer | 快照最新更新時間（Unix 毫秒），取常規盤中、盤前、盤後及夜盤更新時間的最大值；無數據時為 `0` |
| `snapshot_list[].data_date` | string | `update_time` 對應的市場當地日期，格式 `YYYY-MM-DD`（非交易日歸屬日期；按交易日彙總夜盤數據請結合交易時段或 K 線歸屬日期）；`update_time` 為 `0` 時為 `""` |
| `snapshot_list[].last_price` | number | 當前行情價格（交易貨幣；當日無成交時仍可能返回前收價，不能僅憑該字段非零判斷當日有成交） |
| `snapshot_list[].open_price` | number | 今日開盤價（交易貨幣；未開盤或無數據時為 `0`） |
| `snapshot_list[].high_price` | number | 今日最高價（交易貨幣；未開盤或無數據時為 `0`） |
| `snapshot_list[].low_price` | number | 今日最低價（交易貨幣；未開盤或無數據時為 `0`） |
| `snapshot_list[].prev_close_price` | number | 昨日收盤價（交易貨幣；無數據時為 `0`） |
| `snapshot_list[].close_price_5min` | number | 5 分鐘前收盤價（交易貨幣，用於 5 分鐘漲跌幅基準；無數據時可能省略或為 `0`，`0` 不代表實際收盤價） |
| `snapshot_list[].close_price_15min` | number | 15 分鐘前收盤價（交易貨幣，用於 15 分鐘漲跌幅基準；無數據時可能省略或為 `0`，`0` 不代表實際收盤價） |
| `snapshot_list[].close_price_5day` | number | 5 個交易日前收盤價（交易貨幣；無數據時可能省略或為 `0`，`0` 不代表實際收盤價） |
| `snapshot_list[].close_price_10day` | number | 10 個交易日前收盤價（交易貨幣；無數據時可能省略或為 `0`，`0` 不代表實際收盤價） |
| `snapshot_list[].close_price_20day` | number | 20 個交易日前收盤價（交易貨幣；無數據時可能省略或為 `0`，`0` 不代表實際收盤價） |
| `snapshot_list[].close_price_60day` | number | 60 個交易日前收盤價（交易貨幣；無數據時可能省略或為 `0`，`0` 不代表實際收盤價） |
| `snapshot_list[].close_price_120day` | number | 120 個交易日前收盤價（交易貨幣；無數據時可能省略或為 `0`，`0` 不代表實際收盤價） |
| `snapshot_list[].close_price_250day` | number | 250 個交易日前收盤價（交易貨幣；無數據時可能省略或為 `0`，`0` 不代表實際收盤價） |
| `snapshot_list[].close_price_month` | number | 近 1 個月基準收盤價（交易貨幣；無數據時可能省略或為 `0`，`0` 不代表實際收盤價） |
| `snapshot_list[].close_price_year` | number | 近 1 年基準收盤價（交易貨幣；無數據時可能省略或為 `0`，`0` 不代表實際收盤價） |
| `snapshot_list[].close_price_3year` | number | 近 3 年基準收盤價（交易貨幣；無數據時可能省略或為 `0`，`0` 不代表實際收盤價） |
| `snapshot_list[].volume` | integer | 當日成交量；實際成交量 = 返回值 ÷ `10^volume_precision`（常規股票精度為 `0` 時直接對應股/份/張，數字貨幣如 `CC.BTCUSD` 精度可能為 `3`；本接口不返回 `volume_precision`，可從同一標的的[分時數據](./rt-data)接口獲取；買賣一檔掛單量獨立使用 `order_volume_precision`）；無該數據塊時為 `null`，有數據塊但無成交時為 `0` |
| `snapshot_list[].turnover` | number | 當日成交額（交易貨幣）；無成交時為 `0` |
| `snapshot_list[].turnover_rate` | number | 換手率，百分數形式（如 `0.209` 表示 `0.209%`）；不適用或無數據時為 `0` |
| `snapshot_list[].amplitude` | number | 振幅，百分數形式（如 `2.442` 表示 `2.442%`）；無數據時為 `0` |
| `snapshot_list[].volume_ratio` | number | 量比（倍數比率，非百分數）；不適用或無數據時為 `0` |
| `snapshot_list[].bid_ask_ratio` | number | 委比，百分數形式，通常範圍為 `-100` 到 `100`（如 `-25.984` 表示 `-25.984%`）；無數據時為 `0` |
| `snapshot_list[].sec_status` | string | 證券交易狀態（如 `NORMAL`、`LISTING`、`SUSPENDED`、`DELISTED`、`DARK_TRADING`、`N/A` 等，見下文取值與[命名詞典](../naming-dictionary#sec-status)） |
| `snapshot_list[].dark_status` | string | 暗盤交易狀態（`N/A`、`TRADING`、`END`，見[命名詞典](../naming-dictionary#dark-status)） |
| `snapshot_list[].listing_date` | integer | 上市日期時間戳（Unix 毫秒）；無上市時間戳的品種為 `0` |
| `snapshot_list[].bid_price` | number | 買一價（交易貨幣；無買盤或無數據時為 `0`） |
| `snapshot_list[].ask_price` | number | 賣一價（交易貨幣；無賣盤或無數據時為 `0`） |
| `snapshot_list[].bid_vol` | integer | 買一掛單量；實際數量 = 返回值 ÷ `10^order_volume_precision`（常規股票精度為 `0` 時直接對應股/份/張，數字貨幣如 `CC.BTCUSD` 精度可能為 `9`，需從同一標的的[買賣盤](./order-book)接口讀取 `order_volume_precision`）；無買一數據塊時為 `null`，無掛單時為 `0` |
| `snapshot_list[].ask_vol` | integer | 賣一掛單量；實際數量 = 返回值 ÷ `10^order_volume_precision`（常規股票精度為 `0` 時直接對應股/份/張，數字貨幣如 `CC.BTCUSD` 精度可能為 `9`，需從同一標的的[買賣盤](./order-book)接口讀取 `order_volume_precision`）；無賣一數據塊時為 `null`，無掛單時為 `0` |
| `snapshot_list[].highest52weeks_price` | number | 近 52 周最高價（交易貨幣；無數據時為 `0`） |
| `snapshot_list[].lowest52weeks_price` | number | 近 52 周最低價（交易貨幣；無數據時為 `0`） |
| `snapshot_list[].highest_history_price` | number | 歷史最高價（交易貨幣，前復權口徑；無數據時為 `0`） |
| `snapshot_list[].lowest_history_price` | number | 歷史最低價（交易貨幣，前復權口徑，受分紅除權調整影響可能為負值；無數據時為 `0`） |
| `snapshot_list[].equity_valid` | boolean | 是否為正股品種（正股為 `true`，其餘品種為 `false`；部分 ETF/REIT/基金雖為 `false`，仍可能返回市值或財務指標） |
| `snapshot_list[].issued_shares` | integer | 總股本（單位為股）；無該數據塊時為 `null`，不適用或無數據時為 `0` |
| `snapshot_list[].total_market_val` | number | 總市值（交易貨幣）；不適用或無數據時為 `0` 或省略 |
| `snapshot_list[].outstanding_shares` | integer | 流通股本（單位為股）；無該數據塊時為 `null`，不適用或無數據時為 `0` |
| `snapshot_list[].circular_market_val` | number | 流通市值（交易貨幣）；不適用或無數據時為 `0` 或省略 |
| `snapshot_list[].pe_ratio` | number | 靜態市盈率（個股按價格 ÷ 最近年度每股收益計算，板塊按總市值 ÷ 總盈利計算；盈利為負時返回負數，分母為 `0` 或無數據時為 `0`） |
| `snapshot_list[].pe_ttm_ratio` | number | 滾動市盈率 PE(TTM)（個股按價格 ÷ TTM 每股收益計算，板塊按總市值 ÷ 總盈利計算；盈利為負時返回負數，分母為 `0` 或無數據時為 `0`） |
| `snapshot_list[].pb_ratio` | number | 市淨率；無數據時為 `0` |
| `snapshot_list[].dividend_ttm` | number | 滾動十二個月每股股息（交易貨幣）；無派息或非適用標的為 `0` |
| `snapshot_list[].dividend_ratio_ttm` | number | 滾動十二個月股息率，百分數形式（如 `1.57` 表示 `1.57%`）；無數據時為 `0` |
| `snapshot_list[].dividend_lfy` | number | 上一財年每股股息（交易貨幣）；無數據時為 `0` |
| `snapshot_list[].dividend_lfy_ratio` | number | 上一財年股息率，百分數形式（如 `1.573` 表示 `1.573%`）；無數據時為 `0` |
| `snapshot_list[].net_asset` | number | 淨資產（交易貨幣）；不適用或無數據時為 `0` 或省略 |
| `snapshot_list[].net_asset_per_share` | number | 每股淨資產（交易貨幣）；不適用或無數據時為 `0` 或省略 |
| `snapshot_list[].net_profit` | number | 最近年度淨利潤（交易貨幣，虧損時為負值）；不適用或無數據時為 `0` 或省略 |
| `snapshot_list[].ey_ratio` | number | 淨資產收益率（ROE = TTM 淨利潤 ÷ 淨資產，小數比率形式，非百分數；如 `0.194` 表示 `19.4%`，結果可為負值，淨資產為 `0` 時返回 `0`）；不適用或無數據時為 `0` 或省略 |
| `snapshot_list[].earning_per_share` | number | 每股盈利（交易貨幣）；不適用或無數據時為 `0` 或省略 |
| `snapshot_list[].beta` | number | Beta 係數（相對所屬市場基準指數，可為正數、`0` 或負數；無數據時省略） |
| `snapshot_list[].index_raise_count` | integer | 指數/板塊成分股上漲家數；非指數/板塊或無該數據塊時為 `null` 或 `0` |
| `snapshot_list[].index_fall_count` | integer | 指數/板塊成分股下跌家數；非指數/板塊或無該數據塊時為 `null` 或 `0` |
| `snapshot_list[].index_equal_count` | integer | 指數/板塊成分股平盤家數；非指數/板塊或無該數據塊時為 `null` 或 `0` |
| `snapshot_list[].suspension` | boolean | 是否停牌（`true` 停牌，`false` 非停牌） |
| `snapshot_list[].avg_price` | number | 當日均價（交易貨幣；股票等有成交品種為成交額 ÷ 成交量（VWAP），無成交時為 `0`；指數與板塊取 (當日最高價 + 當日最低價) / 2；期貨無均價返回 `0`） |
| `snapshot_list[].wrt_valid` | boolean | 是否為渦輪/牛熊證/界內證品種 |
| `snapshot_list[].wrt_maturity_date` | integer | 渦輪/牛熊證到期時間戳（Unix 秒）；無該數據塊時為 `null`，有數據塊但非渦輪時為 `0` |
| `snapshot_list[].wrt_end_trade` | integer | 渦輪/牛熊證最後交易時間戳（Unix 秒）；無該數據塊時為 `null`，有數據塊但非渦輪時為 `0` |
| `snapshot_list[].trust_valid` | boolean | 是否為基金/ETF 品種 |
| `snapshot_list[].trust_aum` | number | 基金資產管理總規模 AUM（交易貨幣）；非基金或無數據時為 `0` 或省略 |
| `snapshot_list[].trust_assetClass` | string | 信託/基金資產類別（`STOCK`、`BOND`、`COMMODITY`、`CURRENCY_MARKET`、`FUTURE`、`SWAP`）；非基金或未配置時省略，見[命名詞典](../naming-dictionary#trust-asset-class) |
| `snapshot_list[].trust_dividend_yield` | number | 基金股息率，百分數形式（如 `3.5` 表示 `3.5%`）；非基金或無數據時為 `0` 或省略 |
| `snapshot_list[].trust_netAssetValue` | number | 基金單位淨值 NAV（交易貨幣）；非基金或無數據時為 `0` 或省略 |
| `snapshot_list[].trust_outstanding_units` | integer | 基金已發行總份額（單位為份）；無該數據塊時為 `null`，有數據塊但非基金時為 `0` |
| `snapshot_list[].trust_premium` | number | 基金溢價/折價率，百分數形式（正值溢價，負值折價）；非基金或無數據時為 `0` 或省略 |
| `snapshot_list[].lot_size` | integer | 每手股數或基礎合約單位（如港股騰訊為 `100`，美股正股通常為 `1`） |
| `snapshot_list[].option_valid` | boolean | 是否為期權品種 |
| `snapshot_list[].option_strike_price` | number | 期權行權價（交易貨幣）；非期權或無數據時為 `0` 或省略 |
| `snapshot_list[].option_contract_size` | integer | 期權每張合約對應的正股數量；無該數據塊時為 `null`，有數據塊但非期權時為 `0` |
| `snapshot_list[].option_open_interest` | integer | 期權未平倉合約總張數；無該數據塊時為 `null`，有數據塊但非期權時為 `0` |
| `snapshot_list[].option_implied_volatility` | number | 期權隱含波動率，百分數形式（如 `363.763` 表示 `363.763%`）；非期權或無數據時為 `0` 或省略 |
| `snapshot_list[].option_mark_price` | string | 期權標記價格（十進制數字字符串，按報價幣種計價）；非期權或無數據時省略，不補零 |
| `snapshot_list[].option_intrinsic_value` | string | 期權內在價值（十進制數字字符串，按報價幣種計價）；非期權或無數據時省略，不補零 |
| `snapshot_list[].option_time_value` | string | 期權時間價值（十進制數字字符串，按報價幣種計價）；非期權或無數據時省略，不補零 |
| `snapshot_list[].option_leverage` | string | 期權槓桿倍數（十進制數字字符串，單位為倍，非百分數）；非期權或無數據時省略，不補零 |
| `snapshot_list[].option_effective_leverage` | string | 期權有效槓桿倍數（十進制數字字符串，單位為倍，非百分數）；非期權或無數據時省略，不補零 |
| `snapshot_list[].delta` | number | 期權 Delta 值；非期權或無數據時為 `0` 或省略 |
| `snapshot_list[].gamma` | number | 期權 Gamma 值；非期權或無數據時為 `0` 或省略 |
| `snapshot_list[].vega` | number | 期權 Vega 值；非期權或無數據時為 `0` 或省略 |
| `snapshot_list[].theta` | number | 期權 Theta 值；非期權或無數據時為 `0` 或省略 |
| `snapshot_list[].rho` | number | 期權 Rho 值；非期權或無數據時為 `0` 或省略 |
| `snapshot_list[].option_net_open_interest` | integer | 期權淨未平倉合約數；無該數據塊時為 `null`，有數據塊但非期權時為 `0` |
| `snapshot_list[].option_contract_nominal_value` | number | 期權單張合約名義價值（交易貨幣）；非期權或無數據時為 `0` 或省略 |
| `snapshot_list[].option_owner_lot_multiplier` | number | 期權每手對應合約乘數折算係數（按 `10^-9` 縮放，如港股期權原始乘數 `1000` 返回 `1e-06`）；非期權或無數據時為 `0` 或省略 |
| `snapshot_list[].option_type` | string | 期權方向類型（`CALL`、`PUT`，非期權為 `""`），見[命名詞典](../naming-dictionary#option-type) |
| `snapshot_list[].option_contract_multiplier` | integer | 期權合約乘數（如標準港股、美股期權為 `100`）；無該數據塊時為 `null`，有數據塊但非期權時為 `0` |
| `snapshot_list[].index_option_type` | integer | 期權所屬期權市場類別（`0` 非期權、`1` 港股期權、`2` 美股期權、`4` 日股期權；全部期權品種均按所屬期權市場賦值） |
| `snapshot_list[].option_expiry_date_distance` | integer | 按市場當地日曆日計算的距到期天數。期權缺少到期日時省略；到期當日為 `0`，已過期為負值。非期權保留 `0` |
| `snapshot_list[].option_area_type` | string | 期權行權方式（`AMERICAN`、`EUROPEAN`、`BERMUDA`，非期權為 `""`），見[命名詞典](../naming-dictionary#option-area-type) |
| `snapshot_list[].index_valid` | boolean | 是否為指數品種 |
| `snapshot_list[].plate_valid` | boolean | 是否為板塊品種 |
| `snapshot_list[].future_valid` | boolean | 是否為期貨品種 |
| `snapshot_list[].future_ex_data` | object | 期貨擴展行情對象；始終返回，非期貨時各子字段默認 `0` |
| `snapshot_list[].future_ex_data.last_settle_price` | number | 期貨上一交易日結算價（交易貨幣）；非期貨時為 `0` |
| `snapshot_list[].future_ex_data.position` | integer | 期貨當前持倉量（手/張）；非期貨時為 `0` |
| `snapshot_list[].future_ex_data.position_change` | integer | 期貨日內持倉量變化（相對於昨持倉增減，可為負值）；非期貨時為 `0` |
| `snapshot_list[].event_contract_ex_data` | object | 事件合約擴展行情對象；始終返回，非事件合約或未結算時數值默認 `0`、字符串默認 `""` |
| `snapshot_list[].event_contract_ex_data.settle_result` | integer | 事件合約結算結果（`0` 未結算/非事件合約、`1` 是/命中、`2` 否/未命中、`3` 其他特殊結算） |
| `snapshot_list[].event_contract_ex_data.settle_value` | number | 事件合約最終結算值；未結算或非事件合約時為 `0` |
| `snapshot_list[].event_contract_ex_data.settle_time` | integer | 事件合約結算時間戳（Unix 毫秒）；未結算或非事件合約時為 `0` |
| `snapshot_list[].event_contract_ex_data.open_interest` | string | 事件合約未平倉量（高精度十進制字符串，如 `"1640286.25"`）；無數據時為 `""` |
| `snapshot_list[].event_contract_ex_data.liquidity` | string | 事件合約流動性規模（高精度十進制字符串，如 `"21204.9504"`）；無數據時為 `""` |
| `snapshot_list[].pre_price` | number | 盤前最新成交價（交易貨幣）；無盤前數據塊時省略，無成交時為 `0` |
| `snapshot_list[].pre_high_price` | number | 盤前最高價（交易貨幣）；無盤前數據塊時省略 |
| `snapshot_list[].pre_low_price` | number | 盤前最低價（交易貨幣）；無盤前數據塊時省略 |
| `snapshot_list[].pre_volume` | integer | 盤前成交量（股/張）；無盤前數據塊時為 `null`，有數據塊但無成交時為 `0` |
| `snapshot_list[].pre_turnover` | number | 盤前成交額（交易貨幣）；無盤前數據塊時省略 |
| `snapshot_list[].pre_change_val` | number | 盤前漲跌額（交易貨幣）；無盤前數據塊時省略 |
| `snapshot_list[].pre_change_rate` | number | 盤前漲跌幅，百分數形式（如 `1.25` 表示 `1.25%`）；無盤前數據塊時省略 |
| `snapshot_list[].pre_amplitude` | number | 盤前振幅，百分數形式（如 `1.5348` 表示 `1.5348%`）；無盤前數據塊時省略 |
| `snapshot_list[].after_price` | number | 盤後最新成交價（交易貨幣）；無盤後數據塊時省略，無成交時為 `0` |
| `snapshot_list[].after_high_price` | number | 盤後最高價（交易貨幣）；無盤後數據塊時省略 |
| `snapshot_list[].after_low_price` | number | 盤後最低價（交易貨幣）；無盤後數據塊時省略 |
| `snapshot_list[].after_volume` | integer | 盤後成交量（股/張）；上交所科創板自動取科創板盤後成交量，無數據時為 `0` |
| `snapshot_list[].after_turnover` | number | 盤後成交額（交易貨幣）；上交所科創板自動取科創板盤後成交額，無數據時為 `0` |
| `snapshot_list[].after_change_val` | number | 盤後漲跌額（交易貨幣）；無盤後數據塊時省略 |
| `snapshot_list[].after_change_rate` | number | 盤後漲跌幅，百分數形式（如 `0.85` 表示 `0.85%`）；無盤後數據塊時省略 |
| `snapshot_list[].after_amplitude` | number | 盤後振幅，百分數形式（如 `0.42` 表示 `0.42%`）；無盤後數據塊時省略 |
| `snapshot_list[].overnight_price` | number | 夜盤最新成交價（交易貨幣）；無夜盤數據塊時省略，無成交時為 `0` |
| `snapshot_list[].overnight_high_price` | number | 夜盤最高價（交易貨幣）；無夜盤數據塊時省略 |
| `snapshot_list[].overnight_low_price` | number | 夜盤最低價（交易貨幣）；無夜盤數據塊時省略 |
| `snapshot_list[].overnight_volume` | integer | 夜盤成交量（股/張）；無夜盤數據塊時為 `null`，有數據塊但無成交時為 `0` |
| `snapshot_list[].overnight_turnover` | number | 夜盤成交額（交易貨幣）；無夜盤數據塊時省略 |
| `snapshot_list[].overnight_change_val` | number | 夜盤漲跌額（交易貨幣）；無夜盤數據塊時省略 |
| `snapshot_list[].overnight_change_rate` | number | 夜盤漲跌幅，百分數形式（如 `0.62` 表示 `0.62%`）；無夜盤數據塊時省略 |
| `snapshot_list[].overnight_amplitude` | number | 夜盤振幅，百分數形式（如 `0.31` 表示 `0.31%`）；無夜盤數據塊時省略 |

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
| `trust_assetClass` | `STOCK`（股票）、`BOND`（債券）、`COMMODITY`（商品）、`CURRENCY_MARKET`（貨幣市場）、`FUTURE`（期貨）、`SWAP`（互換） |
| `option_type` | `CALL`（認購/看漲）、`PUT`（認沽/看跌）、`""`（非期權） |
| `option_area_type` | `AMERICAN`（美式）、`EUROPEAN`（歐式）、`BERMUDA`（百慕大）、`""`（非期權） |
| `index_option_type` | `0`（非期權）、`1`（港股期權）、`2`（美股期權）、`4`（日股期權） |
| `event_contract_ex_data.settle_result` | `0`（未結算/非事件合約）、`1`（是/命中）、`2`（否/未命中）、`3`（其他特殊結算） |

## 響應示例

成功響應（期權快照僅列部分字段）：

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "snapshot_list": [
      {
        "code": "HK.00700",
        "name": "TENCENT",
        "sc_name": "腾讯控股",
        "tc_name": "騰訊控股",
        "update_time": 1795406397000,
        "data_date": "2026-11-23",
        "last_price": 337.8,
        "open_price": 335,
        "high_price": 341.4,
        "low_price": 333,
        "prev_close_price": 344,
        "close_price_5min": 338.2,
        "close_price_15min": 338.6,
        "close_price_5day": 390.4,
        "close_price_10day": 418.4,
        "close_price_20day": 386.4,
        "close_price_60day": 447.8,
        "close_price_120day": 481.6,
        "close_price_250day": 631.2,
        "close_price_month": 383.6,
        "close_price_year": 593.7,
        "close_price_3year": 316,
        "volume": 19037190,
        "turnover": 6395959548,
        "turnover_rate": 0.209,
        "amplitude": 2.442,
        "volume_ratio": 1.104,
        "bid_ask_ratio": -25.984,
        "sec_status": "NORMAL",
        "dark_status": "N/A",
        "listing_date": 1087315200000,
        "bid_price": 337.6,
        "ask_price": 337.8,
        "bid_vol": 16300,
        "ask_vol": 36400,
        "highest52weeks_price": 633.7,
        "lowest52weeks_price": 333,
        "highest_history_price": 696.30424862,
        "lowest_history_price": -23.001796322,
        "equity_valid": true,
        "issued_shares": 9092644829,
        "total_market_val": 3071495423236.2,
        "outstanding_shares": 9092644829,
        "circular_market_val": 3071495423236.2,
        "pe_ratio": 12.338,
        "pe_ttm_ratio": 11.172,
        "pb_ratio": 2.176,
        "dividend_ttm": 5.315,
        "dividend_ratio_ttm": 1.57,
        "dividend_lfy": 5.315,
        "dividend_lfy_ratio": 1.573,
        "net_asset": 1411405793581.525,
        "net_asset_per_share": 155.225,
        "net_profit": 248929337483.533,
        "ey_ratio": 0.194,
        "earning_per_share": 27.377,
        "beta": 1.22939,
        "index_raise_count": null,
        "index_fall_count": null,
        "index_equal_count": null,
        "suspension": false,
        "avg_price": 335.971829245,
        "wrt_valid": false,
        "wrt_maturity_date": null,
        "wrt_end_trade": null,
        "trust_valid": false,
        "trust_outstanding_units": null,
        "lot_size": 100,
        "option_valid": false,
        "option_contract_size": null,
        "option_open_interest": null,
        "option_net_open_interest": null,
        "option_type": "",
        "option_contract_multiplier": null,
        "index_option_type": 0,
        "option_expiry_date_distance": 0,
        "option_area_type": "",
        "index_valid": false,
        "plate_valid": false,
        "future_valid": false,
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
        "pre_price": 0,
        "pre_high_price": 0,
        "pre_low_price": 0,
        "pre_volume": 0,
        "pre_turnover": 0,
        "pre_change_val": 0,
        "pre_change_rate": 0,
        "pre_amplitude": 0,
        "after_price": 0,
        "after_high_price": 0,
        "after_low_price": 0,
        "after_volume": 0,
        "after_turnover": 0,
        "after_change_val": 0,
        "after_change_rate": 0,
        "after_amplitude": 0,
        "overnight_price": 0,
        "overnight_high_price": 0,
        "overnight_low_price": 0,
        "overnight_volume": 0,
        "overnight_turnover": 0,
        "overnight_change_val": 0,
        "overnight_change_rate": 0,
        "overnight_amplitude": 0
      },
      {
        "code": "US.AAPL270115C200000",
        "data_date": "2026-11-23",
        "option_valid": true,
        "option_type": "CALL",
        "option_strike_price": 200,
        "option_mark_price": "10.25",
        "option_intrinsic_value": "5",
        "option_time_value": "5.25",
        "option_leverage": "20",
        "option_effective_leverage": "13.6",
        "option_expiry_date_distance": 53
      }
    ]
  }
}
```

錯誤響應：

```json
{
  "ret_code": -7,
  "ret_msg": "all input symbols invalid",
  "error": {
    "code": "invalid_symbol",
    "message": "none of the provided codes resolve to a known security"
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
- 實時報價字段差異：與實時報價接口相比，本接口額外包含歷史階段收盤價、買賣一檔盤口、52 周/歷史高低價、估值與財務指標、渦輪字段和基金字段；其中 `listing_date` 在本接口為 Unix 毫秒整數（`0` 表示不可用），而在實時報價接口中為 `YYYY-MM-DD` 字符串。
