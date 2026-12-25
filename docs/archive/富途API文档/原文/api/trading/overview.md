---
title: 概覽
sidebar_position: 0
---

# 交易 API 概覽

交易接口提供訂單管理、賬戶持倉查詢、成交記錄查詢等功能，覆蓋港股、美股、A 股（滬港通/深港通）、新加坡、日本、韓國、加拿大、馬來西亞、澳大利亞、期貨、外匯、預測市場（事件合約）等市場。

## 接口分類

- **[賬戶持倉](/zh-hk/api/trading/account/get-funds)** — 授權交易賬戶、獲取賬戶資金、持倉列表。
- **[交易](/zh-hk/api/trading/trade/place-order)** — 下單、改單、撤單、二次確認、最大買賣數量。支持限價/市價、止損/觸及、跟蹤止損、TWAP/VWAP/POV/Slicer/PEG/Iceberg 等算法單類型。
- **[訂單](/zh-hk/api/trading/order/get-open-orders)** — 獲取未完成訂單、歷史訂單、訂單詳情。
- **[成交](/zh-hk/api/trading/deal/get-today-deals)** — 獲取當日成交、歷史成交。
- **[資金流水](/zh-hk/api/trading/account/get-cash-logs)** — 按時間範圍、方向、標的分頁查詢資金流水。
- **[組合可交易](/zh-hk/api/trading/trade/get-combo-trading-info)** — 查詢組合期權等標的的可交易資訊。
- **[訂單費用](/zh-hk/api/trading/order/get-order-fees)** — 查詢訂單佣金、稅費等明細。
- **[融資融券](/zh-hk/api/trading/trade/get-margin-ratio)** — 查詢保證金比率和借貸資訊。
- **[交易推送](/zh-hk/api/trading/trade_event_push/overview)** — WebSocket 實時推送：鑑權、訂閱、心跳、數據格式、錯誤碼。

## 賬戶標識

其他交易接口路徑裡的 `acc_id` 取自 [獲取授權交易賬戶](/zh-hk/api/trading/account/get-accounts) 返回的 `account_id_str`。

## 進行我的第一筆交易

下單、改單、撤單需在 OAuth 授權時勾選 `trade:write`（權限說明見 [快速開始 · 權限範圍](/zh-hk/api/overview/getting-started#scopes)）。請求證券交易接口進行交易，屬於真實交易行為，建議首次使用小數量驗證，並按下面順序完成一筆完整交易：

1. **選賬戶**：調用 [獲取授權交易賬戶](/zh-hk/api/trading/account/get-accounts)，把返回的 `account_id_str` 作為後續路徑裡的 `acc_id`。多賬戶時如何選擇，見該頁說明。
2. **確認資金與持倉（可選）**：可用 [獲取賬戶資金](/zh-hk/api/trading/account/get-funds)、[獲取持倉](/zh-hk/api/trading/account/get-positions) 查看購買力和可賣數量；需要估算數量時再調 [查詢最大買賣數量](/zh-hk/api/trading/trade/get-max-qty)。
3. **下單**：調用 [下單](/zh-hk/api/trading/trade/place-order)。成功時取響應中的 `order_id` 參數。若返回需要確認或網頁跳轉，按 [二次確認](/zh-hk/api/trading/trade/order-confirm#如何處理下單和改單結果) 處理後再繼續。
4. **查看結果**：用 [獲取未完成訂單](/zh-hk/api/trading/order/get-open-orders) 核對訂單狀態。需要實時通知時，再接入 [交易推送](/zh-hk/api/trading/trade_event_push/overview)。
5. **改單或撤單（如需）**：按 [改單](/zh-hk/api/trading/trade/modify-order)、[撤單](/zh-hk/api/trading/trade/cancel-order) 傳入訂單返回的 `exchange`，不要從標的代碼自行推斷。

組合期權、融資融券、成交與費用等，見上方接口分類。

### 最小成功示例

先取賬戶，再下一筆美股限價單，最後查未完成訂單（把 `{acc_id}` 換成上一步返回的 `account_id_str`）：

```bash
# 1. 獲取授權交易賬戶
curl -X GET 'https://webapi.futunn.com/api/v1.0/accounts/authorized_trd_accs' \
  -H 'Authorization: Bearer <AccessToken>' | jq

# 2. 限價買入（示例：1 股 US.AAPL，請按您的權限與資金調整）
curl -X POST 'https://webapi.futunn.com/api/v1.0/accounts/{acc_id}/orders' \
  -H 'Content-Type: application/json' \
  -H 'Authorization: Bearer <AccessToken>' \
  -d '{
    "code": "US.AAPL",
    "qty": "1",
    "price": "150.00",
    "side": "BUY",
    "order_type": "LIMIT",
    "time_in_force": "DAY"
  }' | jq

# 3. 查詢未完成訂單
curl -X GET 'https://webapi.futunn.com/api/v1.0/accounts/{acc_id}/orders?trd_market=US' \
  -H 'Authorization: Bearer <AccessToken>' | jq
```

若第 2 步返回 `need_order_confirm` 或 `jump_url`，先按 [二次確認](/zh-hk/api/trading/trade/order-confirm#如何處理下單和改單結果) 處理，再執行第 3 步。

想直接獲取 Python / JavaScript / Go 版本的完整示例並在線調試？打開 [API 參考](/zh-hk/api-reference)，找到對應接口點擊 Test Request 即可。

## 交易推送與 REST

| 方式 | 適合做什麼 | 注意 |
| --- | --- | --- |
| [交易推送](/zh-hk/api/trading/trade_event_push/overview) | 實時感知下單、改撤、成交等狀態變化 | 斷線期間事件不補發；到達順序不保證嚴格一致 |
| REST 查單 / 查成交 | 核對當前訂單與成交、補齊斷線期間的數據 | 用 [未完成訂單](/zh-hk/api/trading/order/get-open-orders)、[歷史訂單](/zh-hk/api/trading/order/get-history-orders)、[當日成交](/zh-hk/api/trading/deal/get-today-deals) 等 |

建議：在線時用推送驅動界面或策略反應；需要確認最終狀態時，以 REST 查詢結果為準。重連後先查一次未完成訂單或近期成交，再繼續接收推送。

## 參考

- [命名詞典](/zh-hk/api/trading/naming-dictionary) — 枚舉值對照表，包含所有交易接口使用的枚舉定義。
- [獲取授權交易賬戶](/zh-hk/api/trading/account/get-accounts) — 如何選擇 `acc_id` 與日本 `sub_acc_id`。
- [API 參考 · 在線調試](/zh-hk/api-reference) — 交互式接口參考：查看 Python / JavaScript / Go 示例，登錄後可直接發送 Test Request 在線調試全部交易接口。
