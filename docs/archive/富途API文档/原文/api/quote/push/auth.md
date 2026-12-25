---
title: 登錄鑑權
sidebar_position: 2
---

# 登錄鑑權

WebSocket 行情推送連接建立後，需要先發送登錄鑑權幀。鑑權成功前不要發送訂閱請求；鑑權失敗、連接關閉或超時未返回鑑權結果時，應關閉當前連接，修正憑證後重新連接並重新鑑權。

## 前置條件

開始前請確認已經完成以下準備：

1. 已根據 [快速開始](../../overview/getting-started) 獲取可用的訪問憑證。
2. 已連接 WebSocket Quote 地址：

```text
wss://webapi-quote.futunn.com/ws
```

3. 當前賬號已具備對應市場、品類和行情檔位權限。權限會影響可訂閱的數據類型、買賣盤深度和實際推送內容。

## 鑑權方式

WebSocket 行情推送支持兩類接入方式：

| 方式 | 推薦程度 | 適用場景 | 說明 |
| --- | --- | --- | --- |
| OAuth 2.1 + PKCE | 推薦 | 第三方應用、桌面應用、移動端應用、Web 應用等需要用戶授權的場景 | 使用 `access_token` 作為 Bearer Token 完成 WebSocket 登錄鑑權。 |
| API Key | 兼容 | 開發者自有服務端系統、定時任務、自有工具等由開發者自行管理密鑰的場景 | 使用 AppKey、時間戳、隨機串和簽名完成 WebSocket 登錄鑑權。 |

::: tip 推薦使用 OAuth

OAuth 方式無需在客戶端保存 API 私鑰，也無需為每次接入手工管理簽名材料。除非已有服務端 API Key 接入或有明確兼容需求，建議優先使用 OAuth 2.1 + PKCE。

:::

## 鑑權幀格式

連接建立後，客戶端應將鑑權幀作為首個業務消息發送：

| 字段 | 類型 | 必填 | 說明 |
| --- | --- | --- | --- |
| `id` | string | 否 | 客戶端請求 ID；傳入時服務端會在鑑權或通道錯誤響應中回傳。 |
| `action` | string | 是 | 固定為 `auth`。 |
| `data.auth_type` | string | 是 | 鑑權類型。OAuth 使用 `oauth2`，API Key 使用 `appkey`。 |
| `data.authorization` | string | 是 | OAuth 場景傳 `Bearer {access_token}`；API Key 場景傳簽名結果。 |

### OAuth 鑑權示例

先按 [快速開始：OAuth 2.1 + PKCE](../../overview/getting-started) 獲取 `access_token`，再在 WebSocket 連接打開後發送以下 JSON：

```json
{
  "action": "auth",
  "data": {
    "auth_type": "oauth2",
    "authorization": "Bearer {access_token}"
  }
}
```

說明：

- `authorization` 必須包含 `Bearer ` 前綴。
- `access_token` 過期或無效時，鑑權會失敗。請使用 `refresh_token` 刷新後重新建立 WebSocket 連接並重新鑑權。
- 請確認用戶授權範圍覆蓋行情讀取能力；權限不足時，後續訂閱可能失敗或無法收到對應類型的數據。

::: warning Token 安全

不要把 `access_token`、`refresh_token` 寫入前端可公開訪問的靜態配置、日誌或錯誤上報。服務端應用應使用安全存儲；桌面或移動端應用應使用系統密鑰鏈、加密存儲等機制。

:::

### API Key 鑑權示例

API Key 方式適合服務端持有私鑰的場景。請先按 [快速開始：傳統 API Key](../../overview/getting-started) 創建 AppKey、上傳公鑰並安全保存私鑰。

WebSocket 鑑權幀的高層結構如下：

```json
{
  "action": "auth",
  "data": {
    "auth_type": "appkey",
    "credential_id": "{app_key}",
    "authorization": "{signature_base64}",
    "timestamp_ms": 1782357937000,
    "nonce": "{nonce}"
  }
}
```

字段說明：

| 字段 | 類型 | 必填 | 說明 |
| --- | --- | --- | --- |
| `credential_id` | string | 是 | AppKey ID。 |
| `authorization` | string | 是 | 使用 AppKey 私鑰生成的簽名結果，通常為 Base64 編碼後的簽名字符串。 |
| `timestamp_ms` | integer | 是 | 客戶端當前毫秒時間戳。 |
| `nonce` | string | 是 | 客戶端隨機字符串，用於防重放。 |

::: warning API Key 簽名規則

WebSocket API Key 鑑權與 REST API Key 調用使用同一套 AppKey / 公鑰 / 私鑰身份體系，但簽名原文格式與 REST 不同。

WebSocket 鑑權簽名原文格式（字段間用 `\n` 分隔）：

