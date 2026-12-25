---
title: 加密貨幣市場數據卡片
sidebar_position: 5
---

# 加密貨幣市場數據卡片

<Badge type="info" text="GET" /> `/api/v1.0/quote/crypto/market-data-card`

獲取加密貨幣市場數據時間序列（市值、24 小時成交額或市值佔比）。傳入 `code`（如 `CC.BTC`）查詢單個幣種；不傳 `code` 時按 `aggregation`（`ALL`、`STABLE`、`OTHER`）彙總全市場或分類數據。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `scene` | string | 查詢 | 是 | 查詢場景：`MARKET_CAP`（市值）、`VOLUME`（24 小時成交額）、`MARKET_CAP_PCT`（市值佔比） |
| `time_range` | string | 查詢 | 否 | 時間範圍，可選 `24H`、`1W`、`1M`、`3M`、`1Y`、`ALL`，默認 `24H` |
| `code` | string | 查詢 | 否 | 數字貨幣標的代碼，格式 `MARKET.CODE`，如 `CC.BTC`；傳入時按單幣查詢並忽略 `aggregation` |
| `aggregation` | string | 查詢 | 否 | 未傳 `code` 時的彙總口徑，可選 `ALL`（全市場，默認）、`STABLE`（穩定幣）、`OTHER`（其他幣種） |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/crypto/market-data-card?scene=MARKET_CAP_PCT&code=CC.BTC&time_range=1W" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 市場數據時間序列；無數據時為空數組 |
| `items[].timestamp` | integer | 行情時間，Unix 微秒時間戳 |
| `items[].market_cap` | number | 市值，單位美元（未縮放）；非 `MARKET_CAP` 場景或缺失時為 `0` |
| `items[].turnover_24h` | number | 24 小時成交額，單位美元；非 `VOLUME` 場景或缺失時為 `0` |
| `items[].market_cap_pct` | number | 市值佔比，百分數（如 `58.97` 表示 58.97%）；非 `MARKET_CAP_PCT` 場景或缺失時為 `0` |
| `items[].aggregation_type` | integer | 彙總類型：`0` 為按 `code` 單幣查詢，`1` 為 `ALL`，`2` 為 `STABLE`，`3` 為 `OTHER` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "timestamp": 1795414800000000,
        "market_cap": 0,
        "turnover_24h": 0,
        "market_cap_pct": 58.97,
        "aggregation_type": 0
      },
      {
        "timestamp": 1795328400000000,
        "market_cap": 0,
        "turnover_24h": 0,
        "market_cap_pct": 58.51,
        "aggregation_type": 0
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如 `scene`、`time_range`、`aggregation` 不在枚舉內或 `code` 格式非 `MARKET.CODE` |
| -5 | backend_biz_error / internal_error | 服務端業務錯誤或內部調用異常 |
| -7 | invalid_symbol | 傳入的 `code` 格式合法但標的不存在 |
| -8 | unsupported | 傳入的 `code` 使用了不支持的市場前綴 |
| -9 | permission_denied | 訪問策略拒絕 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | quota_unavailable | 限頻服務暫不可用 |

## 說明

- 同時傳入 `code` 與 `aggregation` 時優先按 `code` 查詢，`aggregation_type` 返回 `0`。
- 每次請求僅填充 `scene` 對應的指標字段，其餘指標字段返回 `0`。
