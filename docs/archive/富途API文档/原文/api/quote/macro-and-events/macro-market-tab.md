---
title: 市場頁宏觀經濟卡片
sidebar_position: 11
---

# 市場頁宏觀經濟卡片

<Badge type="info" text="GET" /> `/api/v1.0/quote/macro/market-tab`

獲取市場頁宏觀經濟卡片的主推指標與熱門指標 ID 列表。支持 `CN`、`US`、`JP`、`SG`、`AU`、`CA`、`MY`，不支持 `HK`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `region` | string | 查詢 | 是 | 市場地區代碼：`CN`（中國內地）、`US`（美國）、`JP`（日本）、`SG`（新加坡）、`AU`（澳大利亞）、`CA`（加拿大）、`MY`（馬來西亞）；不支持 `HK` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/macro/market-tab?region=US" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `indicator_id` | integer | 卡片主指標 ID；未設置時為 `0` |
| `region_code` | integer | 地區數字代碼（`2` 中國內地、`4` 美國、`5` 日本、`6` 新加坡、`7` 馬來西亞、`8` 澳大利亞、`9` 加拿大）；未設置時為 `0` |
| `popular_indicator_ids` | string[] | 熱門宏觀指標 ID 列表（數字字符串形式）；缺失時為 `null` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "indicator_id": 1003000097,
    "popular_indicator_ids": [
      "1003000004",
      "1003000009",
      "1003000006",
      "1003000002"
    ],
    "region_code": 4
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如 `region` 為 `HK` 或不在允許範圍內 |
| -5 | backend_biz_error | 數據服務返回異常 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | quota_unavailable | 限頻服務暫不可用 |
