---
title: 分頁約定
sidebar_position: 1
---

# 分頁約定

行情接口使用以下分頁方式。部分接口把遊標放在 data 內，取值位置見下表。

| 類型 | 請求 | 繼續翻頁 | 停止條件 |
| --- | --- | --- | --- |
| 遊標分頁接口，例如板塊成分股、市場篩選 | `next_key` + `limit` | 原樣回傳 `pagination.next_key` | `pagination.has_more=false` |
| 列表接口，例如 ARK、產業鏈、可組合事件 | `page_flag` + `page_size` | 原樣回傳 `pagination.page_flag` | `pagination.completed=true` |
| [歷史 K 線](./basic-data/history-kline)（按數量） | 省略 `start`，傳 `end`，`num` 可選 | 用 `page_token`（可省略 `end`）或 `next_time` 獲取更早一頁 | `pagination.has_more=false` |
| [歷史 K 線](./basic-data/history-kline)（按區間） | 傳 `start` 和 `end` | 保留原 `start` 和 `end`，用 `page_token` 或 `next_time` 獲取更晚一頁 | `pagination.has_more=false` |
| [分紅派息](./fundamentals/dividends) | 可按派息日設置 `min_payable_date`（含）和 `max_payable_date`（不含） | 無遊標；達到 100 條時 `pagination.has_more=null`，請拆分日期區間 | `pagination.limit_reached=false` |
| [歷史 K 線額度](./basic-data/quota-history-kline) | `offset` + `limit` | 將 `offset` 遞增 `limit` | `pagination.has_more=false` |
| [ETF 篩選](./etf/etf-screen) | `offset` + `limit` | 將 `offset` 遞增 `limit` | `pagination.completed=true`（或末頁省略為 `{}`） |
| 按日期區間查詢，例如歷史資金流向 | 接口指定的日期範圍 | 按接口約定調整日期範圍 | 以該接口返回的停止信號為準 |
| [K 線足跡圖](./basic-data/footprint) | `end_time` | 將 `data.next_end_time` 作為 `end_time`，單位為 Unix 秒 | `data.has_more=false` |
| [API 目錄](./basic-data/api-directory) | `page` + `page_size` | 頁碼 `page` 加 1，保留篩選條件 | `pagination.has_next=false` |
| [板塊成分股指標](./screening-and-ranks/plate-indicator) | `page_flag` + `page_size` | 原樣回傳 `data.page_flag` | `data.completed=true` |

首頁遊標一般省略或傳空字符串；每頁數量的默認值和上限因接口而異。遊標按接口原有類型和取值回傳，不要僅憑一頁條數不足或為空就判斷結束。總數僅在部分接口中返回。

歷史 K 線續頁優先將 `pagination.next_page_token` 作為 `page_token`，未下發令牌時將 `data.next_time` 作為 `next_time`。區間續頁須保持原 `end` 不變。歷史 K 線令牌有效期 15 分鐘，綁定當前用戶和有效查詢參數；續頁時保持 `symbol`、`start`、`ktype`、`autype`、`num`、`extended_time`、`pred_side` 不變。單個令牌最多重放 5 次（超出返回 `-11 rate_limited`），且僅豁免針對歷史 K 線首請求生效的限頻規則。詳情見[歷史 K 線](./basic-data/history-kline)。

可在[歷史 K 線額度](./basic-data/quota-history-kline)查詢已佔用的標的和釋放時間。
