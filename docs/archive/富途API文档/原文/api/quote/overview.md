---
title: 概覽
sidebar_position: 0
---

# 行情 API 概覽

行情接口提供實時及歷史市場數據，覆蓋港股、美股、A 股、新加坡、日本、澳洲、加拿大、馬來西亞、韓國、外匯、加密貨幣及事件合約等市場。

## 接口分類

| 模組 | 覆蓋範圍 |
| --- | --- |
| [實時行情](/zh-hk/api/quote/realtime/market-snapshot) | 行情快照、實時報價、買賣盤、當前 K 線、分時數據、逐筆成交。 |
| [行情推送](/zh-hk/api/quote/push/overview) | WebSocket 行情推送：鑑權、訂閱、心跳、數據格式、錯誤碼與限頻。 |
| [基本數據](/zh-hk/api/quote/basic-data/stock-basicinfo) | 股票基本信息、交易日曆、復權因子、所屬板塊、歷史 K 線、[K 線閉合時間](./basic-data/kline-close-time)、[成交量價格分佈](./basic-data/volume-profile)、[K 線足跡圖](./basic-data/footprint)、市場狀態、[無風險利率](./basic-data/risk-free-rate)、搜索、[量化與指標 Python 文檔](./basic-data/quant-python-docs)、[權限](./basic-data/permissions)、[API 目錄](./basic-data/api-directory)，以及[歷史 K 線額度](./basic-data/quota-history-kline)與[訂閱額度](./basic-data/quota-subscription)查詢。 |
| [期權與衍生品](/zh-hk/api/quote/derivatives/reference-future) | 關聯期貨、期貨合約信息與季節性/持倉分析，期權到期日、期權鏈、組合期權策略/價差/詢價、波動率與行權概率，以及牛熊證街貨概覽與分佈。 |
| [ETF](/zh-hk/api/quote/etf/etf-screen) | ETF 篩選、淨資產、持倉明細、風格箱與關聯基金。 |
| [加密與事件合約](/zh-hk/api/quote/crypto-and-events/crypto-fear-greed-history) | 加密行情（恐貪指數、市場總覽、關聯股與機構持倉）；事件合約（分類、系列、合約列表與組合詢價）。 |
| [選股、板塊與榜單](/zh-hk/api/quote/screening-and-ranks/stock-screen) | 全市場篩選（股票/窩輪/期權）；板塊列表、成分股與[板塊成分股指標](./screening-and-ranks/plate-indicator)；排行（盤前盤後、夜盤、領漲領跌、熱度、賣空、股息、盈利超預期）；產業鏈列表、詳情、[個股所屬產業鏈](./screening-and-ranks/industrial-chain-by-stock)、產業板塊與熱力圖；K 線形態分析、相似 K 線與形態選股；技術面、資金面與衍生品異動摘要。 |
| [資金與籌碼](/zh-hk/api/quote/capital-flow/capital-flow) | 日內與歷史資金流向、資金分佈；滬深港通南北向資金流、累計淨買額、持股比例、個股資金榜與十大成交股；港股十大買賣經紀商與持股明細；每日賣空成交、空頭持倉與日股信用數據；個股籌碼分佈與歷史成本結構。 |
| [機構與大戶持倉](/zh-hk/api/quote/institution-holdings/institution-distribution) | 機構列表、概況、持股與行業分佈；ARK 持倉、交易與收益率；知名人士與大戶持倉及變動。 |
| [公司與財務](/zh-hk/api/quote/fundamentals/company-profile) | 公司簡介、高管與經營效率；財務報表、營收構成、財報預期與價格走勢；估值詳情與指數/板塊估值；公司行為（分紅派息、股票回購、拆合股）；股東概況、機構/內部人持股與變動。 |
| [研報與評級](/zh-hk/api/quote/research/analyst-consensus) | 分析師一致預期、評級匯總、目標價、晨星報告、機構與分析師歷史評級及變動。 |
| [宏觀、日曆與新股](/zh-hk/api/quote/macro-and-events/macro-fed-watch-dot-plot) | 宏觀指標、歷史公佈值與 FedWatch；財經日曆（分紅派息日曆、財報日曆、經濟事件日曆）；港股、美股、新加坡、馬來西亞、A 股、日股新股列表、遞表企業及配售結果。 |
| [個性化](/zh-hk/api/quote/watchlist/user-security) | 自選股列表、自選股分組、修改自選股。 |

