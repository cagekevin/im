---
title: 更新日誌
sidebar: false
outline: [2, 2]
pageClass: changelog-page
# 寫作規則：按日期倒序。每條標明類型（新增 / 變更 / 修復 / 廢棄 / 不相容）和模組；參數、列舉和示例只在對應介面頁維護。受影響介面只寫 method + path，不要用連結。

---

# 更新日誌

## 2026-12-18

### 交易時段新增盤後取值

**新增** · 交易

`trading_session` 新增枚舉值 `Post-Mkt`，表示盤後，僅適用於韓股。美股原有取值不變；美股市價單仍僅支持 `RTH`。訂單查詢與交易事件推送返回的 `session` 也會出現該取值。

受影響介面：

- `POST /api/v1.0/accounts/{acc_id}/orders`
- `GET /api/v1.0/accounts/{acc_id}/orders`
- `POST /api/v1.0/accounts/{acc_id}/orders/detail`
- `GET /api/v1.0/accounts/{acc_id}/orders_history`
- `GET /api/v1.0/accounts/{acc_id}/acctradinginfo`

## 2026-12-17

### 宏觀指標區分缺失值和零

**變更** · 行情

宏觀指標的公佈值和前值缺失時返回 `null`。實際為零時仍返回 `"0"`，請兼容兩種結果。摘要增加預測值和單位。接口目錄可識別已聲明的可空響應字段。

受影響介面：

- `GET /api/v1.0/quote/macro/indicator-summary`
- `GET /api/v1.0/quote/macro/indicator-history`
- `GET /api/v1.0/quote/apis`

### 基石認購比例、派息記錄與市場熱度榜

**變更** · 行情

港股新股可查看單個基石投資者的認購比例和公佈狀態。僅在該投資者已公佈時返回其已知的實際股數和比例。分紅記錄支持按派息日篩選，並標明是否達到返回上限。派息統計補充每股金額、幣種和登記日。熱度榜支持跨市場榜和全市場榜。

受影響介面：

- `GET /api/v1.0/quote/{symbol}/ipo/institutions`
- `GET /api/v1.0/quote/{symbol}/corporate-actions/dividends`
- `GET /api/v1.0/quote/{symbol}/corporate-actions/dividend-statistics`
- `GET /api/v1.0/quote/rank/hot-list`

### 期權異動排序、到期日與行情快照

**變更** · 行情

期權異動支持先排序再分頁。到期日查詢返回期權鏈規格，間隔參數僅透傳。快照補充期權估值和槓桿，距到期天數按市場當地日曆日計算，期權缺少到期日時省略該字段。

受影響介面：

- `GET /api/v1.0/quote/option-event`
- `GET /api/v1.0/quote/{symbol}/option-expiration`
- `POST /api/v1.0/quote/snapshot`

### 歷史 K 線支持盤中時間與區間正向翻頁

**變更** · 行情

秒級和分鐘 K 線可指定帶時區的整秒時間。按區間查詢時保留原始起止邊界，向更晚時間翻頁；按數量查詢仍向更早時間翻頁。

受影響介面：

- `GET /api/v1.0/quote/{symbol}/history-kline`

## 2026-12-10

### 授權賬戶增加展示名和字符串賬戶 ID

**新增** · 交易

授權交易賬戶增加 `display_name` 和 `account_id_str`。`account_id` 仍為數字。後續可以用 `account_id_str` 代替 `account_id` 填入路徑參數 `acc_id`，避免 JavaScript 精度問題。`display_name` 當前按英文返回。

受影響接口：

- `GET /api/v1.0/accounts/authorized_trd_accs`

### 新增常見問題

**新增** · 概覽

新增常見問題，覆蓋權限、賬戶、交易和行情。接入時的常見疑問可以在這裡查到答案，也可以把這些問答交給 AI，輔助理解接口用法。

## 2026-12-02

### 新增期權歷史財報週期明細介面

**新增** · 行情

新增期權歷史財報週期明細查詢介面（含財報日前後單日收盤價序列與預測波動價格幅度）。

受影響介面：

- `GET /api/v1.0/quote/{code}/option-report-cycle-history`

### 新增用戶 Python 指標目錄介面

**新增** · 行情

新增當前登錄用戶可見 Python 指標的遊標分頁目錄介面，便於先拉取可用指標的 `guid` 與 `short_name`，再配合用戶 Python 指標查詢介面獲取腳本及參數。

