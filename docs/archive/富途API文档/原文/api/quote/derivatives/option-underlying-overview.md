---
title: 批量標的最新期權統計
sidebar_position: 23
---

# 批量標的最新期權統計

<Badge type="info" text="POST" /> `/api/v1.0/quote/option-underlying-overview`

批量查詢最多 500 個正股或指數標的的最新期權統計數據，包括看漲/看跌成交量與持倉量、IV、IV Rank、IV Percentile、前一交易日 IV 及多週期歷史波動率（HV）。實時行情接口，需要登錄且具備對應市場實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `codes` | string[] | 請求體 | 是 | 標的代碼列表，每次 1~500 個，格式 `MARKET.CODE`，如 `["US.AAPL", "US.TSLA"]` |
| `index_option_type` | integer | 請求體 | 否 | 港股恒指/國指等指數期權類型，非負整數，普通正股不傳 |

## 請求示例

```bash
curl -s -X POST "https://webapi.futunn.com/api/v1.0/quote/option-underlying-overview" \
  -H "Authorization: Bearer <AccessToken>" \
  -H "Content-Type: application/json" \
  -d '{"codes":["US.AAPL"]}'
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 各標的最新期權統計列表 |
| `items[].code` | string | 標的代碼 |
| `items[].name` | string | 標的名稱（優先返回簡體中文名，缺失時回退英文名） |
| `items[].call_volume` | string | 當日 Call 成交量（數字字符串）；無期權統計數據時省略 |
| `items[].put_volume` | string | 當日 Put 成交量（數字字符串）；無期權統計數據時省略 |
| `items[].call_open_interest` | string | Call 持倉量（數字字符串，T-1 延遲披露）；無期權統計數據時省略 |
| `items[].put_open_interest` | string | Put 持倉量（數字字符串，T-1 延遲披露）；無期權統計數據時省略 |
| `items[].iv` | number | 當前隱含波動率（百分數，如 `34.556` 表示 `34.556%`）；無期權統計數據時省略 |
| `items[].iv_rank` | number | IV Rank（百分數，0~100）；無期權統計數據時省略 |
| `items[].iv_percentile` | number | IV Percentile（百分數，0~100）；無期權統計數據時省略 |
| `items[].pre_iv` | number | 前一交易日隱含波動率（百分數）；無期權統計數據時省略 |
| `items[].historical_volatilities` | object[] | 多週期歷史波動率列表；無數據時為空數組 |
| `items[].historical_volatilities[].time_range` | integer | HV 計算週期（自然日天數）：`30` / `60` / `90` / `120` / `365` / `1095` |
| `items[].historical_volatilities[].hv` | number | 對應週期的歷史波動率（百分數） |

### 跳過標的（頂層 skipped）

混合批量請求中，無對應市場實時權限或屬於不支持市場的標的代碼會從請求中剔除，並記錄在頂層 `skipped` 數組中；全部標的均有效時不返回該字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `skipped[].code` | string | 被剔除的標的代碼 |
| `skipped[].reason` | string | 剔除原因：`permission_denied`（無實時行情權限）或 `unsupported`（不支持的市場或品類） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "code": "US.AAPL",
        "name": "苹果",
        "call_volume": "526561",
        "put_volume": "843645",
        "call_open_interest": "3012710",
        "put_open_interest": "2787096",
        "iv": 34.556,
        "iv_rank": 92.893,
        "iv_percentile": 99.206,
        "pre_iv": 27.712,
        "historical_volatilities": [
          {
            "time_range": 30,
            "hv": 26.972
          },
          {
            "time_range": 60,
            "hv": 22.029
          }
        ]
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `codes` 缺失、為空或超過 500 個，或 `index_option_type` 小於 0 |
| -7 | invalid_symbol | `codes` 中存在證券庫未收錄的代碼 |
| -8 | unsupported | 批量中全部標的均屬不支持的市場或品類 |
| -9 | permission_denied | 未登錄，或批量中全部有效標的均無對應市場實時行情權限 |
| -11 | rate_limited | 觸發接口限頻，可按 `Retry-After` 響應頭等待後再次請求 |

## 說明

- 歷史成交量/持倉量序列與歷史 IV/HV 序列，請分別查詢單標的期權歷史統計或期權標的波動率歷史接口。
- 持倉量為 T-1 延遲披露數據。