## 標的代碼格式

所有行情接口使用統一的標的代碼格式：`{MARKET}.{CODE}`

| 市場 | 前綴 | 示例 |
| --- | --- | --- |
| 港股 | `HK` | `HK.00700`、`HK.09988` |
| 美股 | `US` | `US.AAPL`、`US.TSLA`、`US..SPX`（指數） |
| 上證 | `SH` | `SH.600519` |
| 深證 | `SZ` | `SZ.000001` |
| 北交所 | `BJ` | `BJ.830799` |
| 新加坡 | `SG` | `SG.D05` |
| 日本 | `JP` | `JP.9984` |
| 澳洲 | `AU` | `AU.BHP` |
| 加拿大 | `CA` | `CA.SHOP` |
| 馬來西亞 | `BMS` | `BMS.1155` |
| 韓國 | `KR` | `KR.005930` |
| 外匯 | `FX` | `FX.EURUSD`、`FX.USDCNH` |
| 加密貨幣 | `CC` | `CC.BTC`、`CC.HSK.BTCUSD`（指定交易所格式 `CC.{EX}.{CODE}`） |
| 事件合約 | `KS` | `KS.KXBTCD-27DEC31.EVENT` |

期貨、外匯、全球指數及按市場傳參時的前綴差異（如 `MY`、`BMD`、`JP_FUTURE`、`SG_FUTURE`、`FX`、`GI` 等）見[命名詞典](./naming-dictionary#market)。

## 分頁與響應

分頁接口分別使用 `next_key/limit/has_more`、`page_flag/page_size/completed`、`offset/limit/has_more` 或時間遊標；歷史 K 線另支持 `page_token`。請按[分頁約定](./pagination)和具體接口說明調用，不能混用參數名。

大部分接口使用 `ret_code/ret_msg/data`，部分接口使用 `code/message/data`；錯誤信封也隨接口而異，以具體接口文檔為準。業務失敗通常仍返回 HTTP 200，應讀取業務錯誤碼。

部分可空字段在無可用數據時返回 `null`，與省略字段、空數組 `[]` 及數值 `0` 含義不同。調用方解析響應時應保留這些區分。

## 額度

查看當前賬戶的[行情權限](./basic-data/permissions)、[歷史 K 線額度](./basic-data/quota-history-kline)和[訂閱額度](./basic-data/quota-subscription)。歷史 K 線額度區分標準池（`standard`）與期權池（`option`）分別計量。

## 通用錯誤碼 {#error-codes}

以下為多數採用 `ret_code / ret_msg` 信封的 REST 行情接口通用錯誤碼（各接口的具體觸發條件或額外錯誤碼以具體接口頁為準）：

| ret_code | error.code | 說明 |
| --- | --- | --- |
| `-3` | `invalid_parameter` | 缺少必填參數或參數格式、範圍、枚舉值不合法 |
| `-5` | `internal_error` / `backend_biz_error` | 服務內部錯誤或後端業務處理失敗 |
| `-7` | `invalid_symbol` | 標的代碼無效或無法識別 |
| `-8` | `unsupported` | 當前接口不支持該市場、品類或參數組合 |
| `-9` | `permission_denied` | 未登錄、訪問策略拒絕或缺少對應市場行情權限 |
| `-10` | `no_data` | 當前查詢條件下無可用業務數據 |
| `-11` | `rate_limited` | 請求過於頻繁，請按響應頭 `Retry-After` 秒數退避 |
| `-12` | `history_quota_exceeded` | 歷史額度已用盡 |
| `-13` | `quota_unavailable` | 額度或限頻服務暫不可用，請稍後重試 |

## 參考

- [命名詞典](/zh-hk/api/quote/naming-dictionary)：枚舉值對照表，包含所有行情接口使用的枚舉定義。
