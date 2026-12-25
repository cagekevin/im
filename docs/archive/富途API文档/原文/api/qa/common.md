---
title: 通用問題
sidebar_position: 1
---

# 通用問題

## Q1: 只查詢資金、持倉和訂單，需要授予哪些權限？可以不授予寫權限嗎？

可以只做查詢。OAuth 授權頁支持勾選權限範圍：

- 行情查詢使用 `quote:read`。
- 查詢資金、持倉、訂單、成交使用 `trade:read`。
- 下單、改單、撤單、二次確認需要 `trade:write`。

查詢實盤賬戶時，除了 `trade:read`，還要在授權頁選中目標賬戶。換取 Token 後，請核對響應中的 `scope`，再用同一憑證[獲取授權交易賬戶](/zh-hk/api/trading/account/get-accounts)。如果缺少查詢權限或漏選了賬戶，請重新授權；不要為了解決查詢問題而勾選交易寫權限。

詳見 [快速開始 · 權限範圍](/zh-hk/api/overview/getting-started#scopes)。

## Q2: 只申請了只讀權限，為什麼 `scope` 裏還有 `accid:`？能訪問名下全部賬戶嗎？ {#account-scope}

`accid:` 限定的是**哪些賬戶**，`trade:read` 和 `trade:write` 決定的是**能做什麼**。例如，`trade:read accid:123456` 表示可以在指定賬戶範圍內查詢，不授予下單、改單或撤單權限。

- 註冊客戶端時，[快速開始](/zh-hk/api/overview/getting-started)示例中的 `accid:*` 描述的是客戶端可申請的範圍，不表示用戶已授權訪問名下全部賬戶。
- 換取 Token 後，按空格拆分實際 `scope`，分別核對操作權限和賬戶範圍，不要把整串與 `trade:read` 做等值比較。用[獲取授權交易賬戶](/zh-hk/api/trading/account/get-accounts)確認可訪問的實盤賬戶。調用時的 `acc_id` 見[如何選擇業務賬戶](./trade#account-id)。

## Q3: REST 請求返回 `401 / -12006`，是缺少 AppSecret，還是時間不準？ {#auth-failed}

`-12006` 表示鑑權失敗，不能僅憑錯誤碼判斷為時鐘偏差。請先確認當前使用哪種認證方式，不要混用兩套請求頭。

- **OAuth**：`Authorization` 填 `Bearer {access_token}`，不是 `client_id` 或授權碼。檢查 Token 是否仍有效，不需要 AppKey 籤名。
- **AppKey**：使用創建時選定的 Ed25519 或 RSA-SHA256 密鑰對，不需要另找一個共享的 AppSecret。`X-Api-Key` 填 AppKey ID，`Authorization` 直接填 Base64 籤名，不加 `Bearer`。

如果 AppKey 仍然驗籤失敗，先用 `GET /api/v1.0/server-time` 校時，確認 `X-Timestamp` 與籤名中的毫秒時間戳一致（默認允許偏差 5 秒）。再按[籤名示例](/zh-hk/api/overview/getting-started)逐項比對實際發出的請求，尤其是查詢參數順序、URL 編碼、請求體原始字節和空請求體前的換行符。私鑰只保留在自己的安全環境中。

## Q4: 瀏覽器已顯示授權成功，自建應用為什麼沒收到回調或換不到 Token？ {#oauth-callback}

先看應用有沒有收到帶 `code` 和 `state` 的回調請求。

1. **沒收到回調**：在打開授權頁前先啓動回調服務。核對註冊、授權和換 Token 時的地址，特別是端口、路徑和末尾的 `/`。`localhost` 和 `127.0.0.1` 不是同一個地址字符串。
2. **已收到回調**：先校驗 `state` 與本次會話保存的值一致，不一致就停止。換 Token 時用本次授權原始的 `code_verifier`，不能用 `code_challenge`，也不能臨時重新生成。
3. **授權碼過期或已使用**：`code` 只有 5 分鐘有效，只能成功使用一次。請重新發起授權，不要重複提交舊的 `code`。調用 REST API 用的是換回的 `access_token`，不是授權碼。

完整請求示例見[快速開始](/zh-hk/api/overview/getting-started)。

## Q5: 程序運行約兩小時後返回 `-12102`，應該刷新哪個 Token？ {#token-refresh}

`-12102` 表示 Token 已過期。請用仍有效的 `refresh_token` 按[快速開始](/zh-hk/api/overview/getting-started)中的刷新步驟換取新的 `access_token`，再更新請求頭 `Authorization: Bearer {access_token}`。

`access_token` 的有效期以每次響應中的 `expires_in` 為準，單位為秒，通常是 `7200`（2 小時）。如果刷新響應沒有返回新的 `refresh_token`，請繼續安全保存原值。`refresh_token` 默認有效 14 天，實際期限取決於客戶端註冊設置，過期後需要用戶重新授權。

## Q6: 已經開戶，還需要單獨申請 REST API 嗎？

**不需要。** 開戶後即可接入 REST API，無需另行申請。首次調用前，請按[快速開始](/zh-hk/api/overview/getting-started)完成 OAuth 授權或配置 AppKey。

開戶不代表自動獲得交易權限或行情權限。請根據需要分別確認：

- **交易**：查看[交易能力表](/zh-hk/api/overview/index)，確認開戶券商支持目標市場和品種，再核對所選賬戶是否已開通相應交易權限。
- **行情**：查看[行情權限與額度](/zh-hk/api/overview/api-authority)，確認所需市場和品種的行情權限及獲取方式。

## Q7: 本地程序如何註冊 OAuth 客戶端？可以用本機回調地址嗎？

可以。本地或桌面程序安裝在自己的電腦上，不適合保存應用密鑰。註冊時把 `token_endpoint_auth_method` 設為 `none`，不要填寫 `client_secret`。換 Token 時使用 PKCE，用來確認後來換 Token 的還是剛才發起授權的這個程序。回調可以用本機地址，示例是 `http://localhost:60355/callback`。

授權和換 Token 時的 `redirect_uri` 必須與註冊時的 `redirect_uris` 之一完全一致，包括協議、主機和端口。

步驟見 [快速開始](/zh-hk/api/overview/getting-started)。

## Q8: 如何撤銷已經授予的授權？刪掉本地 Token 夠不夠？ {#revoke}

不夠。斷開 AI 連接器或運行 `futu auth logout` 不能代替服務端撤銷授權。請登錄[開發者控制臺](/zh-hk/dashboard)，按接入方式處理：

- **OAuth**：找到對應的授權應用，核對應用名稱並撤銷授權。
- **AppKey**：在「AppKey 管理」中禁用不再使用的密鑰。

如果懷疑憑證泄露且無法找到對應授權，請及時聯繫客戶支持。不要發送完整密鑰或 Token。

## Q9: 通過 API 查詢或交易會額外收費嗎？

交易無附加收費，費用與 APP 交易一致。部分行情需要購買行情卡後才能獲取，規則見 [行情權限與額度](/zh-hk/api/overview/api-authority)，收費入口見 [API 費用](/zh-hk/api/overview/api-fee)。
