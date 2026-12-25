---
title: 錯誤碼
sidebar_position: 6
---

# 錯誤碼

通道錯誤在頂層返回 `code` 和 `msg`。訂閱服務處理請求後，在頂層返回 `ret_code`。

## 通道錯誤碼

通道錯誤發生在請求到達業務邏輯之前，由 WebSocket 服務或鑑權服務返回。

### 響應格式

```json
{
  "id": "req-001",
  "code": 4002,
  "msg": "auth_failed"
}
```

### 錯誤碼說明

| code | 含義 | 常見原因 | 處理建議 |
| --- | --- | --- | --- |
| `4000` | 請求格式錯誤 | 發送的幀結構不符合協議，如 JSON 格式有誤、`action` 字段為空。 | 檢查請求幀格式，修復後重新發送。 |
| `4001` | 尚未完成鑑權 | 在鑑權成功之前發送了業務請求。 | 先完成 Auth 鑑權，收到 `session_id` 後再發送業務請求。 |
| `4002` | 鑑權失敗 | `credential_id` 不存在、簽名驗證不通過、Bearer Token 已過期或無效。 | 檢查憑證和簽名邏輯；OAuth2 場景需先刷新 Token 再重新建立連接。 |
| `4003` | 權限不足 | 當前憑證的授權範圍（scope）不包含所請求的接口權限。 | 確認所用憑證是否已授權該接口；如使用 OAuth2，檢查授權時申請的 scope。 |
| `4004` | 接口不存在 | `action` 填寫有誤，或請求了服務端未開放的接口。 | 覈對接口文檔，確認 `action` 名稱拼寫正確。 |
| `5000` | 服務錯誤 | 服務端處理請求時發生意外異常。 | 不建議自動重試；請保留請求 ID 與時間信息以便排查。 |
| `5002` | 連接錯誤 | 服務端網絡異常，請求未能完成。 | 稍後重試；持續出現請檢查網絡環境。 |
| `5003` | 服務暫時不可用 | 服務端負載過高，暫時無法處理新請求。 | 等待片刻後重試，建議加退避策略。 |
| `5004` | 請求超時 | 服務端處理超時，未能在規定時間內返回結果。 | 稍後重試，建議加入退避策略。 |

## 訂閱錯誤

訂閱業務失敗應答（`ret_code != 0`）僅包含 `ret_code`、`ret_msg` 和 `error`，不攜帶請求 `id`：

```json
{
  "ret_code": -12,
  "ret_msg": "subscription quota exceeded",
  "error": {
    "code": "sub_quota_exceeded",
    "message": "subscription quota exceeded"
  }
}
```

| `ret_code` | `error.code` | 處理方式 |
| --- | --- | --- |
| -3 | `invalid_parameter` | 檢查 `action` 取值、標的代碼格式、列表長度、K 線週期和復權方式（`unsubscribe` 傳入未收錄標的代碼時亦返回此錯誤）。 |
| -3 | `missing_action` | 傳入 `action`，取值為 `subscribe`、`unsubscribe` 或 `remove_session`。 |
| -3 | `invalid_session` | 會話不存在或已執行 `remove_session` 註銷；請重新建立連接並完成鑑權後恢復訂閱。 |
| -3 | `missing_uid` | 完成連接鑑權後再訂閱。 |
| -5 | `internal_error` / `backend_biz_error` | 服務暫時無法完成請求，稍後重試。 |
| -8 | `unsupported` | 市場、品類、未收錄代碼（`subscribe` 時）或 `forward_include_dividend` 復權不受支持，請調整請求。 |
| -9 | `permission_denied` | 檢查賬號對該市場、品類及數據類型的權限（權限服務暫不可用時亦按拒絕處理）。 |
| -11 | `rate_limited` | 降低請求頻率，等待後再試。 |
| -12 | `sub_quota_exceeded` | 先從賬號的各個連接退訂閒置項目，再添加新訂閱。 |
| -13 | `quota_unavailable` | 暫時無法檢查訂閱或限頻狀態，請退避重試。 |

當批量訂閱中僅部分標的不支持或無權限時，服務端會正常處理其餘標的並返回 `ret_code=0`，在頂層 `skipped` 數組中標註被跳過的標的代碼及原因；只有請求中全部目標均被跳過時才返回 `-8` 或 `-9`。