受影響介面：

- `GET /api/v1.0/quote/python-indicators/catalog`

## 2026-11-30

### 下單、改單、撤單介面新增冪等鍵

**新增** · 交易

下單、改單、撤單介面新增可選請求體欄位 `client_request_id`。長度 16–64，僅含字母、數字、`-`、`_`。在 10 分鐘窗口內，相同 `client_request_id` 且請求內容一致時，重試不會再次執行，僅返回首次請求的響應；可用此欄位防止重複提交。不傳則每次為新請求；窗口過後亦視為新請求。攜帶該欄位且產生可緩存結果時，響應頭 `X-Idempotent-Replayed` 為 `false`（首次）或 `true`（回放）；處理中或存儲不可用時可能返回 `Retry-After`。

受影響介面：

- `POST /api/v1.0/accounts/{acc_id}/orders`
- `PUT /api/v1.0/accounts/{acc_id}/orders/{order_id}`
- `DELETE /api/v1.0/accounts/{acc_id}/orders/{order_id}`

## 2026-11-18

### 異動摘要介面改用 GET

**不相容** · 行情

技術面、資金面和衍生品異動摘要介面改用 GET，請求參數透過 URL 查詢字串傳遞。篩選參數有多個值時，重複同名查詢參數。

受影響介面：

- `GET /api/v1.0/quote/{symbol}/unusual/technical`
- `GET /api/v1.0/quote/{symbol}/unusual/capital`
- `GET /api/v1.0/quote/{symbol}/unusual/derivatives`

## 2026-11-12

### LLMs 頁新增網格量化策略演示

**新增** · 概述

LLMs 文檔新增「快速構建您的第一個網格量化策略程序」示例，含演示視頻、參考提示詞及安全提示。

## 2026-11-09

### 模擬交易文檔與網關實現對齊

**變更** · 模擬交易

`market` 統一傳賬戶列表中的 `market_id`（美股正股、ETF、期權使用 100 美股融資融券賬戶）；持倉查詢的 `market` 改為必填；改單須同時傳 `new_qty` 和 `new_price`；下單的 `order_side` 僅接受 1/2，`order_type` 僅接受 1/3；服務端未建單時下單返回 -5 `backend_biz_error`。同步修正 ID、數量、價格和時間的字串類型、枚舉說明、可為 null 的欄位和響應示例。

受影響接口：

- `GET /api/v1.0/sim-trade/accounts`
- `GET /api/v1.0/sim-trade/{acc_id}/cash-info`
- `GET /api/v1.0/sim-trade/{acc_id}/positions`
- `GET /api/v1.0/sim-trade/{acc_id}/orders`
- `GET /api/v1.0/sim-trade/{acc_id}/history-orders`
- `GET /api/v1.0/sim-trade/{acc_id}/max-buy-sell`
- `POST /api/v1.0/sim-trade/{acc_id}/orders`
- `POST /api/v1.0/sim-trade/{acc_id}/orders/{order_id}/modify`
- `POST /api/v1.0/sim-trade/{acc_id}/orders/{order_id}/cancel`

## 2026-11-06

### 行情快照補充歷史收盤價

**新增** · 行情

行情快照補充多個週期的歷史收盤價，保留現有 5 分鐘收盤價欄位，並同步欄位說明和響應示例。

受影響接口：

- `POST /api/v1.0/quote/snapshot`

### 常見錯誤碼補充 HTTP 狀態碼

**變更** · 概述

快速入門的常見錯誤碼章節補充業務錯誤碼對應的 HTTP 狀態碼。

## 2026-11-03

### 行情文檔與網關實現對齊

**修復** · 行情

補充歷史 K 線令牌續頁、動態限頻；修正請求約束、返回數組層級、數值類型、產業鏈景氣信息、組合詢價與期權字段，並同步示例和命名詞典。

受影響接口：
- `GET /api/v1.0/quote/industrial-chain/by-plate`
- `GET /api/v1.0/quote/industrial-chain/detail`
- `GET /api/v1.0/quote/industrial-chain/list`
- `GET /api/v1.0/quote/industrial-plate/stock`
- `GET /api/v1.0/quote/{code}/option-gamma-exposure`
- `GET /api/v1.0/quote/{symbol}/history-kline`
- `POST /api/v1.0/quote/combo-quotes`
- `POST /api/v1.0/quote/option-zero-dte-contract`

### 補充下單和改單結果處理說明

