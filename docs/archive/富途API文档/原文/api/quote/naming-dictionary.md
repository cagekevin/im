---
title: 命名詞典
sidebar_position: 1
---

# 命名詞典

行情接口使用的所有枚舉值對照表。各接口文檔中的枚舉字段均可在此查閱完整取值。

## sec_status（證券狀態） {#sec-status}

| 取值 | 含義 |
|-|-|
| NORMAL | 正常 |
| LISTING | 待上市 |
| PURCHASING | 申購中 |
| SUBSCRIBING | 認購中 |
| BEFORE_DARK_TRADE_OPEING | 暗盤開盤前 |
| DARK_TRADING | 暗盤交易中 |
| DARK_TRAD_END | 暗盤已收盤 |
| TO_BE_OPEN | 待開盤 |
| SUSPENDED | 停牌 |
| CALLED | 已收回（牛熊證） |
| EXPIRED_LAST_TRADING_DATE | 已過最後交易日 |
| EXPIRED | 已過期 |
| DELISTED | 已退市 |
| CHANGE_TO_TEMPORARY_CODE | 已變更為臨時代碼 |
| TEMPORARY_CODE_TRADE_END | 臨時代碼交易結束 |
| CHANGED_PLATE_TRADE_END | 已變更上市板塊，舊代碼交易結束 |
| CHANGED_CODE_TRAD_END | 已變更代碼，舊代碼交易結束 |
| RECOVERABLE_CIRCUIT_BREAKER | 可恢復熔斷 |
| UNRECOVERABLE_CIRCUIT_BREAKER | 不可恢復熔斷 |
| AFTER_COMBINATION | 盤後撮合 |
| AFTER_TRANSACTION | 盤後交易 |
| DARK_TRADE_SUSPEND | 暗盤暫停 |
| EXPIRED_LAST_TRADING_TIME | 過最後交易時間 |
| N/A | 未知 / 無對應映射 |

## dark_status（暗盤狀態） {#dark-status}

| 取值 | 含義 |
|-|-|
| TRADING | 暗盤交易中 |
| END | 暗盤已收盤 |
| N/A | 非暗盤狀態 |

## option_type（期權方向） {#option-type}

| 取值 | 含義 |
|-|-|
| CALL | 認購 |
| PUT | 認沽 |
| "" | 非期權品類（快照、實時報價等接口） |
| ALL | 非期權品類（自選股列表等接口） |
| N/A | 未識別期權方向 |
| UNKNOWN | 未識別期權方向（期權賣方篩選等接口） |

## option_area_type（期權行權類型） {#option-area-type}

| 取值 | 含義 |
|-|-|
| AMERICAN | 美式期權 |
| EUROPEAN | 歐式期權 |
| BERMUDA | 百慕大期權 |
| "" | 非期權品類 |

## trust_assetClass（信託基金資產類別） {#trust-asset-class}

| 取值 | 含義 |
|-|-|
| STOCK | 股票 |
| BOND | 債券 |
| COMMODITY | 商品 |
| CURRENCY_MARKET | 貨幣市場 |
| FUTURE | 期貨 |
| SWAP | 互換 |

## ktype（K 線類型） {#ktype}

| 取值 | 含義 |
|-|-|
| 1 | 1 分鐘 |
| 2 | 日 |
| 3 | 周 |
| 4 | 月 |
| 5 | 年 |
| 6 | 5 分鐘 |
| 7 | 15 分鐘 |
| 8 | 30 分鐘 |
| 9 | 60 分鐘 |
| 10 | 3 分鐘 |
| 11 | 季 |
| 14 | 120 分鐘 |
| 15 | 240 分鐘 |
| 26 | 10 分鐘 |
| 29 | 180 分鐘 |
| 101 | 1 秒 |
| 105 | 5 秒 |
| 110 | 10 秒 |
| 115 | 15 秒 |
| 130 | 30 秒 |
| 145 | 45 秒 |

## autype（復權類型） {#autype}

| 取值 | 含義 |
|-|-|
| 0 | 不復權 |
| 1 | 前復權（[當前 K 線](./realtime/cur-kline)與[成交量價格分佈](./basic-data/volume-profile)為不含股息；[歷史 K 線](./basic-data/history-kline)為含股息，日股為不含股息） |
| 2 | 後復權（當前 K 線與成交量價格分佈為不含股息；歷史 K 線為含股息，日股為不含股息） |
| 3 | 前復權（含股息；僅當前 K 線與成交量價格分佈支持，歷史 K 線接口不支持） |
| 4 | 後復權（含股息；僅當前 K 線與成交量價格分佈支持，歷史 K 線接口不支持） |

## extended_time（盤前盤後與夜盤開關，美股秒 K 與分 K 生效） {#extended-time}

| 取值 | 含義 |
|-|-|
| 0 | 默認（不含盤前盤後） |
| 1 | 含盤前盤後 |
| 2 | 含夜盤 |

## request_section（分時數據交易時段，入參） {#request-section}

| 取值 | 含義 |
|-|-|
| NORMAL | 正常盤中（默認；港股自動含暗盤） |
| FULL | 完整含盤前盤後（僅美股，不含夜盤） |
| PREMARKET | 美股盤前 |
| AFTERHOURS | 美股盤後 |
| HK_DARK | 港股暗盤 |
| OVERNIGHT | 美股夜盤 |

## capital_flow_section（日內資金流向交易時段，入參） {#capital-flow-section}

| 取值 | 含義 |
|-|-|
| NORMAL | 正常盤中（默認；港股自動含暗盤） |
| FULL | 完整含盤前盤後 |
| PREMARKET | 僅盤前 |
| AFTERHOURS | 僅盤後 |

## capital_flow_history_period_type（歷史資金流向週期類型，入參） {#capital-flow-history-period-type}

| 取值 | 含義 |
|-|-|
| DAY | 日級聚合（默認） |
| WEEK | 周級聚合 |
| MONTH | 月級聚合 |

## trade_section（交易時段類型，出參；按市場細分） {#trade-section}

