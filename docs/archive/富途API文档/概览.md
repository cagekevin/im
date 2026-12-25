---
title: 概覽
sidebar_position: 0
---

# 概覽

富途 OpenAPI 為具備研發能力的投資者提供行情與交易的程式化介面，幫助您基於自己的策略搭建交易或行情分析工具。

## 能力概覽

| 分類 | 說明 |
| --- | --- |
| 實時行情 | 行情快照、實時報價、買賣盤、當前 K 線、分時數據、逐筆成交 |
| 行情推送 | WebSocket 行情推送：鑑權、訂閱、心跳、數據格式、錯誤碼與限頻 |
| 基本數據 | 股票基本資訊、交易日曆、復權因子、所屬板塊、歷史 K 線、市場狀態、搜索、權限與額度查詢 |
| 期權與衍生品 | 關聯期貨、期貨合約資訊、期權到期日、期權鏈、組合期權策略/價差/詢價、波動率與行權概率、牛熊證 |
| ETF | ETF 篩選、淨資產、持倉明細、風格箱與關聯基金 |
| 加密與事件合約 | 加密行情（恐貪指數、市場總覽、機構持倉）、事件合約（分類、合約列表與組合詢價） |
| 選股、板塊與榜單 | 全市場篩選（股票/窩輪/期權）、板塊、排行榜、產業鏈與熱力圖、K 線形態、異動摘要 |
| 資金與籌碼 | 日內與歷史資金流向、資金分佈、滬深港通、十大經紀商、賣空數據、籌碼分佈 |
| 機構與大戶持倉 | 機構持倉與變動、ARK 持倉與交易、知名人士持倉 |
| 公司與財務 | 公司簡介與高管、財務報表與營收構成、估值、公司行為（分紅、回購、拆合股）、股東持股 |
| 研報與評級 | 分析師一致預期、評級匯總、目標價、晨星報告與歷史評級 |
| 宏觀、日曆與新股 | 宏觀指標與 FedWatch、財經日曆（分紅/財報/經濟事件）、港/美/A/新/馬/日股 IPO |
| 個性化 | 自選股列表、分組管理 |
| 賬戶持倉 | 授權交易賬戶、賬戶資金、持倉列表 |
| 交易 | 下單、改單、撤單、二次確認、最大買賣數量 |
| 訂單 | 未完成訂單、歷史訂單、訂單詳情 |
| 成交 | 當日成交、歷史成交 |
| 資金流水 | 按時間範圍、方向、標的分頁查詢資金流水 |
| 組合可交易 | 查詢組合期權等標的的可交易資訊 |
| 訂單費用 | 查詢訂單佣金、稅費等明細 |
| 融資融券 | 查詢保證金比率和借貸資訊 |
| 交易推送 | 交易事件實時推送，涵蓋下單、改單、撤單、成交等事件 |
| 模擬交易 | 模擬賬戶、資金、持倉、下單、改單、撤單、訂單、歷史訂單、最大買賣數量 |
| 加密貨幣交易 | 下單、改單、撤單、查詢最大買賣數量、訂單管理、成交查詢 |

## 行情數據

支持香港、美國、A 股、環球（外匯）、加密貨幣及預測市場等行情數據，涉及的品類包括股票、指數、期權、期貨、外匯、加密貨幣等，具體支持的品種見下表。

獲取行情數據需要相關權限，如需了解行情權限的獲取方式以及限制規則，請[點擊這裡](/zh-hk/api/overview/api-authority)。

<table>
  <tr><th>市場</th><th>品種</th><th>牛牛用戶</th></tr>
  <tr><td rowspan="5">香港市場</td><td>股票、ETFs、窩輪、牛熊、界內證</td><td align="center">✓</td></tr>
  <tr><td>期權</td><td align="center">✓</td></tr>
  <tr><td>期貨</td><td align="center">✓</td></tr>
  <tr><td>指數</td><td align="center">✓</td></tr>
  <tr><td>板塊</td><td align="center">✓</td></tr>
  <tr><td rowspan="6">美國市場</td><td>股票、ETFs</td><td align="center">✓</td></tr>
  <tr><td>OTC 股票</td><td align="center">✗</td></tr>
  <tr><td>期權</td><td align="center">✓</td></tr>
  <tr><td>期貨</td><td align="center">✓</td></tr>
  <tr><td>指數</td><td align="center">✓</td></tr>
  <tr><td>板塊</td><td align="center">✓</td></tr>
  <tr><td rowspan="3">A 股市場</td><td>股票、ETFs</td><td align="center">✓</td></tr>
  <tr><td>指數</td><td align="center">✓</td></tr>
  <tr><td>板塊</td><td align="center">✓</td></tr>
  <tr><td rowspan="2">新加坡市場</td><td>股票、ETFs、REITs、DLCs、結構性窩輪</td><td align="center">✗</td></tr>
  <tr><td>期貨</td><td align="center">✗</td></tr>
  <tr><td>馬來西亞市場</td><td>股票、ETFs、窩輪、REITs</td><td align="center">✗</td></tr>
  <tr><td rowspan="2">日本市場</td><td>股票、ETFs</td><td align="center">✗</td></tr>
  <tr><td>期貨</td><td align="center">✗</td></tr>
  <tr><td>澳大利亞市場</td><td>股票、ETFs</td><td align="center">✗</td></tr>
  <tr><td>環球市場</td><td>外匯</td><td align="center">✓</td></tr>
  <tr><td>加密貨幣市場</td><td>加密貨幣</td><td align="center">✓</td></tr>
  <tr><td>預測市場</td><td>事件合約</td><td align="center">✓</td></tr>
</table>

### 行情數據獲取方式

- 訂閱並接收實時報價、實時 K 線、實時逐筆、實時擺盤等數據推送
- 拉取最新市場快照，歷史 K 線等

