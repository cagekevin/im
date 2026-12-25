---
title: 加密貨幣恐貪指數最新值
sidebar_position: 2
---

# 加密貨幣恐貪指數最新值

<Badge type="info" text="GET" /> `/api/v1.0/quote/crypto/fear-greed/latest`

獲取加密貨幣恐貪指數的最新值（0~100）及數據時間戳（Unix 微秒）。無需傳入請求參數。

## 請求參數

無參數。

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/crypto/fear-greed/latest" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `index` | integer | 恐貪指數，範圍 0~100 |
| `timestamp` | integer | 數據時間，Unix 微秒時間戳 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "index": 9,
    "timestamp": 1795392000000000
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -5 | backend_biz_error / internal_error | 服務端業務錯誤或內部調用異常 |
| -9 | permission_denied | 訪問策略拒絕 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | quota_unavailable | 限頻服務暫不可用 |