| 取值 | 含義 |
|-|-|
| AUCTION | 港股競價時段 |
| MORNING | 港股上午時段 |
| AFTERNOON | 港股下午時段 |
| NIGHT | 夜市 |
| US_PREMARKET | 美股盤前 |
| US_AFTERHOURS | 美股盤後 |
| HK_DARK | 港股暗盤 |
| FUT_PART1 | 期貨第一時段 |
| FUT_PART2 | 期貨第二時段 |
| STIB_AFTERHOURS | 科創板盤後 |
| US_OVERNIGHT | 美股夜盤 |
| US_REGULAR | 美股常規交易時段 |
| DEFAULT | 默認（一般市場） |
| REGULAR | 常規交易時段 |
| US_INDEX_OPT_REGULAR | 美股指數期權常規 |
| US_INDEX_OPT_GLOBAL | 美股指數期權全球 |
| US_INDEX_OPT_CURB | 美股指數期權 CURB |
| JP_INDEX_OPT_NIGHT | 日股指數期權夜盤 |
| JP_INDEX_OPT_REGULAR | 日股指數期權常規 |
| KR_REGULAR | 韓國常規交易時段 |
| KR_PREMARKET | 韓國盤前時段 |
| KR_AFTERHOURS | 韓國盤後時段 |
## trade_date_type（交易日類型，出參） {#trade-date-type}

| 取值 | 含義 |
|-|-|
| WHOLE | 全天交易 |
| MORNING | 僅上午交易 |
| AFTERNOON | 僅下午交易 |

## ticker_direction（逐筆買賣方向） {#ticker-direction}

| 取值 | 含義 |
|-|-|
| BUY | 買盤 |
| SELL | 賣盤 |
| NEUTRAL | 中性盤（無法判定主動方向） |
| UNKNOWN | 未知 |

## tick_type（逐筆成交類型，交易方式） {#tick-type}

以下為 `tick_type` 完整枚舉定義。注意：在 REST 逐筆接口 `/quote/{symbol}/rt-ticker` 中，該字段當前與 `ticker_direction` 同源映射（`BUY`→`AUTO_MATCH`、`SELL`→`LATE`、`NEUTRAL`→`NON_AUTO_MATCH`、`UNKNOWN`→`UNKNOWN`），請勿在 REST 逐筆中據此區分成交方式；WebSocket `TICKER` 推送使用簡化字符串：`NORMAL`、`OVERSEAS`、`ODD_LOT_MANUAL`、`ODD_LOT`、`REJECT`、`ODD_LOT_CROSS`、`AUTO_MATCH`、`PRE_MARKET`、`AUCTION` 或 `TYPE_{n}`：

| 取值 | 含義 |
|-|-|
| `UNKNOWN` | 未知 |
| `AUTO_MATCH` | 自動對盤成交（港股最常見） |
| `LATE` | 開市前成交盤 |
| `NON_AUTO_MATCH` | 非自動對盤成交 |
| `INTER_AUTO_MATCH` | 同一證券商自動對盤成交 |
| `INTER_NON_AUTO_MATCH` | 同一證券商非自動對盤成交 |
| `ODD_LOT` | 碎股成交 |
| `AUCTION` | 競價成交 |
| `BULK` | 大宗交易 |
| `CRASH` | 現金交易（沿用歷史枚舉名） |
| `CROSS_MARKET` | 跨市場成交 |
| `BULK_SOLD` | 大宗售出 |
| `FREE_ON_BOARD` | 離岸價格成交（FOB） |
| `RULE127_OR_155` | 美股 Rule 127 / 155 成交 |
| `DELAY` | 延遲報告成交 |
| `MARKET_CENTER_CLOSE_PRICE` | 市場中心收盤價成交 |
| `NEXT_DAY` | 次日交收成交 |
| `MARKET_CENTER_OPENING` | 市場中心開盤成交 |
| `PRIOR_REFERENCE_PRICE` | 參考前價成交 |
| `MARKET_CENTER_OPEN_PRICE` | 市場中心開盤價成交 |
| `SELLER` | 賣方特殊交割條件成交 |
| `T` | 盤前/盤後 Form-T 成交 |
| `EXTENDED_TRADING_HOURS` | 延長時段成交 |
| `CONTINGENT` | 附帶條件成交 |
| `AVERAGE_PRICE` | 均價成交 |
| `OTC_SOLD` | 場外售出 |
| `ODD_LOT_CROSS_MARKET` | 碎股跨市場成交 |
| `DERIVATIVELY_PRICED` | 衍生定價成交 |
| `REOPENINGP_RICED` | 復牌重新開盤定價成交（保留兼容拼寫） |
| `CLOSING_PRICED` | 收盤定價成交 |
| `COMPREHENSIVE_DELAY_PRICE` | 綜合延遲價格成交 |
| `OVERSEAS` | 海外成交 |

## period_type（逐筆所在時段） {#period-type}

| 取值 | 含義 |
|-|-|
| NORMAL | 盤中正常時段 |
| BEFORE | 盤前 |
| AFTER | 盤後 |
| OVERNIGHT | 夜盤 |

## stock_type（標的類型） {#stock-type}

| 取值 | 含義 |
|-|-|
| BOND | 場內債券 |
| WEALTH_MANAGE | 財富管理基金 |
| STOCK | 正股 |
| ETF | 場內基金 / REIT / 信託 |
| WARRANT | 窩輪（認股證 / 牛熊證 / 界內證） |
| IDX | 指數 |
| PLATE | 板塊 |
| DRVT | 期權 |
| FUTURE | 期貨 |
| FOREX | 外匯 |
| CRYPTO | 加密貨幣 |
| OTC_STRUCT_NOTES | 財富管理-結構化票據 |
| PLATESET | 板塊集合 |
| SECURITY_PORTFOLIO | 證券組合 |
| EC | 宏觀數據 |
| OPPORTUNITY_PORTFOLIO | 機會組合 |
| OLD_OTC_STRUCT_NOTES | 財富管理-舊版結構化票據 |
| PREDICTION | 事件合約 |
| TOKENIZED_FUND | 代幣化基金 |

## state（證券生命週期狀態） {#state}

| 取值 | 含義 |
|-|-|
| NORMAL | 正常 |
| PENDING_LISTING | 待上市 |
| IPO_PURCHASING_CN | A 股申購中 |
| IPO_PURCHASING_OTHER | 其它市場申購中 |
| DARK_TRADE_PENDING | 暗盤待開盤 |
| DARK_TRADE_HAPPENING | 暗盤交易中 |
| DARK_TRADE_END | 暗盤已收盤 |
| TO_BE_OPEN | 待開盤 |
| SUSPENDED | 停牌 |
| CALLED | 強制收回（牛熊證） |
| EXPIRED_LAST_TRADING_DATE | 最後交易日 |
| EXPIRED | 已到期 |
| DELISTED | 已退市 |
| CHANGE_TO_TEMPORARY_CODE | 改臨時代碼 |
| TEMPORARY_CODE_END_TRADING | 臨時代碼停止交易 |
| CHANGED_PLATE_END_TRADING | 轉板停止交易 |
| CHANGED_CODE_END_TRADING | 改代碼停止交易 |
| CIRCUIT_BREAKER_RECOVERABLE | 可恢復熔斷 |
| CIRCUIT_BREAKER_UNRECOVERABLE | 不可恢復熔斷 |
| AFTER_COMBINATION | 盤後撮合 |
| AFTER_TRANSACTION | 盤後交易 |
| DARK_TRADE_SUSPEND | 暗盤暫停 |
| EXPIRED_LAST_TRADING_TIME | 最後交易時刻已過 |

