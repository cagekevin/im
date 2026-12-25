---
title: "系統 Python 指標目錄"
sidebar_position: 25
---

# 系統 Python 指標目錄

<Badge type="info" text="GET" /> `/api/v1.0/quote/system-indicator-python-docs`

列出指定語言下已發佈且含 Python 源碼的系統指標短目錄。需登錄用戶；目錄一次返回，不分頁且不含源碼。使用返回的 `guid` 與相同 `locale` [獲取源碼與參數說明](./system-indicator-python-doc-details)。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `locale` | string | 查詢 | 否 | 語言，默認 `zh-CN`，支持 `en`、`zh-CN`、`zh-Hans-CN`、`ja-JP`；`zh-Hans-CN` 與 `zh-CN` 對應獨立目錄，不接受 `zh-HK` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/system-indicator-python-docs?locale=en" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `locale` | string | 實際使用的語言 |
| `catalog_version` | string | 整份快照的內容哈希，覆蓋 `guid`、說明、源碼和參數；正文變更也會更新版本 |
| `items` | object[] | 該語言下全部符合條件的指標列表，不含源碼，不分頁 |
| `items[].guid` | string | 詳情查詢主鍵，已去除首尾空白 |
| `items[].py_indicator_name` | string | Python 指標名，允許為空串 |
| `items[].indicator_short_name` | string | 指標簡稱 |
| `items[].indicator_name` | string | 指標名稱 |
| `items[].summary` | string | 短說明，最多 200 個碼點，允許為空串 |

## 響應示例

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "locale": "en",
    "catalog_version": "2b8f67",
    "items": [
      {
        "guid": "901A30FB285C4f1aB536F3829DD41B6C",
        "py_indicator_name": "MA",
        "indicator_short_name": "MA",
        "indicator_name": "Moving Average",
        "summary": "Moving average of the closing price."
      }
    ]
  }
}
```

## 錯誤碼

失敗響應（`code != 0`）會在頂層附加 `trace_id`（`code=0` 時省略）。

| code | 說明 |
| --- | --- |
| -3 | 請求參數不合法，例如傳入不支持的 `locale`（如 `zh-HK`） |
| -5 | 未登錄、用戶歸屬地不在支持範圍（支持 `CN`/`HKG`/`US`/`SG`/`AU`/`JP`）或內部查詢失敗 |
| -9 | 當前訪問策略拒絕 |
| -11 | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | 限頻服務暫不可用 |
