---
title: 某數字貨幣的機構持倉列表
sidebar_position: 3
---

# 某數字貨幣的機構持倉列表

<Badge type="info" text="GET" /> `/api/v1.0/quote/crypto/institution-holding/list`

獲取指定數字貨幣（如 `CC.BTC`）的機構持倉明細列表，支持按 `institution_type` 篩選及遊標分頁。持幣數量與增減持以幣為單位，佔供應量比例為百分數字符串。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `code` | string | 查詢 | 是 | 數字貨幣標的代碼，格式 `MARKET.CODE`，如 `CC.BTC` |
| `institution_type` | integer | 查詢 | 否 | 機構類型編號（最小為 `1`）；不傳則返回全部機構類型 |
| `page_flag` | string | 查詢 | 否 | 翻頁遊標（非負整數字符串，長度不超過 64 字節）；首頁留空，下一頁回傳上一頁的 `pagination.page_flag` |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 `20`，支持 `1`~`200` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/crypto/institution-holding/list?code=CC.BTC&page_size=20" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 機構持倉記錄列表；無數據時為空數組 |
| `items[].institution_id` | integer | 機構 ID；缺失時為 `0` |
| `items[].institution_type` | integer | 機構類型編號；缺失時為 `0` |
| `items[].holding_count` | number | 持幣數量，單位為幣；缺失時為 `0` |
| `items[].holding_change` | number | 持幣增減變化數量，單位為幣（正數為增持，負數為減持）；缺失時為 `0` |
| `items[].holding_ratio` | string | 持幣佔供應量比例的百分數字符串（如 `"4.04"` 表示 4.04%）；缺失時為 `"0"` |
| `items[].holding_value` | string | 持幣市值數字字符串，單位美元 |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `total` | integer | 符合條件的機構總條數 |
| `completed` | boolean | 是否已到末頁；僅 `true` 時停止翻頁 |
| `page_flag` | string | 下一頁遊標；`completed` 為 `false` 時回傳給請求參數 `page_flag`，末頁為空串 `""` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "institution_id": 205577,
        "institution_type": 1,
        "holding_count": 848517,
        "holding_change": 2517,
        "holding_ratio": "4.04",
        "holding_value": "51910386352"
      },
      {
        "institution_id": 84748294912340,
        "institution_type": 2,
        "holding_count": 811160.82,
        "holding_change": 0,
        "holding_ratio": "3.862",
        "holding_value": "49625018190"
      }
    ]
  },
  "pagination": {
    "total": 78,
    "completed": false,
    "page_flag": "20"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如 `code` 格式非 `MARKET.CODE`、`institution_type` 小於 `1` 或 `page_size` 超出範圍 |
| -5 | backend_biz_error / internal_error | 服務端業務錯誤或內部調用異常，例如 `page_flag` 非數字字符串 |
| -7 | invalid_symbol | `code` 格式合法但標的不存在 |
| -8 | unsupported | `code` 使用了不支持的市場前綴 |
| -9 | permission_denied | 訪問策略拒絕 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | quota_unavailable | 限頻服務暫不可用 |

## 說明

- `page_flag` 必須為非負整數字符串；首頁不傳或傳空串，後續頁原樣回傳上一頁返回的 `pagination.page_flag`，直到 `pagination.completed` 為 `true`。
- 傳入格式合法但非加密貨幣的代碼（如 `US.AAPL`）時返回空列表與 `pagination.total: 0`。