## stock_child_type（窩輪子類型） {#stock-child-type}

| 取值 | 含義 |
|-|-|
| N/A | 非窩輪或未知 |
| CALL | 認購證 |
| PUT | 認沽證 |
| BULL | 牛證 |
| BEAR | 熊證 |
| INLINE | 界內證 |

## action_type（公司行動事件類型） {#action-type}

| 取值 | 含義 |
|-|-|
| SPLIT | 拆股 |
| JOIN | 合股 |
| BONUS_STK | 送股 |
| INTOSHARES | 轉股（公積金 / 盈餘轉增） |
| ALLOT | 配股 |
| ADD | 增發 |
| DIVIDEND | 派息 |
| SPECIALDIVIDEND | 特別派息 |
| SPINOFF | 分拆 |

## divi_mode（復權分紅派息處理模式，入參） {#divi-mode}

| 取值 | 含義 |
|-|-|
| compat | 舊兼容（僅保留兼容，不推薦使用） |
| exclude_divi | 排除分紅派息（國際通行，雅虎 / 彭博口徑） |
| include_divi | 包含分紅派息（默認；A 股 / 富途傳統口徑） |

## plate_type（板塊類型，出參） {#plate-type}

| 取值 | 含義 |
|-|-|
| INDUSTRY | 行業板塊（按 GICS / 申萬等行業分類劃分） |
| CONCEPT | 概念板塊（題材 / 主題） |
| REGION | 地域板塊（僅 SH/SZ A 股使用） |
| SPECIAL | 特色板塊（所屬板塊等接口返回） |
| ALL | 全量板塊集合 |
| OTHER | 其它板塊（含未歸入上述類別的板塊集合） |

## market_state（市場交易狀態，出參） {#market-state}

| 取值 | 含義 |
|-|-|
| NONE (0) | 無交易 / 未支持市場 / 未開盤 |
| AUCTION (1) | 競價 |
| WAITING_OPEN (2) | 早盤前等待開盤 |
| MORNING (3) | 早盤交易中 |
| REST (4) | 午間休市 |
| AFTERNOON (5) | 午盤交易中 |
| CLOSED (6) | 收盤 |
| MAAUCTION (7) | 競價撮合（Matching Auction） |
| PRE_MARKET_BEGIN (8) | 美股盤前開始 |
| PRE_MARKET_END (9) | 美股盤前結束 |
| AFTER_HOURS_BEGIN (10) | 美股盤後開始 |
| AFTER_HOURS_END (11) | 美股盤後結束 |
| FUTU_SWITCH_DATE (12) | 富途切交易日 |
| NIGHT_OPEN (13) | 衍生品夜市開盤 |
| NIGHT_END (14) | 衍生品夜市收盤 |
| FUTURE_DAY_OPEN (15) | 期貨日市開盤 |
| FUTURE_DAY_BREAK (16) | 期貨日市休市 |
| FUTURE_DAY_CLOSE (17) | 期貨日市收盤 |
| FUTURE_DAY_WAIT_OPEN (18) | 期貨日市等待開盤 |
| HK_CAS (19) | 港股盤後競價（Closing Auction Session） |
| FUTURE_NIGHT_WAIT (20) | 期貨夜市等待 |
| FUTURE_AFTERNOON (21) | 期貨下午開盤（已廢棄） |
| FUTURE_SWITCH_DATE (22) | 衍生品切交易日 |
| FUTURE_OPEN (23) | 衍生品開盤 |
| FUTURE_BREAK (24) | 衍生品休息 |
| FUTURE_BREAK_OVER (25) | 衍生品休息後開盤 |
| FUTURE_CLOSE (26) | 衍生品收盤 |
| STIB_AFTER_HOURS_WAIT (27) | 科創板盤後撮合等待 |
| STIB_AFTER_HOURS_BEGIN (28) | 科創板盤後交易開始 |
| STIB_AFTER_HOURS_END (29) | 科創板盤後交易結束 |
| CLOSE_AUCTION (30) | 收市競價 |
| AFTERNOON_END (31) | 已收盤 |
| NIGHT (32) | 夜市交易中 |
| OVERNIGHT_BEGIN (33) | 美股夜盤開始 |
| OVERNIGHT_END (34) | 美股夜盤結束 |
| TRADE_AT_LAST (35) | 收盤前成交 |
| TRADE_AUCTION (36) | 收盤前競價 |
| OVERNIGHT (37) | 美股夜盤交易時段 |

## trade_section_type（交易時段類型數值，出參） {#trade-section-type}

| 取值 | 含義 |
|-|-|
| US_PREMARKET (5) | 美股盤前 |
| US_AFTERHOURS (6) | 美股盤後 |
| US_OVERNIGHT (11) | 美股夜盤 |
| US_REGULAR (12) | 美股盤中常規 |
| DEFAULT (20) | 盤中默認（HK / 滬深 / 數字貨幣 / 外匯等通用時段） |
| REGULAR (21) | 僅一段交易時間（美股期權常規） |
| US_INDEX_OPTION_REGULAR (22) | 美股指數期權常規交易時間表 |
| US_INDEX_OPTION_GLOBAL (23) | 美股指數期權 Global 時段 |
| US_INDEX_OPTION_CURB (24) | 美股指數期權 CURB 時段 |
| JP_INDEX_OPTION_NIGHT (25) | 日本指數期權夜市時段 |
| JP_INDEX_OPTION_REGULAR (26) | 日本指數期權日市時段 |
| KR_REGULAR (30) | 韓國常規交易時段 |
| KR_PREMARKET (31) | 韓國盤前交易時段 |
| KR_AFTERHOURS (32) | 韓國盤後交易時段 |
## market（市場前綴） {#market}

板塊接口、全市場篩選、交易日曆、行情標的代碼及市場狀態推送中使用的市場標識。各接口僅支持其文檔聲明的子集。

