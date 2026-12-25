---
title: ARK 淨買賣排行
sidebar_position: 15
---

# ARK 淨買賣排行

<Badge type="info" text="GET" /> `/api/v1.0/quote/ark-net-turnover-rank`

獲取全部或單隻 ARK ETF 在指定週期內的淨買入與淨賣出標的排行及淨成交額（美元）。`transaction_property=ALL` 統計全部成交，`ACTIVE` 僅統計主動交易；淨賣出金額以正數絕對值表示。個股持倉日序列請使用 `/api/v1.0/quote/{code}/ark-stock-detail-daily`，主動交易聚合榜請使用 `/api/v1.0/quote/ark-active-transaction`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `cycle_type` | string | 查詢 | 否 | 統計週期，默認 `ONE_DAY`；可選 `ONE_DAY`（近 1 天）、`FIVE_DAY`（近 5 天）、`TEN_DAY`（近 10 天）、`THIRTY_DAY`（近 30 天）、`SIXTY_DAY`（近 60 天） |
| `transaction_property` | string | 查詢 | 否 | 成交範圍，默認 `ALL`；可選 `ALL`（全部成交）、`ACTIVE`（僅主動交易） |
| `fund` | string | 查詢 | 否 | 過濾單隻 ARK ETF 代碼，格式 `MARKET.CODE`（如 `US.ARKK`），最長 32 字符；不傳或為空時返回全部 ARK 基金合計 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/ark-net-turnover-rank?cycle_type=ONE_DAY" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `update_time` | integer | 數據披露時間，Unix 微秒時間戳（對應美東零點） |
| `update_date` | string | 數據披露日期，格式 `YYYY-MM-DD`（美東時區） |
| `increased` | object[] | 淨買入標的排行列表；無數據時為空數組 |
| `increased[].code` | string | 標的代碼，格式 `MARKET.CODE`（如 `US.TSLA`）；未匹配標的主數據時回退原始代碼 |
| `increased[].name` | string | 標的名稱；未匹配標的主數據時回退原始代碼 |
| `increased[].net_turnover` | string | 淨買入成交額，單位美元，十進制數字字符串 |
| `decreased` | object[] | 淨賣出標的排行列表；無數據時為空數組 |
| `decreased[].code` | string | 標的代碼，格式 `MARKET.CODE`（如 `US.LLY`）；未匹配標的主數據時回退原始代碼 |
| `decreased[].name` | string | 標的名稱；未匹配標的主數據時回退原始代碼 |
| `decreased[].net_turnover` | string | 淨賣出成交額絕對值（正數），單位美元，十進制數字字符串 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "update_time": 1795150800000000,
    "update_date": "2026-11-20",
    "increased": [
      {
        "code": "US.TSLA",
        "name": "特斯拉",
        "net_turnover": "770851407.63"
      },
      {
        "code": "US.SPCX",
        "name": "SpaceX",
        "net_turnover": "575850665.67"
      }
    ],
    "decreased": [
      {
        "code": "US.LLY",
        "name": "礼来",
        "net_turnover": "10319854.56"
      },
      {
        "code": "US.GH",
        "name": "Guardant Health",
        "net_turnover": "8127561.75"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數不合法，例如枚舉值非法或 `fund` 不是 `MARKET.CODE` 格式 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | `fund` 標的代碼不存在 |
| -11 | rate_limited | 請求頻率超出限制，按 `Retry-After` 秒數等待後再請求 |
