---
title: 加密貨幣市場總覽
sidebar_position: 6
---

# 加密貨幣市場總覽

<Badge type="info" text="GET" /> `/api/v1.0/quote/crypto/market-overview`

獲取加密貨幣全市場總覽：總市值、24 小時成交額及各自的 24 小時變化率。無需傳入請求參數。

## 請求參數

無參數。

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/crypto/market-overview" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `total_market_cap` | number | 全市場總市值，單位美元 |
| `total_market_cap_change_24h` | number | 總市值 24 小時變化率，百分數（如 `3.15` 表示 +3.15%）；缺失時為 `0` |
| `turnover_24h` | number | 全市場 24 小時成交額，單位美元 |
| `turnover_24h_change_24h` | number | 24 小時成交額變化率，百分數（如 `-35.41` 表示 -35.41%）；缺失時為 `0` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "total_market_cap": 2095848503781,
    "total_market_cap_change_24h": 3.15,
    "turnover_24h": 59404823206,
    "turnover_24h_change_24h": -35.41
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