## 交易功能

### 交易能力

支持香港、美國、A 股、新加坡、日本、韓國、馬來西亞、澳大利亞、加拿大等市場的交易能力，涉及的品類包括股票、期權、期貨、槓桿外匯、加密貨幣等。下表「真實交易」按各券商 WebAPI 已勾選的品類填寫。

<div class="trade-matrix">
<table>
<thead>
  <tr><th rowspan="2">市場</th><th rowspan="2">品種</th><th rowspan="2">模擬交易</th><th colspan="7">真實交易</th></tr>
  <tr><th>FUTU HK</th><th>Moomoo US</th><th>Moomoo SG</th><th>Moomoo AU</th><th>Moomoo MY</th><th>Moomoo CA</th><th>Moomoo JP</th></tr>
</thead>
<tbody>
  <tr><td rowspan="3">香港市場</td><td>股票、窩輪、牛熊、界內證</td><td align="center">✓</td><td align="center">✓</td><td align="center">✓</td><td align="center">✓</td><td align="center">✓</td><td align="center">✓</td><td align="center">✗</td><td align="center">✗</td></tr>
  <tr><td>期權<sup>1</sup></td><td align="center">✓</td><td align="center">✓</td><td align="center">✗</td><td align="center">✓</td><td align="center">✗</td><td align="center">✓</td><td align="center">✗</td><td align="center">✗</td></tr>
  <tr><td>期貨</td><td align="center">✓</td><td align="center">✓</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td></tr>
  <tr><td rowspan="4">美國市場</td><td>股票</td><td align="center">✓</td><td align="center">✓</td><td align="center">✓</td><td align="center">✓</td><td align="center">✓</td><td align="center">✓</td><td align="center">✓</td><td align="center">✓</td></tr>
  <tr><td>期權</td><td align="center">✓</td><td align="center">✓</td><td align="center">✓</td><td align="center">✓</td><td align="center">✓</td><td align="center">✓</td><td align="center">✓</td><td align="center">✓</td></tr>
  <tr><td>指數期權</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✓</td><td align="center">✓</td><td align="center">✓</td><td align="center">✓</td></tr>
  <tr><td>期貨</td><td align="center">✓</td><td align="center">✓</td><td align="center">✗</td><td align="center">✓</td><td align="center">✗</td><td align="center">✓</td><td align="center">✗</td><td align="center">✗</td></tr>
  <tr><td rowspan="2">A 股市場</td><td>A 股通股票</td><td align="center">✓</td><td align="center">✓</td><td align="center">✓</td><td align="center">✓</td><td align="center">✗</td><td align="center">✓</td><td align="center">✗</td><td align="center">✗</td></tr>
  <tr><td>非 A 股通股票</td><td align="center">✓</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td></tr>
  <tr><td rowspan="2">新加坡市場</td><td>股票</td><td align="center">✗</td><td align="center">✓</td><td align="center">✗</td><td align="center">✓</td><td align="center">✗</td><td align="center">✓</td><td align="center">✗</td><td align="center">✗</td></tr>
  <tr><td>期貨</td><td align="center">✓</td><td align="center">✓</td><td align="center">✗</td><td align="center">✓</td><td align="center">✗</td><td align="center">✓</td><td align="center">✗</td><td align="center">✗</td></tr>
  <tr><td rowspan="3">日本市場</td><td>股票</td><td align="center">✗</td><td align="center">✓</td><td align="center">✗</td><td align="center">✓</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✓</td></tr>
  <tr><td>期權</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✓</td></tr>
  <tr><td>期貨</td><td align="center">✓</td><td align="center">✓</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td></tr>
  <tr><td>韓國市場</td><td>股票</td><td align="center">✗</td><td align="center">✓</td><td align="center">✗</td><td align="center">✓</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td></tr>
  <tr><td rowspan="2">馬來西亞市場</td><td>股票</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✓</td><td align="center">✗</td><td align="center">✗</td></tr>
  <tr><td>期貨</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✓</td><td align="center">✗</td><td align="center">✗</td></tr>
  <tr><td>澳大利亞市場</td><td>股票</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✓</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td></tr>
  <tr><td>加拿大市場</td><td>股票</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✓</td><td align="center">✗</td></tr>
  <tr><td>環球市場</td><td>槓桿外匯</td><td align="center">✗</td><td align="center">✓</td><td align="center">✗</td><td align="center">✓</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td></tr>
  <tr><td>加密貨幣市場<sup>2</sup></td><td>加密貨幣</td><td align="center">✗</td><td align="center">✓</td><td align="center">✓</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td></tr>
  <tr><td>預測市場</td><td>事件合約</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td><td align="center">✗</td></tr>
</tbody>
</table>
</div>

1. 含指數期權，需使用期貨賬戶交易。
2. 需開通加密貨幣交易權限。

## 接入方式

| 層級 | 適用場景 |
| --- | --- |
| RESTful HTTP | 標準 HTTP 請求，適合所有開發語言 |
| WebSocket | 實時推送行情與交易事件 |

## 下一步

- [快速開始](/zh-hk/api/overview/getting-started) — 瞭解 API Host、認證方式，併發出第一個請求。
- [接口限頻](/zh-hk/api/overview/rate-limit) — 上線前必讀的配額規則。
- [行情 API](/zh-hk/api/quote/overview) — 瀏覽行情接口文檔。
- [交易 API](/zh-hk/api/trading/overview) — 瀏覽交易接口文檔。
- [模擬交易 API](/zh-hk/api/sim-trade/account-list) — 瀏覽模擬交易接口文檔。
- [加密貨幣交易 API](/zh-hk/api/crypto_trading/overview) — 瀏覽加密貨幣交易接口文檔。
