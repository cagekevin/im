---
title: 行情權限與額度
sidebar_position: 15
---
# 行情權限與額度

## 行情數據

行情數據的限制主要體現在以下幾方面：

- 行情權限 —— 獲取相關行情數據的權限
- 訂閱額度 —— 同時訂閱的實時行情的數量
- 歷史 K 線額度 —— 每 7 天最多可拉取多少個標的的歷史 K 線

### 行情權限

通過 Futu API 獲取行情數據，需要相應的行情權限，Futu API 的行情權限跟 APP 的行情權限不完全一樣，不同的權限等級對應不同的時延、擺盤檔數以及接口使用權限。

部分品種行情，需要購買行情卡後方可獲取，具體獲取方式見下表。

<table>
  <tr><th>市場</th><th>標的類別</th><th>獲取方式</th></tr>
  <tr>
    <td rowspan="5">香港市場</td>
    <td>證券類產品（含股票、ETFs、窩輪、牛熊、界內證）</td>
    <td rowspan="3">• 境內認證客戶：免費獲取 LV2 行情。如需獲得 SF 權限，請購買 <a href="https://qtcard.futunn.com/intro/sf?type=10&is_support_buy=1&clientlang=0">港股高級全盤行情</a><br>• 國際客戶：免費獲取 LV1 行情。如需獲得 LV2 權限，請購買 <a href="https://qtcard.futunn.com/intro/hklv2?type=1&is_support_buy=1&clientlang=0">港股 LV2 高級行情</a>。如需獲得 SF 權限，請購買 <a href="https://qtcard.futunn.com/intro/sf?type=10&is_support_buy=1&clientlang=0">港股高級全盤行情</a></td>
  </tr>
  <tr><td>指數</td></tr>
  <tr><td>板塊</td></tr>
  <tr>
    <td>期權</td>
    <td rowspan="2">• 境內認證客戶：推廣期免費獲取 LV2 行情<br>• 國際客戶：免費獲取 LV1 行情，如需獲得 LV2 權限，請購買 <a href="https://qtcard.futunn.com/intro/hk-derivativeslv2?type=8&clientlang=0&is_support_buy=1">港股期權期貨 LV2 高級行情</a></td>
  </tr>
  <tr><td>期貨</td></tr>
  <tr>
    <td rowspan="6">美國市場</td>
    <td>證券類產品（含紐交所、美交所、納斯達克上市的股票、ETFs）</td>
    <td rowspan="2">• 推廣期<b>免費獲取</b> LV3 行情（Nasdaq Baisc + Nasdaq TotalView + NYSE Arcabook）<br>• NYSE Arcabook 深度擺盤獲取需先完成 <a href="https://qtcard.futunn.com/question/us?lang=zh-cn">非專業用戶評估問卷</a></td>
  </tr>
  <tr><td>板塊</td></tr>
  <tr><td>OTC 股票</td><td>暫不支持獲取</td></tr>
  <tr>
    <td>期權（含普通股票期權、指數期權）</td>
    <td>• 達到門檻（總資產大於 20000 港元）的客戶：免費獲得 LV1 權限。<br>• 未達到門檻的客戶：請購買 <a href="https://qtcardfthk.futufin.com/intro/api-usoption-realtime?type=16&is_support_buy=1&clientlang=0">OPRA 期權 LV1 實時行情</a> 獲得 LV1 權限。</td>
  </tr>
  <tr>
    <td>期貨</td>
    <td>• 已開通期貨賬戶：<br>如需獲取 CME Group 行情（包含 CME、CBOT、NYMEX、COMEX 行情），請購買 <a href="https://qtcardfthk.futufin.com/intro/cme?type=30&clientlang=0&is_support_buy=1">CME Group 期貨 LV2</a><br>如需獲取 CME 行情，請購買 <a href="https://qtcardfthk.futufin.com/intro/cme?type=31&clientlang=0&is_support_buy=1">CME 期貨 LV2</a><br>如需獲取 CBOT 行情，請購買 <a href="https://qtcardfthk.futufin.com/intro/cme?type=32&clientlang=0&is_support_buy=1">CBOT 期貨 LV2</a><br>如需獲取 NYMEX 行情，請購買 <a href="https://qtcardfthk.futufin.com/intro/cme?type=33&clientlang=0&is_support_buy=1">NYMEX 期貨 LV2</a><br>如需獲取 COMEX 行情，請購買 <a href="https://qtcardfthk.futufin.com/intro/cme?type=34&clientlang=0&is_support_buy=1">COMEX 期貨 LV2</a><br><br>• 未開通期貨賬戶：不支持獲取</td>
  </tr>
  <tr><td>指數</td><td>• 推廣期<b>免費獲取</b>實時行情（隨美股實時行情權限一併提供）</td></tr>
  <tr>
    <td rowspan="3">A 股市場</td>
    <td>證券類產品（含股票、ETFs）</td>
    <td rowspan="3">• 境內認證客戶：免費獲取 LV1 行情<br>• 國際客戶：暫不支持</td>
  </tr>
  <tr><td>指數</td></tr>
  <tr><td>板塊</td></tr>
  <tr><td rowspan="2">新加坡市場</td><td>證券類產品（含股票、ETFs、REITs）</td><td>暫不支持獲取</td></tr>
  <tr><td>期貨</td><td>暫不支持獲取</td></tr>
  <tr><td>馬來西亞市場</td><td>證券類產品（含股票、ETFs、窩輪、REITs）</td><td>暫不支持獲取</td></tr>
  <tr><td rowspan="2">日本市場</td><td>證券類產品（含股票、ETFs）</td><td>暫不支持獲取</td></tr>
  <tr><td>期貨</td><td>暫不支持獲取</td></tr>
  <tr><td>環球市場</td><td>外匯</td><td>免費獲取實時行情，支持獲取主流外匯貨幣對行情（具備任一市場 OpenAPI 實時行情權限即可獲取）</td></tr>
  <tr><td>加密貨幣市場</td><td>加密貨幣</td><td>推廣期內免費獲取，支持獲取主流幣種及現貨幣對行情</td></tr>
  <tr><td>預測市場</td><td>事件合約</td><td>暫不支持獲取</td></tr>