| 取值 | 含義 |
|-|-|
| HK | 港股 |
| HK_FUTURE | 香港期貨（市場狀態推送等） |
| HK_OPTION | 香港期權（市場狀態推送等） |
| US | 美股 |
| US_FUTURE | 美國期貨（市場狀態推送等） |
| US_OPTION | 美國期權（市場狀態推送等） |
| US_FUTURE_OPTION | 美國期貨期權（市場狀態推送等） |
| CN | 中國內地 A 股整體（市場狀態推送、權限等） |
| SH | 上證 A 股 |
| SZ | 深證 A 股 |
| BJ | 北交所 A 股（交易日曆、標的代碼等） |
| SG | 新加坡股 |
| SG_FUTURE | 新加坡期貨（交易日曆、市場狀態等） |
| JP | 日股 |
| JP_FUTURE | 日本期貨（交易日曆、市場狀態等） |
| JP_OPTION | 日本期權（市場狀態推送等） |
| AU | 澳股 |
| CA | 加股 |
| MY | 馬來西亞（板塊、全市場篩選、排行、宏觀等 `market` 入參） |
| BMS | 馬來西亞正股（標的代碼前綴如 `BMS.1155`、快照與訂閱） |
| BMD | 馬來西亞期貨（交易日曆、標的代碼與市場狀態） |
| KR | 韓股 |
| FX | 外匯（實時行情、K 線、分時、交易日曆、市場狀態與行情推送） |
| CC | 加密貨幣（標的代碼前綴如 `CC.BTC`、市場狀態等） |
| KS | 事件合約（標的代碼前綴、市場狀態等） |
| GI | 環球指數（標的代碼前綴、市場狀態等） |
| EC | 事件合約內部證券前綴（自選股、搜索等返回） |
| BD | 債券擴展前綴 |
| FD | 場外基金擴展前綴 |
| FT | 理財產品擴展前綴 |
| FTSN | 結構化票據擴展前綴 |
| FTSP | 證券組合擴展前綴 |
| TFD | 代幣化基金擴展前綴 |

- `SH` 與 `SZ` 在板塊接口上共用 A 股板塊集合（調用 `SH` 或 `SZ` 等價）。
- **馬來西亞前綴差異**：馬來西亞正股的標的代碼（`{MARKET}.{CODE}`）、快照、實時報價與推送訂閱使用 `BMS`（如 `BMS.1155`）；而按市場維度查詢的板塊列表、全市場篩選、排行、宏觀等接口 `market` 入參使用 `MY`；馬來西亞期貨使用 `BMD`。
- `BJ`、`JP_FUTURE`、`SG_FUTURE`、`BMD`、`FX` 等前綴可用於[交易日曆](./basic-data/trading-days)及市場維度識別場景；其中 `FX`（如 `FX.EURUSD`）同時作為標的代碼前綴用於行情快照、實時報價、K 線、分時及推送訂閱接口。

## market（熱度榜市場，入參） {#hot-list-market}

僅用於[市場熱度榜](./screening-and-ranks/rank-hot-list)。`CROSS_MARKET` 與 `MARKET_ALL` 分別選擇不同榜單，不是標的代碼前綴，也無需在客戶端合併單個市場的結果。

| 取值 | 含義 |
|-|-|
| HK | 港股 |
| US | 美股 |
| CN | 滬深 A 股合併 |
| SG | 新加坡股 |
| AU | 澳股 |
| CA | 加股 |
| JP | 日股 |
| MY | 馬來西亞股 |
| CROSS_MARKET | 跨市場熱度榜 |
| MARKET_ALL | 全市場熱度榜 |

## plate_class（板塊分類，板塊接口用） {#plate-class}

| 取值 | 含義 |
|-|-|
| ALL | 全部板塊 |
| INDUSTRY | 行業板塊 |
| REGION | 地域板塊（僅 SH / SZ 支持） |
| CONCEPT | 概念板塊 |
| OTHER | 其他板塊 |

## sort_field（板塊成分股排序字段，入參） {#sort-field}

