---
title: "量化 Python API 目錄"
sidebar_position: 23
---

# 量化 Python API 目錄

<Badge type="info" text="GET" /> `/api/v1.0/quote/quant-python-docs`

列出指定語言下已發佈的量化 Python API 目錄，包含名稱、分類、簽名與摘要。需登錄用戶；目錄一次返回，不分頁。使用返回的 `symbol` 與相同 `locale` 查詢[文檔詳情](./quant-python-doc-details)。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `locale` | string | 查詢 | 否 | 語言，默認 `zh-CN`，支持 `zh-CN`、`zh-HK`、`en`、`ja-JP` |
| `categories` | string[] | 查詢 | 否 | 分類過濾，支持 `function`、`builtin`、`enum`，不傳表示全部；查詢多個值時重複傳入同名查詢參數，最多 3 項 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/quant-python-docs?locale=en&categories=function&categories=builtin" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `locale` | string | 實際使用的語言 |
| `catalog_version` | string | 目錄內容哈希，僅改正文時不變 |
| `items` | object[] | 該語言下匹配的 API 目錄，不分頁 |
| `items[].symbol` | string | 精確 symbol，用於查詢文檔詳情 |
| `items[].category` | string | 分類：`function`、`builtin`、`enum` |
| `items[].kind` | string | 種類：`function`、`method`、`attribute`、`constant`、`class` |
| `items[].package` | string | 分組名，如 `fquote`、`Color` |
| `items[].module` | string | 可 `import` 的模塊名 |
| `items[].summary` | string | 一行簡介，來源缺失時為空串 |
| `items[].signature` | string | 句法，允許為空串 |

## 響應示例

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "locale": "en",
    "catalog_version": "7a3e8b",
    "items": [
      {
        "symbol": "abs",
        "category": "builtin",
        "kind": "function",
        "package": "builtins",
        "module": "builtins",
        "summary": "Return the absolute value.",
        "signature": "abs(x)"
      }
    ]
  }
}
```

## 錯誤碼

失敗響應（`code != 0`）會在頂層附加 `trace_id`（`code=0` 時省略）。

| code | 說明 |
| --- | --- |
| -3 | 請求參數不合法，例如不支持的 `locale` 或 `categories` 取值，或 `categories` 超過 3 項 |
| -5 | 未登錄、用戶歸屬地不在支持範圍（支持 `CN`/`HKG`/`US`/`SG`/`AU`/`JP`）或內部查詢失敗 |
| -9 | 當前訪問策略拒絕 |
| -11 | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | 限頻服務暫不可用 |
