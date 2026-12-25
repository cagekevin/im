---
title: LLMs
sidebar_position: 30
---

# LLMs

我們提供了一些用於 LLM（大型語言模型）的組件，您可以輕鬆訪問和分析金融數據、實時市場數據，甚至可以讓 AI 提交訂單。

是的，您可以通過富途 OpenAPI 使用我們的 LLM 組件，今天就開始吧！

<video src="https://static.futunn.com/upload/000/FUTU%20MCP%E6%BC%94%E7%A4%BATCN_%E7%B2%BE%E5%89%AA-749e0e63ede9b03c6b6651e70714ec0a.mp4" width="680" controls>
瀏覽器不支持視頻播放，請直接訪問鏈接觀看：<a href="https://static.futunn.com/upload/000/FUTU%20MCP%E6%BC%94%E7%A4%BATCN_%E7%B2%BE%E5%89%AA-749e0e63ede9b03c6b6651e70714ec0a.mp4">查看視頻</a>
</video>


## LLMs 文本

OpenAPI 文檔遵循 [LLMs 文本](https://llmstxt.org/) 規範，提供 `llms.txt` 以及每個文檔的 Markdown 文件。基於 LLMs 文本，您可以為 AI 提供富途 OpenAPI 完整的文檔字典作為 AI 輔助生成開發的參考信息，這樣 AI 能生成出來的代碼可以更準確。

[https://open.futunn.com/llms.txt](https://open.futunn.com/llms.txt)

我們的每個文檔也都提供 Markdown 格式，當您訪問它們時，只需在 URL 後添加 `.md` 後綴。

這個能力適合 LLM 抓取、RAG 建索引、以及工具化讀取頁面內容，並且能保持頁面結構清晰。

例如：

```
https://open.futunn.com/zh-hk/api/overview/getting-started.md
https://open.futunn.com/zh-hk/api/quote/realtime/market-snapshot.md
```


## 演示

### Cursor 內使用

打開 Cursor，打開命令面板（Command + Shift + P）搜索並選擇 **Add New Custom Docs**，並在出來的對話框中輸入富途 OpenAPI 的 LLMs Text 地址：

```
https://webapi.futunn.com/llms.txt
```

添加成功後，Cursor Settings 裡面會出現該文檔源。

接下來您可以在 AI 的會話中，@Add Context 的 docs 菜單下選擇剛才添加的 Docs，這樣接下來與 AI 的會話中，AI 將會使用這些文檔作為上下文。

### 快速構建您的第一個網格量化策略程序

您可以借助 AI 大模型快速構建一個量化交易程序，我們提供了一個簡單示例供您參考。如果您本地已經安裝 python 開發環境，可以參考示例開始構建。

<video src="https://static.futunn.com/upload/000/%E7%BD%91%E6%A0%BC%E7%AD%96%E7%95%A5%E9%87%8F%E5%8C%96%E7%A8%8B%E5%BA%8Fcn-6b8395419192c9c2f0f9a1a5ce5f4ba2.mp4?_=1794279263822" width="680" controls>
瀏覽器不支持視頻播放，請直接訪問鏈接觀看：<a href="https://static.futunn.com/upload/000/%E7%BD%91%E6%A0%BC%E7%AD%96%E7%95%A5%E9%87%8F%E5%8C%96%E7%A8%8B%E5%BA%8Fcn-6b8395419192c9c2f0f9a1a5ce5f4ba2.mp4?_=1794279263822">查看視頻</a>
</video>

這是演示視頻中所用到的提示詞。請注意，視頻中演示的網格量化程序在內部環境執行；提示詞僅供您參考。實際運行效果和大模型有關。

```
請根據WebAPI官網LLMs章節提供的https://open.futunn.com/llms.txt,基於此RestfulAPI給我從零搭建一個簡易的網格策略量化交易python程序,下面是程序要求
1.只多百分比網格策略,採用到價觸發買入模式。選用標的HK.00700,間距0.5%,上下各5檔,每檔1手,基準價使用當前最新價;
2.需要完成鑑權、行情訂閱、交易推送、下單撤單查單,使用實盤接口交易;
3.可交易該市場的授權賬戶唯一則直接用,多個則選一個並打印依據
4.啟動首屏打印網格策略信息,輸出必要運行日誌、定期打印程序狀態、使用說明與程序簡介;
5.程序的工作目錄在桌面grid-strategy-app文件夾中，密鑰信息也在裡面,不要洩漏。
```
::: warning 安全提示
1. App Key 私鑰只應保存在您自己的安全環境中，請勿上傳到平臺、提交到代碼倉庫，或以明文形式寫入日誌和配置文件。
2. 建議您先在模擬環境驗證，或僅打印日誌、結合回測充分驗證後再進行實盤交易；實盤交易風險自負。
:::
