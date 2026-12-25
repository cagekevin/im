---
title: 指數成分股估值
sidebar_position: 15
---

# 指數成分股估值

<Badge type="info" text="GET" /> `/api/v1.0/quote/valuation/index-stocks`

分頁獲取指數成分股的估值排行列表，支持按估值指標查詢、排序以及按所屬行業板塊過濾。單頁最多返回 50 條記錄，無估值覆蓋的指數返回 `-10 no_data`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 查詢 | 是 | 指數代碼，格式 `MARKET.CODE`，如 `HK.800000` |
| `valuation_type` | integer | 查詢 | 否 | 估值指標類型，默認 `1`：`1` 為 PE，`2` 為 PB，`3` 為 PS，`4` 為 ROE，`5` 為 PEG |
| `next_key` | string | 查詢 | 否 | 翻頁遊標，首頁留空；後續請求傳入上一次響應頂層 `pagination.next_key`，當 `pagination.has_more` 為 `false` 時停止翻頁 |
| `limit` | integer | 查詢 | 否 | 每頁返回條數，默認 `10`，最大 `50` |
| `sort_type` | integer | 查詢 | 否 | 排序方向，默認 `2`：`1` 為降序，`2` 為升序 |
| `sort_id` | integer | 查詢 | 否 | 排序字段，默認 `51`：`51` 為總市值，`52` 為當前估值，`53` 為前瞻估值，`54` 為歷史分位 |
| `filter_security` | string | 查詢 | 否 | 按板塊過濾成分股，傳入板塊代碼（如 `HK.LIST1003`）；不過濾時留空 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/valuation/index-stocks?symbol=HK.800000&limit=2&valuation_type=1" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `stock_list` | object[] | 指數成分股估值列表 |
| `stock_list[].symbol` | string | 股票代碼，格式 `MARKET.CODE`，如 `HK.00968` |
| `stock_list[].name` | string | 股票英文名稱 |
| `stock_list[].sc_name` | string | 股票簡體中文名稱 |
| `stock_list[].tc_name` | string | 股票繁體中文名稱 |
| `stock_list[].valuation_val` | number | 當前估值數值（PE/PB/PS/ROE/PEG；缺失時省略） |
| `stock_list[].forward_value` | number | 前瞻估值數值（缺失時省略） |
| `stock_list[].valuation_percentile` | number | 歷史估值分位，百分數（範圍 `0~100`，如 `93.7449228` 表示 `93.74%`；缺失時省略） |
| `stock_list[].market_cap` | number | 總市值，單位為標的市場計價貨幣元（缺失時省略） |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `total` | integer | 符合篩選條件的成分股總數 |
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
        "symbol": "HK.00968",
        "name": "XINYI SOLAR",
        "sc_name": "信义光能",
        "tc_name": "信義光能",
        "valuation_val": 101.47,
        "forward_value": 13.932,
        "valuation_percentile": 93.7449228,
        "market_cap": 15752775235.875
      },
      {
        "symbol": "HK.01044",
        "name": "HENGAN INT'L",
        "sc_name": "恒安国际",
        "tc_name": "恒安國際",
        "valuation_val": 8.671,
        "forward_value": 8.877,
        "valuation_percentile": 13.9723801,
        "market_cap": 24127300775.34
      }
    ]
  },
  "pagination": {
    "total": 95,
    "has_more": true,
    "next_key": "2"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失、格式非法、枚舉值非法或 `limit` 超過 `50` |
| -7 | invalid_symbol | 指數代碼或 `filter_security` 板塊代碼不存在 |
| -10 | no_data | 非指數標的、指數無估值覆蓋或過濾後無匹配成分股 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |
| -13 | quota_unavailable | 限頻服務暫不可用 |

## 說明

- 獲取 `filter_security` 可用的候選板塊列表請使用[指數所屬板塊](./valuation-index-stock-plates)。
- 查詢行業板塊成分股估值排行請使用[板塊估值成分股](./valuation-plate-stocks)，查詢單個標的估值歷史與分佈請使用[估值詳情](./valuation-detail)。