**變更** · 交易

補充下單 / 改單後的結果處理說明：如何識別需確認、網頁跳轉與失敗，並在下單、改單頁增加入口。

受影響介面：
- `POST /api/v1.0/accounts/{acc_id}/order_confirm`
- `POST /api/v1.0/accounts/{acc_id}/orders`
- `PUT /api/v1.0/accounts/{acc_id}/orders/{order_id}`

### 下單介面補充支持的訂單類型說明

**變更** · 交易

下單介面文檔補充支持的 `order_type` 分類說明（常規、止損/觸及、跟蹤止損、算法單）及關鍵附加字段；並說明多腿用 `order_class=MLEG` 表達，以及不支持的入參取值。

受影響介面：
- `POST /api/v1.0/accounts/{acc_id}/orders`

### 訂單費用介面不支持加拿大證券商賬戶

**變更** · 交易

獲取訂單費用介面補充說明：加拿大證券商賬戶不支援查詢訂單費用。

受影響介面：
- `GET /api/v1.0/accounts/{acc_id}/orders/{order_id}/fees`

## 2026-10-29

### 新增異動摘要介面

**新增** · 行情

新增技術面、資金面和衍生品異動摘要介面。

受影響介面：
- `POST /api/v1.0/quote/{symbol}/unusual/technical`
- `POST /api/v1.0/quote/{symbol}/unusual/capital`
- `POST /api/v1.0/quote/{symbol}/unusual/derivatives`

## 2026-10-28

### 新增行情權限與額度、API 費用說明

**新增** · 概覽

補充行情權限與額度、API 費用兩章，說明各市場行情獲取方式、訂閱與期權額度，以及行情卡與交易收費入口。

## 2026-10-27

### 查詢最大買賣數量新增交易時段參數

**新增** · 交易

查詢最大買賣數量介面新增可選參數 `session`（僅美股適用），與下單介面保持一致。

受影響介面：
- `GET /api/v1.0/accounts/{acc_id}/acctradinginfo`

### 行情與模擬交易更新

**新增** · 行情

補充事件合約里程碑列表、知名人士持倉，以及歷史十大經紀商。參數和示例見對應接口頁。

**變更** · 模擬交易

模擬交易改為交易讀寫權限，查詢訂單需傳 `market`。資金、持倉、下單示例同步當前返回結構。

## 2026-10-26

### 新增行情接口

**新增** · 行情

補充 ETF 篩選與持倉、滬深港通、牛熊證、籌碼分佈、K 線形態、港股 IPO 資料、期貨分析、期權波動率，以及標的關聯查詢。參數和示例見對應接口頁。

**移除** · 資訊

資訊接口暫不在文檔中提供。

### API reference 文檔內容優化

**修復** · 交易

訂單類型、交易方向、有效期、交易時段等枚舉不再在 API reference 中重複列出，統一參考交易命名詞典，同時優化文檔內容。

受影響介面：

- `POST /api/v1.0/accounts/{acc_id}/orders`
- `GET /api/v1.0/accounts/{acc_id}/acctradinginfo`
- `GET /api/v1.0/accounts/{acc_id}/funds`
- `GET /api/v1.0/accounts/{acc_id}/positions`
- `GET /api/v1.0/accounts/authorized_trd_accs`
- `GET /api/v1.0/accounts/{acc_id}/orders`
- `POST /api/v1.0/accounts/{acc_id}/orders/detail`
- `GET /api/v1.0/accounts/{acc_id}/orders_history`

## 2026-10-23

### 新增追蹤止損單

**新增** · 交易

下單、改單支援追蹤止損市價單與限價單，新增 `TRAILING_STOP`、`TRAILING_STOP_LIMIT` 訂單類型；新增 `PositionOpenType` 列舉控制是否允許開倉，訂單查詢回應的 `Order` 結構同步返回 `position_open_type`。

受影響介面：

- `POST /api/v1.0/accounts/{acc_id}/orders`
- `PUT /api/v1.0/accounts/{acc_id}/orders/{order_id}`
- `GET /api/v1.0/accounts/{acc_id}/orders`
- `POST /api/v1.0/accounts/{acc_id}/orders/detail`
- `GET /api/v1.0/accounts/{acc_id}/orders_history`

### 新增算法單

**新增** · 交易

