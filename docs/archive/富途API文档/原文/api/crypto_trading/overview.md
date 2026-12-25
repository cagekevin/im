---
title: 概覽
sidebar_position: 0
---

# 加密貨幣交易 API 概覽

加密貨幣交易接口提供訂單管理、賬戶持倉查詢、成交記錄查詢等功能，覆蓋加密貨幣市場。

## 接口分類

- **[賬戶持倉](/zh-hk/api/crypto_trading/account/total-balance)** — 授權交易賬戶、賬戶總餘額。
- **[交易](/zh-hk/api/crypto_trading/trade/place-order)** — 下單、改單、撤單、查詢最大買賣數量。
- **[訂單](/zh-hk/api/crypto_trading/order/get-active-orders)** — 獲取未完成訂單、獲取歷史訂單、獲取訂單詳情。
- **[成交](/zh-hk/api/crypto_trading/deal/get-fills)** — 獲取成交明細、獲取歷史成交。
- **[交易推送](/zh-hk/api/crypto_trading/trade_event_push/overview)** — WebSocket 實時推送：鑑權、訂閱、場景處理、數據格式、錯誤碼。

## 賬戶標識

所有加密貨幣交易接口使用 `acc_id`（uint64）標識賬戶，通過路徑參數傳遞。可通過[獲取授權交易賬戶](/zh-hk/api/trading/account/get-accounts)接口獲取，加密貨幣賬戶的 `enable_market` 值為 `7`。

## 參考

- [命名詞典](/zh-hk/api/crypto_trading/naming-dictionary) — 枚舉值對照表，包含所有加密貨幣交易接口使用的枚舉定義。
