---
title: 某數字貨幣的機構持倉概覽
sidebar_position: 4
---

# 某數字貨幣的機構持倉概覽

<Badge type="info" text="GET" /> `/api/v1.0/quote/crypto/institution-holding/overview`

獲取指定數字貨幣（`code` 如 `CC.BTC`）按機構類型分組的機構持倉概覽；不傳 `institution_type` 時返回全部分組。持幣總數以幣為單位，佔比為百分數字符串。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `code` | string | 查詢 | 是 | 數字貨幣標的代碼，格式 `MARKET.CODE`，如 `CC.BTC` |
| `institution_type` | integer | 查詢 | 否 | 機構類型編號（最小為 `1`）；不傳則返回全部類型分組 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/crypto/institution-holding/overview?code=CC.BTC" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 按機構類型分組的持倉概覽列表；無數據時為空數組 |
| `items[].institution_type` | integer | 機構類型編號 |
| `items[].institution_count` | integer | 該類型下的機構數量 |
| `items[].holding_count` | number | 持幣總數，單位為幣；缺失時為 `0` |
| `items[].holding_ratio` | string | 持幣佔供應量比例的百分數字符串（如 `"5.413"` 表示 5.413%）；缺失時為 `"0"` |
| `items[].holding_value` | string | 持幣總市值數字字符串，單位美元 |
| `items[].update_time` | integer | 數據更新時間，Unix 微秒時間戳 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "institution_type": 1,
        "institution_count": 64,
        "holding_count": 1141891.01,
        "holding_ratio": "5.413",
        "holding_value": "69858356966",
        "update_time": 1795408140000000
      },
      {
        "institution_type": 2,
        "institution_count": 14,
        "holding_count": 1244014.42,
        "holding_ratio": "5.917",
        "holding_value": "76106040499",
        "update_time": 1795408140000000
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如 `code` 格式非 `MARKET.CODE` 或 `institution_type` 小於 `1` |
| -5 | backend_biz_error / internal_error | 服務端業務錯誤或內部調用異常 |
| -7 | invalid_symbol | `code` 格式合法但標的不存在 |
| -8 | unsupported | `code` 使用了不支持的市場前綴 |
| -9 | permission_denied | 訪問策略拒絕 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | quota_unavailable | 限頻服務暫不可用 |

## 說明

- 傳入格式合法但非加密貨幣的代碼（如 `US.AAPL`）或無機構持倉的幣種（如 `CC.ETH`）時，返回 `ret_code: 0` 與空數組 `items: []`。