```text
{timestamp_ms}\n{nonce}\nWEBSOCKET\nws/auth
```

不要直接複用 REST 請求的簽名原文。

:::

::: warning 私鑰安全

API Key 私鑰只應保存在開發者自己的安全服務端或受控運行環境中。不要把私鑰下發到瀏覽器、移動端安裝包、客戶端配置文件或代碼倉庫。

:::

## 鑑權結果處理

客戶端發送鑑權幀後，應等待服務端返回鑑權結果，再繼續發送訂閱請求。

建議按以下方式處理：

| 場景 | 處理建議 |
| --- | --- |
| 鑑權成功 | 記錄連接進入已鑑權狀態，然後發送訂閱請求。訂閱格式見 [訂閱與反訂閱](./subscribe)。 |
| 返回錯誤 | 不要繼續訂閱。根據錯誤信息檢查 Token、AppKey、簽名、時間戳、權限等配置。 |
| 服務端關閉連接 | 視為當前連接不可用。修正憑證或等待退避時間後重新連接、重新鑑權。 |
| 等待超時 | 主動關閉連接並重試。避免在未知鑑權狀態下發送訂閱請求。 |

### 鑑權成功響應

鑑權成功時，服務端返回以下 JSON：

```json
{
  "id": "req-001",
  "session_id": "123456789",
  "server_time": 1782357937000000
}
```

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `id` | string | Echo 請求 ID，請求未傳時省略。 |
| `session_id` | string | 服務端分配的會話 ID。 |
| `server_time` | integer | 服務器時間，微秒級時間戳。 |

鑑權成功後，可在當前連接上按[訂閱與反訂閱](./subscribe)發起行情訂閱。

## 通道刷新

鑑權成功後，可在已建立的連接上發送刷新幀以更新會話票據。刷新成功後，已有訂閱不中斷，繼續正常推送。

::: warning 刷新頻率要求

客戶端應**至少每 10 分鐘發送一次刷新幀**。若超過 10 分鐘未主動刷新，服務端將主動斷開連接。建議以** 5 分鐘**為週期定時發送刷新幀，預留容錯次數。

:::

### OAuth 刷新

使用 `refresh_token` 在後臺換取新的 `access_token` 後，發送以下刷新幀：

```json
{
  "action": "refresh",
  "data": {
    "authorization": "Bearer {new_access_token}"
  }
}
```

說明：

- 建議在 Token 過期前主動刷新，避免因 Token 失效導致會話中斷。
- `authorization` 必須包含 `Bearer ` 前綴。
- 刷新幀同樣支持可選頂層 `id`（回傳請求 ID）及 `data.auth_type`（OAuth 傳 `oauth2`，API Key 傳 `appkey`）。

### API Key 刷新

```json
{
  "action": "refresh",
  "data": {
    "credential_id": "{app_key}",
    "authorization": "{new_signature_base64}",
    "timestamp_ms": 1782357938000,
    "nonce": "{new_nonce}"
  }
}
```

說明：

- `timestamp_ms` 和 `nonce` 必須使用與上次鑑權不同的新值，不能重複使用。
- 簽名原文格式與初始鑑權相同：`{timestamp_ms}\n{nonce}\nWEBSOCKET\nws/auth`。

### 刷新成功響應

刷新成功時，服務端返回與初始鑑權相同格式的響應：

```json
{
  "id": "req-002",
  "session_id": "123456789",
  "server_time": 1782357938000000
}
```

`session_id` 保持不變，`server_time` 更新為當前服務器時間。

如果刷新失敗，請檢查新憑證是否有效；連續刷新失敗時，可關閉連接後用新憑證重新建立連接並重新鑑權。

## 與訂閱權限的關係

登錄鑑權只確認“當前連接是誰”和“憑證是否有效”。實際能否訂閱某個標的或數據類型，還會受到以下因素影響：

- 賬號是否具備對應市場和品類的行情權限。
- 行情權限檔位是否支持對應數據類型或深度，例如 LV1 / LV2 / LV3 對買賣盤深度的影響。
- 當前賬號或權限層級的訂閱配額是否足夠。
- 標的代碼是否有效，且是否支持對應推送類型。

因此，鑑權成功不等於所有訂閱都會成功。訂閱請求仍需要根據響應結果處理成功、失敗、權限不足和配額不足等情況。

## 下一步

- [行情推送概覽](./overview) — 瞭解 WebSocket 行情推送能力和接入流程。
- [訂閱與反訂閱](./subscribe) — 鑑權成功後訂閱所需行情類型。
- [連接保活](./heartbeat) — 處理 ping/pong、超時、斷線重連和重新訂閱。
- [錯誤碼](./error-codes) — 排查鑑權、訂閱、權限和配額問題。
- [頻率與配額](./rate-limit) — 瞭解訂閱配額和重試建議。