下單、改單支援 TWAP、VWAP、POV、Slicer、PEG、Iceberg 六類算法單，新增 `TWAP` / `TWAP_LIMIT` / `VWAP` / `VWAP_LIMIT` / `POV` / `POV_LIMIT` / `SLICER` / `SLICER_LIMIT` / `PEG` / `PEG_LIMIT` / `ICEBERG_LIMIT` 訂單類型；請求體新增 `algo_info` 參數（`AlgoInfo` 結構，含 `start_time` / `end_time` / `pricing_strategy` / `layering` 通用欄位及各算法子結構 `TwapInfo` / `VwapInfo` / `PovInfo` / `SlicerInfo` / `PegInfo` / `IcebergInfo`），訂單查詢回應同步返回 `algo_info`。

受影響介面：

- `POST /api/v1.0/accounts/{acc_id}/orders`
- `PUT /api/v1.0/accounts/{acc_id}/orders/{order_id}`
- `GET /api/v1.0/accounts/{acc_id}/orders`
- `POST /api/v1.0/accounts/{acc_id}/orders/detail`
- `GET /api/v1.0/accounts/{acc_id}/orders_history`

## 2026-10-20

### 行情與資訊更新

**不兼容** · 行情

資訊改為按內容源、按標的和關鍵詞搜索。社區搜索改為 community-search。標的搜索的條數參數改為 page_size，結果放在 data.items。新增期權 Gamma 敞口、成交量與持倉量分佈。

受影響介面：

- `GET /api/v1.0/news/by-source`
- `GET /api/v1.0/news/by-security`
- `GET /api/v1.0/news/search`
- `GET /api/v1.0/quote/community-search`
- `GET /api/v1.0/quote/search-quote`
- `GET /api/v1.0/quote/{code}/option-gamma-exposure`
- `GET /api/v1.0/quote/{code}/option-trade-interest-distribution`

移除介面：

- `GET /api/v1.0/news/detail`
- `GET /api/v1.0/news/source-latest`
- `GET /api/v1.0/news/stock-list`
- `GET /api/v1.0/quote/find-news`
- `GET /api/v1.0/quote/find-community`
- `GET /api/v1.0/quote/find-stock-feed`



### 新增行情接口

**新增** · 行情

ARK、排行、機構持倉、產業鏈、宏觀、加密行情、事件合約、分紅與財報日曆、日股 IPO，以及衍生品、研報中的新增接口現已開放。字段以各接口頁為準。

## 2026-10-19

### 新增查詢資金流水

**新增** · 交易

按時間範圍、方向、標的分頁查詢資金流水。

受影響介面：`GET /api/v1.0/accounts/{acc_id}/cash_logs`

### 新增查詢組合可交易資訊

**新增** · 交易

查多腿期權組合的購買力和保證金佔用。

受影響介面：`POST /api/v1.0/accounts/{acc_id}/combo_trading_info`

### 新增查詢訂單費用

**新增** · 交易

查訂單佣金、稅費等明細。外匯訂單暫不支援。

受影響介面：`GET /api/v1.0/accounts/{acc_id}/orders/{order_id}/fees`

### 新增查詢融資融券數據

**新增** · 交易

按券商批量查融資融券保證金比率和借貸資訊。

受影響介面：`GET /api/v1.0/margin_ratio`

### 擴展外匯與預測市場（事件合約）交易能力

**變更** · 交易

下單、改單、最大買賣數量查詢介面新增支援外匯與預測市場（事件合約）標的，新增 `IOC` 有效期、事件合約 Combo 的 `quote_id` / `rfq_id` 參數及 `OrderExtra` 回應欄位；成交查詢與交易事件推送暫不支援外匯訂單。

受影響介面：

- `POST /api/v1.0/accounts/{acc_id}/orders`
- `PUT /api/v1.0/accounts/{acc_id}/orders/{order_id}`
- `GET /api/v1.0/accounts/{acc_id}/acctradinginfo`
- `GET /api/v1.0/accounts/{acc_id}/order_fills`
- `GET /api/v1.0/accounts/{acc_id}/fills_history`

## 2026-10-10

### 日本券商適配

**變更** · 交易

新增了對日本券商的交易支援。

受影響介面：

- `GET /api/v1.0/accounts/authorized_trd_accs`
- `GET /api/v1.0/accounts/{acc_id}/funds`
- `GET /api/v1.0/accounts/{acc_id}/positions`
- `POST /api/v1.0/accounts/{acc_id}/orders`
- `GET /api/v1.0/accounts/{acc_id}/acctradinginfo`
