---
title: 交易相關
sidebar_position: 2
---

# 交易相關

## Q1: 授權賬戶列表和行情都成功，資金、持倉、訂單卻返回 `485210003`？ {#account-permission}

`485210003` 表示權限校驗未通過。請一起看響應中的 `errmsg`，不要只憑錯誤碼重新授權。

| `errmsg` | 如何排查 |
| --- | --- |
| `No permission to use the read interface` | 檢查是否已授予 `trade:read`。查詢資金、持倉和訂單不需要 `trade:write`。 |
| `No permission to access this account` | 用同一憑證[獲取授權交易賬戶](/zh-hk/api/trading/account/get-accounts)，核對 `acc_id` 與[目標業務賬戶的 `account_id_str`](#account-id) 是否逐位一致。若漏選目標賬戶，使用 OAuth 時請重新授權並選中該賬戶；使用 AppKey 時請核對該密鑰的授權賬戶。 |
| `Unauthorized access` | 核對登錄賬號、賬戶是否存在及當前是否可用。不要使用其他賬號的賬戶 ID。 |
| `No permission to use the transaction interface` | 先確認是否誤調了交易寫接口。只有確實要下單、改單或撤單等操作時，才檢查 `trade:write`。 |

如果權限和賬戶 ID 都正確，仍然報錯，請保留請求時間、接口名、錯誤碼、錯誤信息及 `trace_id`（如有），聯繫客戶支持。不要提供完整賬號或憑證。

## Q2: 交易接口裡的 `acc_id` 填什麼？為什麼複製賬戶 ID 後提示 `accountId error`？ {#account-id}

實盤請使用[獲取授權交易賬戶](/zh-hk/api/trading/account/get-accounts)返回的 **`account_id_str`**，按原樣傳入。不要填綜合賬戶卡號 `univs_account_card_number` 或業務賬戶卡號 `account_card_number`。

- **有多個賬戶**：根據 `security_firm` 選擇券商，按 `enable_market` 確認市場，再用 `acc_type` 區分現金或保證金賬戶。不要默認使用列表第一項。
- **長數字末尾變了**：數字字段 `account_id` 可能超過 JavaScript 的安全整數範圍。先轉成 `Number` 再轉回字符串無法恢復丟失的數字。請重新獲取列表，直接讀取 `account_id_str`，不要猜測或補齊末尾數字。
- **使用模擬盤**：從[模擬賬戶列表](#paper-account)獲取字符串 `account_id`，不要使用實盤 ID。

## Q3: 只想用模擬盤，為什麼在實盤賬戶列表裏找不到？怎麼避免誤用實盤？ {#paper-account}

兩類賬戶分開查詢。先授予 `trade:read`，調用[模擬賬戶列表](/zh-hk/api/sim-trade/account-list)。按 `account_title` 和 `account_type` 選賬戶，`1` 表示個人訓練賬戶，`2` 表示比賽賬戶。

- 用同一條記錄的 `account_id` 查[模擬資金](/zh-hk/api/sim-trade/cash-info)。查[持倉](/zh-hk/api/sim-trade/position-list)或[今日訂單](/zh-hk/api/sim-trade/order-list)時，`market` 取這條記錄的 `market_id`。例如美股融資融券模擬賬戶使用 `100`，不要改成訂單裏的品種市場編號。
- 如果列表為空或沒有目標賬戶，先核對 App 中的登錄賬號和模擬賬戶。找不到匹配項時停止操作，不要自動改用實盤賬戶。
- 只做查詢時，不授予 `trade:write`。模擬下單和實盤下單都需要 `trade:write`，僅憑這個權限無法判斷憑證是否只能用於模擬盤。請核對授權範圍，避免授權不需要的實盤賬戶。
- 如果 AI 客戶端支持工具管理，只啓用需要的模擬交易工具。使用 CLI 時只用 [`futu sim` 命令](/zh-hk/cli/sim)，顯式指定目標賬戶。**提示詞和客戶端工具設置不能代替服務端權限控制。** 若無法確認實盤訪問範圍，請先不要讓 AI 下單。

## Q4: AI 提交模擬訂單後超時，沒拿到訂單號，可以再下一次嗎？

先不要重試。[模擬下單](/zh-hk/api/sim-trade/input-order)重複提交可能產生多筆訂單。請先暫停自動重試，用原模擬賬戶查詢[今日訂單](/zh-hk/api/sim-trade/order-list)，按提交時間、標的、方向、價格和數量核對。跨交易日請查[歷史訂單](/zh-hk/api/sim-trade/history-order-list)。

找到訂單後，看 `status` 和 `cum_qty` 確認狀態及已成交數量。未成交的掛單不會增加持倉，所以不能僅憑持倉沒變就再次下單。如果仍無法確認，請先在 App 的模擬盤核對委託記錄。

## Q5: 模擬盤和實盤是同一套下單接口嗎？

不是。兩套接口的路徑、字段和響應體都不同，模擬盤代碼不能直接改域名後用於實盤。

| | 模擬盤 | 實盤 |
| --- | --- | --- |
| 路徑 | `POST /api/v1.0/sim-trade/{acc_id}/orders` | `POST /api/v1.0/accounts/{acc_id}/orders` |
| 標的 | `symbol`，另傳整數 `market` | `code`，如 `US.AAPL` |
| 方向 / 類型 | 數字：`order_side`、`order_type` | 字符串：`side`、`order_type` |
| 成功判斷 | `ret_code == 0` | `s == "ok"` |
| 成功訂單號 | `data.order_id` | `d.order_id` |
| 錯誤信息 | `ret_code`、`ret_msg` | `errcode`、`errmsg`，還需檢查 `need_order_confirm` 和 `jump_url` |

實盤下單成功時可能沒有 `errcode`，不要把 `errcode == 0` 作為成功的必要條件。已受理不等於已成交。

模擬賬戶見 [賬戶列表](/zh-hk/api/sim-trade/account-list)，模擬下單見 [下單](/zh-hk/api/sim-trade/input-order)。實盤步驟見 [交易概覽](/zh-hk/api/trading/overview)。

## Q6: 下單返回 `s` 為 `error`，是不是下單失敗了？

不一定。請看響應體，不要只看 HTTP 狀態碼。

- `s` 為 `ok`：已受理，訂單號在 `d.order_id`。
- `s` 為 `error` 且 `need_order_confirm` 為 `true`：訂單尚未提交完成，不是最終失敗。用響應頂層的 `confirm_id` 調用二次確認，不要因此再次下單。
- 返回 `jump_url`：請在瀏覽器打開該鏈接繼續。
- 返回 `code: -12006` 和 `trace_id`，沒有 `s` 字段：這是[鑑權失敗](./common#auth-failed)，不是業務拒單。

見 [下單](/zh-hk/api/trading/trade/place-order) 與 [二次確認](/zh-hk/api/trading/trade/order-confirm)。

## Q7: 改單、撤單的 `exchange` 能不能從代碼前綴推斷？

不能。請使用訂單返回的 `exchange`。例如港股代碼 `HK.00700` 對應的交易所通常是 `SEHK`，不能把代碼前綴 `HK` 當作 `exchange`。