| 取值 | 含義 |
|-|-|
| NONE | 不排序（默認，按服務端默認順序） |
| CODE | 股票代碼 |
| CHANGE_RATE | 漲跌幅 |
| NAME | 股票名稱 |
| MARKET_VAL | 總市值 |
| PRICE_CHANGE_VAL | 漲跌額 |
| CUR_PRICE | 最新價 |
| PRICE_CHANGE_SPEED | 價格變動速率 |
| TURNOVER | 成交額 |
| VOLUME | 成交量 |
| PRICE_HIGHEST | 最高價 |
| PRICE_LOWEST | 最低價 |
| PRICE_OPEN | 開盤價 |
| PRICE_LAST | 昨收價 |
| PE | 市盈率 |
| ASK_PRICE | 賣一價 |
| BID_PRICE | 買一價 |
| ASK_VOL | 賣一量 |
| BID_VOL | 買一量 |
| TURNOVER_RATIO | 換手率 |
| BUYSELL_RATIO | 委比 |
| VOLUME_RATIO | 量比 |
| AMPLITUDE | 振幅 |
| TOTAL_SHARES | 總股本 |
| CIRC_TOTAL_SHARES | 流通股本 |
| CIRC_MARKET_VALUE | 流通市值 |
| DIVIDEND_RATIO_TTM | 股息率 TTM |
| DIVIDEND_RATIO_LFY | 股息率 LFY（上一財年） |
| PREMIUM | 溢價（窩輪/牛熊證用） |
| PRICE_RISE_COUNT | 連續上漲天數 |
| MARGINABLE | 可融資標的 |
| MORTGAGE_RATE | 融資按金比例 |
| SHORT_SELLING | 可沽空標的 |
| SHORT_REF_RATE | 沽空參考利率 |
| LONG_MARGIN_INITIAL_RATIO | 多頭初始保證金比率 |
| SHORT_MARGIN_INITIAL_RATIO | 空頭初始保證金比率 |
| IPO_PRICE | 新股發行價 |
| LIST_TIME | 上市時間 |
| IPO_PE | 新股發行 PE |
| IPO_PRICE_CHANGE_RATIO | 新股累計漲跌幅 |
| CONTINUOUS_RISE_DAY_CNT | 新股連續上漲天數 |
| FIRST_DAY_PCR | 首日漲跌幅 |
| FIRST_DAY_REAL_PCR | 首日實際漲跌幅 |
| ISSUE_SIZE | 發行規模 |
| PRE_CUR_PRICE | 盤前最新價 |
| PRE_PRICE_CHANGE_VAL | 盤前漲跌額 |
| PRE_CHANGE_RATE | 盤前漲跌幅 |
| AFTER_CUR_PRICE | 盤後最新價 |
| AFTER_PRICE_CHANGE_VAL | 盤後漲跌額 |
| AFTER_CHANGE_RATE | 盤後漲跌幅 |
| PRE_AMPLITUDE | 盤前振幅 |
| AFTER_AMPLITUDE | 盤後振幅 |
| PRE_TURNOVER | 盤前成交額 |
| AFTER_TURNOVER | 盤後成交額 |
| PRE_VOLUME | 盤前成交量 |
| AFTER_VOLUME | 盤後成交量 |
| HSG_HOLD_NUM | 滬深港通持股數 |
| HSG_HOLD_RATIO | 滬深港通持股佔比 |
| CHANGE_RATIO_5_DAYS | 5 日漲跌幅 |
| CHANGE_RATIO_10_DAYS | 10 日漲跌幅 |
| CHANGE_RATIO_20_DAYS | 20 日漲跌幅 |
| CHANGE_RATIO_60_DAYS | 60 日漲跌幅 |
| CHANGE_RATIO_120_DAYS | 120 日漲跌幅 |
| CHANGE_RATIO_250_DAYS | 250 日漲跌幅 |
| CHANGE_RATIO_YEAR | 年初至今漲跌幅 |
| CHANGE_RATIO_5_MIN | 5 分鐘漲跌幅 |
| ADR_CODE | ADR 關聯代碼 |
| ADR_PRICE | ADR 價格 |
| ADR_DIFF_PRICE | ADR 折溢價金額 |
| ADR_DIFF_PER | ADR 折溢價百分比 |
| ADR_CONVERTION_RATIO | ADR 換股比率 |
| ADR_RATIO | ADR 比率 |
| ADR_TRAD_VOL | ADR 成交量 |
| HSG_HOLD_AMOUNT | 滬深港通持股金額 |
| ADR_PRICE_HK | ADR 港股關聯價 |
| HSG_DAY_FLOW | 滬深港通當日資金流 |
| HSG_WEEK_FLOW | 滬深港通近一週資金流 |
| HSG_MONTH_FLOW | 滬深港通近一月資金流 |
| HSG_QUATER_FLOW | 滬深港通近一季資金流 |
| TTM_PE | TTM 市盈率 |
| ANNUAL_PE | 靜態市盈率 |
| BMP_PRICE | 暗盤價 |
| BMP_PRICE_CHANGE_VAL | 暗盤漲跌額 |
| BMP_PRICE_CHANGE_RATE | 暗盤漲跌幅 |
| WEIGHT | 板塊權重 |
| EFFECT_DOT | 影響點數 |
| US_FUTURE_DEFAULT | 美股期貨默認排序 |
| LAST_SETTLE_PRICE | 昨結算價（期貨） |
| POSITION | 持倉量（期貨） |
| POSITION_CHANGE | 日增倉（期貨） |
| LAST_TRADE_TIME | 最後交易時間（期貨） |
| EN_NAME | 英文名稱 |
| DARK_CHANGE_RATIO | 暗盤漲跌幅（兼容字段） |
| DARK_CHANGE_VAL | 暗盤漲跌額（兼容字段） |
| PB | 市淨率 |
| TRUST_AUM | 信託基金資產規模 AUM |
| TRADE_INFO | 交易信息 |
| CURRENCY_CODE | 貨幣代碼 |
| MATURITY_DATE | 到期日（窩輪/可轉債） |
| RELATION_WEIGHT | 關聯權重 |
| CONVERT_PREMINUM_RATIO | 可轉債溢價率 |
| STRB_PREMIUM_RATIO | 跨價權證溢價率 |
| PUT_LEVER_PRICE | 認沽證槓桿價 |
| CALL_LEVER_PRICE | 認購證槓桿價 |
| STRB_VALUE | 跨價權證價值 |
| CONVERT_STOCK_PRICE | 可轉債轉股價 |
| WRNT_LAST_TRADE_DATE | 窩輪最後交易日 |
| CHANGE_RATIO_3_YEAR | 3 年漲跌幅 |
| JA_NAME | 日文名稱 |
| OVERNIGHT_PRICE | 夜盤價 |
| OVERNIGHT_TURNOVER | 夜盤成交額 |
| OVERNIGHT_VOLUME | 夜盤成交量 |
| OVERNIGHT_AMPLITUDE | 夜盤振幅 |
| OVERNIGHT_PRICE_CHANGE_VAL | 夜盤漲跌額 |
| OVERNIGHT_CHANGE_RATE | 夜盤漲跌幅 |
| HOT | 熱度 |
| ETF_LEVERAGE | ETF 槓桿倍數 |
| DIVIDEND_TTM | TTM 股息 |
| PAYOUT_RATIO_LFY | 派息率 LFY |
| DISTRIBUTION_FREQUENCY | 派息頻率 |
| MAX_DIVIDEND_GROW_YEAR | 最大連續派息增長年數 |
| DIVIDEND_INCREASE_RATE_1YEAR | 近 1 年派息增長率 |
| AVERAGE_DIVIDEND_YIELD_5YEAR | 近 5 年平均股息率 |
| CHANGE_RATIO_24H | 24 小時漲跌幅 |
| DEBT_ASSET_RATIO | 資產負債率 |
| TH_NAME | 泰文名稱 |

## price_type（價格類排序口徑，入參） {#price-type}

| 取值 | 含義 |
|-|-|
| NORMAL | 正常價（默認） |
| BEFORE | 盤前價 |
| AFTER | 盤後價 |
| OVERNIGHT | 夜盤價 |

## statement_type（財報報表類型，入參） {#statement-type}

| 取值 | 含義 |
|-|-|
| 1 | Income statement（利潤表） |
| 2 | Balance sheet（資產負債表） |
| 3 | Cash flow statement（現金流量表） |
| 4 | Key indicators（主要指標） |

## financial_type（財報期類型，入參/出參） {#financial-type}

| 取值 | 含義 |
|-|-|
| 0 | 自動匹配（僅入參；按 `date` 自動匹配期類型，[主營構成](./fundamentals/revenue-breakdown)接口用） |
| 1 | Q1（一季報，單季） |
| 2 | Q2（二季報，單季） |
| 3 | Q3（三季報，單季） |
| 4 | Q4（四季報，單季） |
| 5 | Q6（累計中報，上半年累計） |
| 6 | Q9（累計三季報，前三季累計） |
| 7 | Annual（年報） |
| 8 | 聚合季報（僅美股；[主營構成](./fundamentals/revenue-breakdown)接口用） |
| 9 | 全部單季報（Q1~Q4），多期選擇器，僅入參 |
| 10 | 單季報 + 年報（Q1~Q4 及年報），多期選擇器，僅入參；[財務報表](./fundamentals/statements)接口默認值 |
| 11 | 全部累計季報（Q1, Q6, Q9, 年報），多期選擇器，僅入參 |
| 102 | 全部累計季報（Q1, Q6, Q9, 年報），多期選擇器，僅入參；[營運效率](./fundamentals/company-operational-efficiency)接口用 |
| 70 | 馬來西亞 Other 單季報（`period_text` 後綴 `SQ`） |
| 71 | 馬來西亞 Other 累計季報（`period_text` 後綴 `CQ`） |

