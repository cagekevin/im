---
title: 熱門搜索話題
sidebar_position: 15
---

# 熱門搜索話題

<Badge type="info" text="GET" /> `/api/v1.0/quote/search-hot-topics`

獲取全市場實時熱門搜索詞條與話題列表。

## 請求參數

本接口無需請求參數。

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/search-hot-topics" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 熱門搜索詞條與話題列表；無數據時為空數組 |
| `items[].item_id` | string | 熱點詞條唯一 ID；未返回時為 null |
| `items[].text` | string | 熱點詞條或話題文本；未返回時為 null |
| `items[].hot_value` | string | 熱度分值（十進制整數字符串；未計分時可能為 `"0"`，缺失或非數值時省略） |
| `items[].url_scheme` | string | 落地頁跳轉鏈接；為空或未提供時省略 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "hot_value": "0",
        "item_id": "2326790161",
        "text": "VIX Spikes Above 40—Will PCE Calm or Rattle Markets?"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -5 | internal_error / backend_biz_error | 服務端異常或請求超時 |
| -11 | rate_limited | 請求超過限頻策略 |
