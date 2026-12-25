---
title: 加密貨幣交易相關
sidebar_position: 5
---

# 加密貨幣交易相關

## Q1: 用加密貨幣賬戶的 `acc_id` 調用證券持倉接口，為什麼返回 500？

證券持倉接口 `GET /api/v1.0/accounts/{acc_id}/positions` 只用於證券交易賬戶。把加密貨幣賬戶的 `acc_id` 傳入這個接口，會返回 500。

先調用[獲取授權交易賬戶](/zh-hk/api/trading/account/get-accounts)，查看該賬戶的 `enable_market`。包含 `7` 的是加密貨幣賬戶，見[命名詞典 · enable_market](/zh-hk/api/trading/naming-dictionary#enable-market)。

加密貨幣賬戶請改用加密貨幣交易接口。查詢現金餘額和數字資產持倉，調用[賬戶總餘額](/zh-hk/api/crypto_trading/account/total-balance)：`GET /api/v1/crypto/accounts/{acc_id}/total-balance`。下單、查訂單和成交也使用[加密貨幣交易 API](/zh-hk/api/crypto_trading/overview)，不要調用證券交易的持倉、資金或訂單接口。

路徑裡的 `acc_id` 按十進制字符串傳入。在 JavaScript 中不要先把 `account_id` 轉成 Number。