## financial_structure（財報子結構編號，出參） {#financial-structure}

不同 `statement_type` 對應不同的 `structure` 集合；每條 `item_list` 記錄均已附帶 `display_name`，調用方通常無需按編號硬編碼解析。

| `structure` | `structure_name` | 含義 |
|-|-|-|
| 1 | `NORMAL_KCB` | 科創板-普通 |
| 2 | `BANK_KCB` | 科創板-金融 |
| 3 | `NORMAL_A` | A 股-普通 |
| 4 | `BANK_A` | A 股-金融 |
| 5 | `NORMAL_HK` | 港股-普通 |
| 6 | `BANK_HK` | 港股-銀行 |
| 7 | `INSURANCE_HK` | 港股-保險 |
| 8 | `NORMAL_MSTAR` | 美/新/加/澳股-普通 |
| 9 | `BANK_MSTAR` | 美/新/加/澳股-銀行 |
| 10 | `INSURANCE_MSTAR` | 美/新/加/澳股-保險 |
| 11 | `NONNORMAL_MSTAR` | 美/新/加/澳股-普通（非標準） |
| 12 | `NONBANK_MSTAR` | 美/新/加/澳股-銀行（非標準） |
| 13 | `NONINSURANCE_MSTAR` | 美/新/加/澳股-保險（非標準） |
| 14 | `NORMAL_MAIN_INDEX_US` | 美股關鍵指標-普通 |
| 15 | `BANK_MAIN_INDEX_US` | 美股關鍵指標-銀行 |
| 16 | `INSURANCE_MAIN_INDEX_US` | 美股關鍵指標-保險 |
| 17 | `NORMAL_MAIN_INDEX_MSTAR` | 新/加/澳股關鍵指標-普通 |
| 18 | `BANK_MAIN_INDEX_MSTAR` | 新/加/澳股關鍵指標-銀行 |
| 19 | `INSURANCE_MAIN_INDEX_MSTAR` | 新/加/澳股關鍵指標-保險 |

## expiration_cycle（期權到期週期） {#expiration-cycle}

| 取值 | 含義 |
|-|-|
| MONTH | 月度合約 |
| WEEK | 周度合約 |
| END_OF_MONTH | 月末合約 |
| QUARTERLY | 季度合約 |
| WEEKMON | 週一到期 |
| WEEKTUE | 週二到期 |
| WEEKWED | 週三到期 |
| WEEKTHU | 週四到期 |
| WEEKFRI | 週五到期 |
| N/A | 未知 |

## index_option_type（指數期權類型 / 期權市場類別） {#index-option-type}

- **期權分析接口入參**（僅指數標的需傳入，正股不傳）：使用下表整數枚舉；期權鏈響應中的 `index_option_type` 返回字符串 `NORMAL`（標準）、`SMALL`（迷你）或 `N/A`。
- **[行情快照](./realtime/market-snapshot)與[實時報價](./realtime/stock-quote)出參**：`index_option_type`（實時報價中位於 `option_ex_data.index_option_type`）返回標的基礎期權市場類別整數枚舉：`0`=非期權、`1`=港股期權、`2`=美股期權、`4`=日股期權。

| 取值 | 市場 | 含義 |
|-|-|-|
| 1 | HK | 恒生指數 (HSI) |
| 2 | HK | 國企指數 (HSCEI) |
| 3 | HK | 小型恒指 (Mini-HSI) |
| 4 | HK | 小型國指 (Mini-HSCEI) |
| 5 | HK | 恒生科技指數 (HSTECH) |
| 1000 | US | 兜底指數期權 |
| 1001 | US | VIX |
| 1002 | US | SPX |
| 1003 | US | XSP |
| 1004 | US | NDX |
| 1005 | US | EFS |
| 1006 | US | MXS |
| 1007 | US | DJX |
| 1008 | US | OEX |
| 1009 | US | SIXB |
| 1010 | US | SIXI |
| 1011 | US | SIXM |
| 1012 | US | SIXU |
| 1013 | US | SIXV |
| 1014 | US | XEO |
| 1015 | US | BKX |
| 1016 | US | XAU |
| 1017 | US | OSX |
| 1018 | US | SOX |
| 1019 | US | UTY |
| 1020 | US | RUT |
| 1021 | US | SIXRE |
| 1022 | US | XND |
| 1023 | US | CBTX |
| 1024 | US | MBTX |
| 2001 | JP | N225 |
| 2002 | JP | N225M |
| 2003 | JP | TOPIX |

### 指數期權接口差異

Gamma 敞口接受上表全部 33 個指數期權取值，包括 `1002`（SPX）、`1004`（NDX）；未設枚舉限制的統計接口（波動率微笑、期權鏈統計、標的歷史統計/概覽/歷史波動率）亦接受對應市場指數取值。期權鏈、期權到期日、最大痛點與成交量/持倉量分佈排除 `1002`、`1004`；期權策略與策略價差僅支持美股指數期權 `1000~1024`（不含 `1002`、`1004`，不支持港股 `1~5` 與日股 `2001~2003`）。股票期權標的不傳 `index_option_type`。

## sort_field（期權異動排序字段，入參） {#option-event-sort-field}

[期權異動](./derivatives/option-event)按全部匹配記錄排序後分頁。`is_asc=false`（默認）為降序，`true` 為升序。更改排序或篩選條件後需清空 `page_flag`。

| 取值 | 含義 |
|-|-|
| TIME | 成交時間（默認） |
| VOLUME | 單筆成交量 |
| TURNOVER | 單筆成交額 |
| IV | 隱含波動率 |

## filter_standard（標準/非標準期權過濾，入參） {#filter-standard}

| 取值 | 含義 |
|-|-|
| ALL | 全部（默認） |
| STANDARD | 僅標準期權 |
| NON_STANDARD | 僅非標準期權（FLEX 等調整後合約） |

## combo_strategy（組合期權策略類型，入參/出參） {#combo-strategy}

用於 [組合期權策略](/zh-hk/api/quote/derivatives/option-strategy) 與 [組合期權價差](/zh-hk/api/quote/derivatives/option-strategy-spread) 的 `strategy` 字段（整數）。與交易下單的字符串枚舉 `option_strategy` **不是同一套**，不要混用。未列出的數值（如 `3` / `5` / `10` / `12`）不在支持的枚舉內，傳入返回 `ret_code=-3`。

