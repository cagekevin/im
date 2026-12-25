---
title: 修改自選股
sidebar_position: 3
---

# 修改自選股

<Badge type="tip" text="POST" /> `/api/v1.0/quote/modify-user-security`

修改當前登錄用戶的自選股列表，支持將標的代碼加入指定自定義分組、從指定分組移出或從所有分組刪除。需登錄用戶身份；單次最多操作 200 個標的。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `group_name` | string | 請求體 | 否 | 分組名稱（僅支持自定義分組，同名分組取首個匹配；最多 100 字節）；`op` 為 `ADD` 或 `MOVE_OUT` 時必填，`op` 為 `DEL` 時可不填（傳入也會忽略） |
| `op` | string | 請求體 | 是 | 操作類型：`ADD`（加入指定分組）、`DEL`（從所有分組刪除）、`MOVE_OUT`（僅從 `group_name` 指定分組移出） |
| `code_list` | string[] | 請求體 | 是 | 標的代碼列表，格式 `MARKET.CODE`，例：`["HK.00700", "US.AAPL"]`，單次 1~200 個 |

## 請求示例

```bash
curl -s -X POST "https://webapi.futunn.com/api/v1.0/quote/modify-user-security" \
  -H "Authorization: Bearer <AccessToken>" \
  -H "Content-Type: application/json" \
  -d '{"group_name":"我的自选","op":"ADD","code_list":["HK.00700","US.AAPL"]}'
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `result_code` | integer | 操作結果碼，成功時固定為 `0`；服務返回非 `0` 時接口直接返回錯誤信封而不返回 `data` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "result_code": 0
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 請求體 JSON 非法、缺少 `op` 或取值無效、`code_list` 為空或超過 200 項、標的代碼格式錯誤、`group_name` 超過 100 字節、`op=ADD`/`MOVE_OUT` 時缺少 `group_name`、分組不存在，或超過自選股上限 |
| -5 | internal_error | 服務調用異常、超時，或 `code_list` 包含空字符串 `""` |
| -7 | invalid_symbol | `code_list` 中包含格式合法但不存在的標的代碼 |
| -8 | unsupported | `code_list` 中包含不支持的市場前綴，或嘗試對系統/虛擬分組增刪自選 |
| -9 | permission_denied | 用戶身份缺失或無效 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 支持所有已註冊市場與標的類目（正股、ETF、窩輪、期權、期貨、指數、債券、加密貨幣等）。
- `ADD` 與 `MOVE_OUT` 僅作用於單個用戶自定義分組，不支持系統預置分組；`DEL` 從所有分組刪除標的，不依賴 `group_name`。
- 查詢自選分組請用 `GET /api/v1.0/quote/user-security-group`，查詢分組下自選股請用 `GET /api/v1.0/quote/user-security`。
