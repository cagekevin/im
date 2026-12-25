---
title: 獲取融資融券數據
sidebar_position: 7
---

# 獲取融資融券數據

<Badge type="info" text="GET" /> `/api/v1.0/margin_ratio`

查詢標的的融資融券相關數據，支持批量查詢（最多 10 個標的）。

::: info 什麼時候用
- 下單前想確認某標的是否允許融資買入 / 融券賣出、短倉池與費率時，先調本接口。
- `security_firm` 取自 [獲取授權交易賬戶](/zh-hk/api/trading/account/get-accounts) 返回的 `security_firm`；`codes` 使用與下單相同的 `market.symbol` 格式。
- 本接口返回的是標的維度的融資融券屬性，不是賬戶當前購買力；賬戶資金與可買可賣請分別看 [獲取賬戶資金](/zh-hk/api/trading/account/get-funds) 和 [查詢最大買賣數量](/zh-hk/api/trading/trade/get-max-qty)。
:::

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `security_firm` | [security_firm](/zh-hk/api/trading/naming-dictionary#security-firm) | 查詢 | 是 | 券商標識。 |
| `codes` | string | 查詢 | 是 | 標的代碼列表，多個代碼以英文逗號分隔，格式：*market.symbol*，例如 **HK.00700,US.AAPL**。最多支持 10 個。 |

## 請求示例

```bash
curl -X GET 'https://webapi.futunn.com/api/v1.0/margin_ratio?security_firm=FUTU&codes=HK.00700,US.AAPL' \
  -H 'Authorization: Bearer <AccessToken>' | jq
```

## 響應參數

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `margin_ratios` | list[[margin_ratio](/zh-hk/api/trading/naming-dictionary#margin-ratio)] | 融資融券數據列表。 |

## 響應示例

```json
{
  "s": "ok",
  "d": {
    "margin_ratios": [
      {
        "code": "HK.00700",
        "is_long_permit": true,
        "is_short_permit": true,
        "short_pool_remain": "100000",
        "short_fee_rate": "0.003%",
        "alert_long_ratio": "130.00%",
        "alert_short_ratio": "130.00%",
        "im_long_ratio": "50.00%",
        "im_short_ratio": "50.00%",
        "mcm_long_ratio": "30.00%",
        "mcm_short_ratio": "30.00%",
        "mm_long_ratio": "25.00%",
        "mm_short_ratio": "25.00%"
      }
    ]
  }
}
```