須 `spread` 的策略：不傳 `spread` 時返回業務錯誤（`ret_code=-5`）。請先調價差接口，再把 `default_spread` 或 `spread_list` 中的值傳入策略接口。

| 取值 | 名稱 | 含義 | 須 `spread` | 須 `far_expire_time` |
|-|-|-|-|-|
| 1 | SingleOption | 單腿期權 | 否 | 否 |
| 2 | Covered | 備兌 | 否 | 否 |
| 4 | Spread | 垂直價差 | 是 | 否 |
| 6 | Straddle | 跨式 | 否 | 否 |
| 7 | Strangle | 寬跨式 | 是 | 否 |
| 8 | Collar | 領口 | 是 | 否 |
| 9 | Butterfly | 蝶式 | 是 | 否 |
| 11 | Condor | 鷹式 | 是 | 否 |
| 13 | IronButterfly | 鐵蝶 | 是 | 否 |
| 14 | IronCondor | 鐵鷹 | 是 | 否 |
| 15 | CalendarSpread | 日曆價差 | 否 | 是 |
| 16 | DiagonalSpread | 對角價差 | 是 | 是 |
| 100 | Customize | 自定義 | 否 | 否 |

`quote.option_strategy` 返回的 `combo_list` 一項永遠是一套組合，腿在 `legs[]`。`Covered(2)` / `Collar(8)` 會在期權腿前補路徑正股（`instrument=STOCK`），不下發 `side` / `quantity`；詢價時由調用方填寫。港股不支持 `2/8`。

## option_standard_type（期權規格類型，出參） {#option-standard-type}

