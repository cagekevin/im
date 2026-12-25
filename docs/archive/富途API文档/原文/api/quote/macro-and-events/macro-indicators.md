---
title: 指定國家/地區的宏觀指標列表
sidebar_position: 10
---

# 指定國家/地區的宏觀指標列表

<Badge type="info" text="GET" /> `/api/v1.0/quote/macro/indicators`

獲取指定國家或地區的宏觀指標列表，按指標所屬欄目展平返回。返回的 `indicator_id` 可用於查詢歷史公佈值、摘要、概覽、圖表、趨勢與相關指標；美聯儲點陣圖與利率概率請分別見 [CME FedWatch 點陣圖](./macro-fed-watch-dot-plot) 與 [FedWatch 目標利率概率](./macro-fed-watch-target-rate)。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `region` | string | 查詢 | 是 | 國家或地區代碼：`HK`（香港）、`US`（美國）、`JP`（日本）、`SG`（新加坡）、`AU`（澳大利亞）、`CA`（加拿大）、`MY`（馬來西亞）、`CN`（中國內地） |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/macro/indicators?region=US" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

`data` 為對象數組，無數據時返回 `[]`。以下為數組元素字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `[].category_name` | string | 欄目分類英文名稱；未細分欄目時為全局欄目名稱（如 `"All"`），缺失時為空串 |
| `[].indicator_id` | integer | 宏觀指標 ID，可用於後續詳情與歷史查詢接口 |
| `[].name` | string | 指標英文名 |
| `[].sc_name` | string | 指標簡體中文名 |
| `[].tc_name` | string | 指標繁體中文名 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": [
    {
      "category_name": "Price",
      "indicator_id": 1003000003,
      "name": "US PPI (YoY)",
      "sc_name": "美国生产者物价指数(PPI)同比",
      "tc_name": "美國生產者物價指數(PPI)同比"
    },
    {
      "category_name": "Price",
      "indicator_id": 1003000001,
      "name": "US Core CPI (YoY)",
      "sc_name": "美国核心CPI同比",
      "tc_name": "美國核心CPI同比"
    }
  ]
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如 `region` 不在允許範圍內 |
| -5 | backend_biz_error | 數據服務返回異常 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | quota_unavailable | 限頻服務暫不可用 |