</table>

> **提示**
>
> 平台對 API 行情產品的訂閱方式、授權範圍及收費標準保留調整權利。如有變更，以屆時公告及產品頁面展示為準。請您關注公告並及時完成訂閱。

### 訂閱額度 & 歷史 K 線額度

訂閱額度和歷史 K 線額度限制如下：

| 用戶類型 | 訂閱額度 | 歷史 K 線額度 | 期權訂閱額度 | 期權歷史 K 線額度 |
| :--- | :---: | :---: | :---: | :---: |
| 總資產小於 1 萬 HKD（含未開戶） | 100 | 100 | 20 | 20 |
| 總資產達 1 萬 HKD | 300 | 300 | 60 | 60 |
| 以下三條滿足任意一條即可：<br>1. 總資產達 50 萬 HKD；<br>2. 月交易筆數 > 200；<br>3. 月交易額 > 200 萬 HKD | 1000 | 1000 | 200 | 200 |
| 以下三條滿足任意一條即可：<br>1. 總資產達 500 萬 HKD；<br>2. 月交易筆數 > 2000；<br>3. 月交易額 > 2000 萬 HKD | 2000 | 2000 | 400 | 400 |

**1、總資產**<br>
總資產，是指您在富途證券的所有資產，包括：港、美、A 股證券賬戶，期貨賬戶，基金資產，債券資產及加密貨幣資產，按照即時匯率換算成以港元為單位。

**2、月交易筆數**<br>
月交易筆數，會綜合您在富途證券的綜合賬戶，在當前自然月與上一自然月的交易情況，取您上個自然月的成交筆數與當前自然月的成交筆數的較大值進行計算，即：<br>
**max (上個自然月的成交筆數，當前自然月的成交筆數)。**

**3、月交易額**<br>
月交易額，會綜合您在富途證券的綜合賬戶，在當前自然月與上一自然月的交易情況，取您上個自然月的成交總金額與當前自然月的成交總金額的較大值進行計算，即：<br>
**max（上個自然月的成交總金額，當前自然月的成交總金額）**<br>
按照即期匯率換算成以港幣為單位。其中，期貨交易額的計算，需要乘以相應的調整係數（默認取 0.1），期貨交易額計算公式如下：<br>
**期貨交易額=∑（單筆成交數 \* 成交價 \* 合約乘數 \* 匯率 \* 調整係數）**

**4、訂閱額度**<br>
訂閱額度，適用於 [訂閱](/zh-hk/api/quote/push/subscribe) 接口。每隻股票訂閱一個類型即佔用 1 個訂閱額度，取消訂閱會釋放已佔用的額度。<br>
舉例：<br>
假設您的訂閱額度是 100。當您同時訂閱了 HK.00700 的實時擺盤、US.AAPL 的實時逐筆、SH.600519 的實時報價時，此時訂閱額度會佔用 3 個，剩餘的訂閱額度為 97。這時，如果您取消了 HK.00700 的實時擺盤訂閱，您的訂閱額度佔用將變成 2 個，剩餘訂閱額度會變成 98。

**5、期權額度**<br>
期權訂閱額度：適用於所有 [訂閱](/zh-hk/api/quote/push/subscribe) 接口。每條期權鏈（同一到期日多隻期權，包含組合期權）訂閱一個類型即佔用 1 個期權訂閱額度，取消訂閱會釋放佔用的額度。

期權額度與其他品類額度獨立，不共用。

> **提示**
>
> - 訂閱額度為系統自動分配，不需要手動申請。
> - 新入金的賬戶，額度等級會在 2 小時內自動生效。
> - 在途資產（參與港股新股認購、供股可能會產生在途資產）不會用於額度計算。

## 交易功能

- 進行指定市場的交易時，需要先確認是否已開通該市場的交易業務賬戶。
- 進行加密貨幣交易前，請確認已開通加密貨幣市場的交易權限，以及向加密貨幣賬戶中調撥或添加資金。
