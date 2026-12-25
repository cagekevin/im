---
title: 宏觀指標概覽
sidebar_position: 6
---

# 宏觀指標概覽

<Badge type="info" text="GET" /> `/api/v1.0/quote/macro/indicator-overview`

獲取單個宏觀指標的基礎概覽信息，包括重要程度、更新頻率、計量貨幣與指標簡況。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `indicator_id` | integer | 查詢 | 是 | 宏觀指標 ID（最小為 `1`），可從[宏觀指標列表](./macro-indicators)獲取 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/macro/indicator-overview?indicator_id=1003000009" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段；當指標暫無概覽記錄時，`data` 返回空對象 `{}` 並省略全部字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `importance` | integer | 重要程度代碼（已觀測值如 `3`）；無概覽記錄時省略 |
| `update_frequency` | integer | 更新頻率代碼（已觀測值：`2` 日頻、`3` 周頻、`5` 月頻、`6` 季頻）；無概覽記錄時省略 |
| `currency` | string | 計量貨幣代碼，如 `USD`、`MYR`；無貨幣單位時為空串，無概覽記錄時省略 |
| `overview` | string | 指標英文簡況說明；未配置時為空串，無概覽記錄時省略 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "currency": "USD",
    "importance": 3,
    "overview": "Retail Sales track the sale of goods and services to the public in the United States. Often seen as a stand-in for consumer spending, it is a key measure of economic health, consumer confidence, and inflation.",
    "update_frequency": 5
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如 `indicator_id` 小於 `1` |
| -5 | backend_biz_error | 數據服務返回異常 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | quota_unavailable | 限頻服務暫不可用 |