用於期權鏈、[期權到期日](./derivatives/option-expiration)與組合期權腿的 `option_standard_type`。到期日列表中未提供時省略；入參篩選使用 [filter_standard](#filter-standard)，可傳 `ALL`，不能傳 `N/A`。

| 取值 | 含義 |
|-|-|
| STANDARD | 標準期權 |
| NON_STANDARD | 非標準期權（FLEX 等調整後合約） |
| N/A | 未知 / 未映射 |

## exercise_type（期權到期日行權方式，出參） {#exercise-type}

用於[期權到期日](./derivatives/option-expiration)的 `expiration_list[].exercise_type`；未提供時省略。

| 取值 | 含義 |
|-|-|
| AMERICAN | 美式 |
| EUROPEAN | 歐式 |
| BERMUDA | 百慕大式 |
| N/A | 未知或未映射 |

## settlement_mode（期權到期日結算時段，出參） {#settlement-mode}

用於[期權到期日](./derivatives/option-expiration)的 `expiration_list[].settlement_mode`；未提供時省略。

| 取值 | 含義 |
|-|-|
| AM | 上午結算 |
| PM | 下午結算 |
| N/A | 未知或未映射 |

## combo_leg_instrument（組合期權腿品類，出參） {#combo-leg-instrument}

用於 [組合期權策略](/zh-hk/api/quote/derivatives/option-strategy) 的 `legs[].instrument`。詢價接口的腿不帶該字段，靠 `code` 區分期權與正股。

| 取值 | 含義 |
|-|-|
| OPTION | 期權合約 |
| STOCK | 標的正股（僅 Covered / Collar 包含正股腿） |

## combo_side（組合詢價腿方向，入參/回顯） {#combo-side}

用於 [組合期權詢價](/zh-hk/api/quote/derivatives/combo-option-quote) 的 `legs[].side`。不會根據策略類型推斷，必須由調用方傳入。與逐筆 `ticker_direction` 的 BUY/SELL（買盤/賣盤）不是同一語義。

| 取值 | 含義 |
|-|-|
| BUY | 買入該腿 |
| SELL | 賣出該腿 |

## holder_type（股東類型，入參/出參） {#holder-type}

用於[股東持股變動](./fundamentals/shareholders-holding-changes)的 `holder_type`（英文文本）/ `holder_type_id`（數值），以及[股東持股明細](./fundamentals/shareholders-holder-detail)的 `request_type`（另含 `1000`=全部，默認 `1000`）。

| holder_type_id | holder_type（對外英文） | 含義 |
|-|-|-|
| 1 | Other Institution | 其他機構 |
| 2 | Traditional Investment Manager | 傳統投資經理 |
| 3 | Hedge Fund Manager / CTA | 對沖基金 |
| 4 | VC / PE Firm | 風險資本/私募股權 |
| 5 | Corporate Pension Plan Sponsor | 企業年金 |
| 6 | Foundation Fund Sponsor | 基金會基金 |
| 7 | Insurance Company | 保險公司 |
| 8 | Bank / Investment Bank | 銀行/投資銀行 |
| 9 | Family Office / Trust | 家族辦公室/信託 |
| 10 | Sovereign Wealth Fund | 主權財富基金 |
| 11 | REIT / Real Estate Investment Manager | REIT |
| 12 | Structured Finance Pool Manager | 結構化融資經理 |
| 13 | Union Pension Plan Sponsor | 聯合養老金 |
| 14 | Government Pension Plan Sponsor | 政府養老金 |
| 15 | Endowment Fund Sponsor | 捐贈基金 |
| 100 | Individual Insider | 個人 |
| 200 | ADR Issuer | ADS |
| 300 | Public Corporation | 上市公司 |
| 400 | Private Corporation | 未公開上市公司 |
| 500 | State-Owned Shares | 國有股 |

## pub_type（財報披露時點類型，出參） {#pub-type}

| 取值 | 含義 |
|-|-|
| 0 | 當天披露（未識別出具體盤前/盤後） |
| 1 | 盤前 |
| 2 | 盤後 |

## delivery_type（交割方式，出參） {#delivery-type}

| 取值 | 含義 |
|-|-|
| UNKNOWN | 未知 / 未指定 |
| PHYSICAL | 實物交割 |
| CASH | 現金交割 |

## query_time_period（期權波動率查詢時間週期，入參） {#query-time-period}

| 取值 | 含義 |
|-|-|
| 1 | 1 周 |
| 2 | 1 月（默認） |
| 3 | 3 月 |
| 4 | 6 月 |
| 5 | 1 年 |

## impvol_status（期權波動率分析狀態，出參） {#impvol-status}

| 取值 | 含義 |
|-|-|
| FLUCTUATING | 震盪中 |
| OVERVALUED | 高估 |
| UNDERVALUED | 低估 |


## settle_result（事件合約結算結果） {#settle-result}

用於[行情快照](./realtime/market-snapshot)、[實時報價](./realtime/stock-quote)及[推送數據](./push/data-format)中 `event_contract_ex_data.settle_result`。

| 取值 | 含義 |
|-|-|
| `0` | 未結算或非事件合約 |
| `1` | Yes（是 / 命中） |
| `2` | No（否 / 未命中） |
| `3` | 其他特殊結算 |

## unit_type（宏觀指標單位，出參） {#unit-type}

[宏觀指標摘要](./macro-and-events/macro-indicator-summary)與[歷史公佈值](./macro-and-events/macro-indicator-history)中的 `value`、`previous_value` 和 `predict_value` 共用此單位。`null` 表示沒有可展示的數值，`"0"` 表示零。

| 取值 | 含義 |
|-|-|
| PERCENT | 百分比，以小數表示（如 `"0.0374"` 表示 `3.74%`） |
| VALUE | 絕對數值 |
| INDEX | 指數點位 |
| UNKNOWN | 未知單位 |

## 景氣檔位（prosperity_band） {#prosperity-band}

產業鏈、節點及個股使用同一檔位：

| 值 | 含義 |
| --- | --- |
| UNSPECIFIED | 未評級 |
| BOOMING | 高景氣 |
| EXPANDING | 擴張 |
| STABLE | 平穩 |
| SUBDUED | 低迷 |

## 歷史額度池（pool） {#history-quota-pool}

`standard`：普通標的；`option`：期權鏈。兩個池總額度相同，用量獨立。訂閱不使用此參數。

## indicator_filters（技術指標）

| 取值 | 含義 |
| --- | --- |
| `CCI` | CCI |
| `KDJ` | KDJ |
| `BIAS` | BIAS |
| `AR` | AR |
| `BR` | BR |
| `VR` | VR |
| `PSY` | PSY |
| `OSC` | OSC |
| `WMSR` | WMSR |
| `MACD` | MACD |
| `BOLL` | BOLL |
| `MA` | MA |
| `RSI6` | RSI6 |
| `RSI12` | RSI12 |
| `RSI24` | RSI24 |

## analysis_dimensions（資金面分析維度）

| 取值 | 含義 |
| --- | --- |
| `funds_distribution` | 資金分佈 |
| `funds_broker` | 買賣經紀商 |
| `funds_flow` | 資金流向 |
| `short_sell_number` | 賣空數量 |
| `short_sell_ratio` | 賣空比例 |
| `short_sell_number_and_ratio` | 賣空數量和比例 |

## analysis_dimensions（衍生品分析維度）

| 取值 | 含義 |
| --- | --- |
| `warrant_ratio` | 牛熊證街貨比例 |
| `warrant_price_distribution` | 牛熊證街貨分佈 |
| `option_unusual` | 期權大單/異動 |
| `option_volatility` | 期權波動率 |
| `option_volume_price` | 期權量價 |
| `option_sentiment` | 期權情緒 |
| `option_comprehensive` | 期權綜合信號 |

## language_id（結果語言）

| 取值 | 含義 |
| --- | --- |
| `0` | 簡體中文（默認） |
| `1` | 繁體中文 |
| `2` | 英語 |
| `4` | 泰語 |
| `5` | 日語 |

## 權限字段枚舉 {#quote-permissions}

### level

| 取值 | 含義 |
| --- | --- |
| `NONE` | 無可用實時行情授權 |
| `LV1` | 一級行情 |
| `LV2` | 二級行情 |
| `LV3` | 三級行情 |
| `SF` | SF 行情 |

### market

| 取值 | 含義 |
| --- | --- |
| `HK` | 香港 |
| `US` | 美國 |
| `CN` | 中國內地 |
| `SG` | 新加坡 |
| `JP` | 日本 |
| `MY` | 馬來西亞 |
| `CC` | 加密貨幣 |
| `KS` | 事件合約 |
| `KR` | 韓國 |
| `AU` | 澳洲 |
| `CA` | 加拿大 |
| `GI` | 環球指數 |

### category

| 取值 | 含義 |
| --- | --- |
| `stock` | 證券 |
| `option` | 期權 |
| `future` | 期貨 |
| `index` | 指數 |
| `otc` | 場外證券 |
| `overnight` | 夜盤 |
| `future_option` | 期貨期權 |
| `crypto` | 加密貨幣 |
| `event_contract` | 事件合約 |

### key / exchange

| 權限點 | 市場 | 品類 | 交易所（未指定時省略） |
| --- | --- | --- | --- |
| `hk_stock` | `HK` | `stock` | — |
| `hk_option` | `HK` | `option` | — |
| `hk_future` | `HK` | `future` | — |
| `us_stock` | `US` | `stock` | — |
| `us_index` | `US` | `index` | — |
| `us_option` | `US` | `option` | — |
| `us_future_cme` | `US` | `future` | `CME` |
| `us_future_cbot` | `US` | `future` | `CBOT` |
| `us_future_nymex` | `US` | `future` | `NYMEX` |
| `us_future_comex` | `US` | `future` | `COMEX` |
| `us_future_cboe` | `US` | `future` | `CBOE` |
| `us_otc` | `US` | `otc` | `OTC` |
| `us_overnight` | `US` | `overnight` | — |
| `us_future_option_cme` | `US` | `future_option` | `CME` |
| `cn_sh` | `CN` | `stock` | `SH` |
| `cn_sz` | `CN` | `stock` | `SZ` |
| `cn_bj` | `CN` | `stock` | `BJ` |
| `sg_stock` | `SG` | `stock` | — |
| `sg_future` | `SG` | `future` | — |
| `jp_stock` | `JP` | `stock` | — |
| `jp_future` | `JP` | `future` | — |
| `jp_option` | `JP` | `option` | — |
| `jp_nikkei_index` | `JP` | `index` | — |
| `my_stock` | `MY` | `stock` | — |
| `my_future` | `MY` | `future` | — |
| `crypto` | `CC` | `crypto` | — |
| `event_contract` | `KS` | `event_contract` | — |
| `kr_stock` | `KR` | `stock` | — |
| `au_stock` | `AU` | `stock` | — |
| `ca_stock` | `CA` | `stock` | — |
| `global_index` | `GI` | `index` | — |

- `us_future_cboe` 為預留權限項，當前固定返回 `"NONE"`。
- 北交所（`BJ`）實時行情、買賣盤與訂閱准入當前跟隨滬深正股實時權限（`cn_sh` 或 `cn_sz` 具備 `LV1` 即放行），不單獨依賴 `cn_bj`；A 股實時行情與買賣盤當前統一按 `LV1`（5 檔）判定。
