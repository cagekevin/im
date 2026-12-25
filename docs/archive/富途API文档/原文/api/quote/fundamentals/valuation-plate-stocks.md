---
title: 板塊估值成分股
sidebar_position: 14
---

# 板塊估值成分股

<Badge type="info" text="GET" /> `/api/v1.0/quote/valuation/plate-stocks`

分頁獲取行業板塊的成分股估值列表，僅支持 HK、US、SH、SZ 市場的行業板塊；傳入概念板塊、普通股或無估值數據的板塊返回 `-10 no_data`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 查詢 | 是 | 行業板塊代碼，格式 `MARKET.CODE`，如 `HK.LIST1003`、`US.LIST2075` |
| `valuation_type` | integer | 查詢 | 否 | 估值指標類型，默認 `1`：`1` 為 PE，`2` 為 PB，`3` 為 PS |
| `next_key` | string | 查詢 | 否 | 翻頁遊標，首頁留空；後續請求傳入上一次響應頂層 `pagination.next_key`，當 `pagination.has_more` 為 `false` 時停止翻頁 |
| `limit` | integer | 查詢 | 否 | 每頁返回條數，默認 `10`，範圍 `1~50` |
| `sort_type` | string | 查詢 | 否 | 排序方向，默認 `asc`：`asc` 為升序，`desc` 為降序 |
| `sort_id` | string | 查詢 | 否 | 排序字段，默認 `market_cap`：`market_cap` 為總市值，`valuation` 為當前估值，`forward_valuation` 為前瞻估值，`historical_percentile` 為歷史分位 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/valuation/plate-stocks?symbol=US.LIST2075&limit=2&valuation_type=1" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `stock_list` | object[] | 板塊成分股估值列表 |
| `stock_list[].symbol` | string | 股票代碼，格式 `MARKET.CODE`，如 `US.BOXL`、`HK.02621` |
| `stock_list[].name` | string | 股票英文名稱 |
| `stock_list[].sc_name` | string | 股票簡體中文名稱 |
| `stock_list[].tc_name` | string | 股票繁體中文名稱 |
| `stock_list[].valuation_val` | number | 當前估值數值（PE/PB/PS；無估值數據時省略） |
| `stock_list[].forward_value` | number | 前瞻估值數值（僅部分市場或 PE/PS 口徑提供，缺失時省略） |
| `stock_list[].valuation_percentile` | number | 歷史估值分位，百分數（範圍 `0~100`，如 `83.378016` 表示 `83.38%`；缺失時省略） |
| `stock_list[].market_cap` | number | 總市值，單位為標的市場計價貨幣元（缺失時省略） |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `total` | integer | 板塊成分股總數 |
| `has_more` | boolean | 是否還有下一頁 |
| `next_key` | string | 下一頁遊標；末頁返回 `"-1"` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "stock_list": [
      {
        "symbol": "US.BOXL",
        "name": "Boxlight",
        "sc_name": "Boxlight",
        "tc_name": "Boxlight",
        "valuation_val": -0.011,
        "forward_value": -0.034,
        "valuation_percentile": 99.9201915,
        "market_cap": 713903.186
      },
      {
        "symbol": "US.RIME",
        "name": "Algorhythm",
        "sc_name": "Algorhythm",
        "tc_name": "Algorhythm",
        "valuation_val": -0.019,
        "forward_value": -0.117,
        "valuation_percentile": 61.9318181,
        "market_cap": 2126746.907
      }
    ]
  },
  "pagination": {
    "total": 19,
    "has_more": true,
    "next_key": "2"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失、格式非法、枚舉值非法或 `limit` 超出 `1~50` 範圍 |
| -7 | invalid_symbol | 板塊代碼不存在 |
| -10 | no_data | 非行業板塊（如概念板塊、普通股、指數）或無成分股估值數據 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |
| -13 | quota_unavailable | 限頻服務暫不可用 |

## 說明

- 查詢指數成分股估值排行請使用[指數成分股估值](./valuation-index-stocks)，查詢單個標的估值歷史與分佈請使用[估值詳情](./valuation-detail)。
