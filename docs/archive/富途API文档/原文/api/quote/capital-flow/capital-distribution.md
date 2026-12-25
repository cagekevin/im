---
title: 資金分佈
sidebar_position: 3
---

# 資金分佈

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/capital-distribution`

獲取標的當日按訂單大小分檔的累計資金流入流出分佈及數據更新時間。僅返回當日累計快照，不含時間序列；當日無成交時各檔位為 0。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `US.AAPL`、`HK.00700`、`CC.BTCUSD` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.AAPL/capital-distribution" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `capital_in_super` | number | 特大單累計流入金額，單位為標的市場計價貨幣 |
| `capital_in_big` | number | 大單累計流入金額，單位為標的市場計價貨幣 |
| `capital_in_mid` | number | 中單累計流入金額，單位為標的市場計價貨幣 |
| `capital_in_small` | number | 小單累計流入金額，單位為標的市場計價貨幣 |
| `capital_out_super` | number | 特大單累計流出金額，單位為標的市場計價貨幣 |
| `capital_out_big` | number | 大單累計流出金額，單位為標的市場計價貨幣 |
| `capital_out_mid` | number | 中單累計流出金額，單位為標的市場計價貨幣 |
| `capital_out_small` | number | 小單累計流出金額，單位為標的市場計價貨幣 |
| `update_time` | integer | 數據更新時間，Unix 毫秒時間戳 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "capital_in_super": 108474758.99,
    "capital_in_big": 601649960.715,
    "capital_in_mid": 651771648.604,
    "capital_in_small": 1285149778.431,
    "capital_out_super": 186364579.34,
    "capital_out_big": 568158696.378,
    "capital_out_mid": 569821207.875,
    "capital_out_small": 1194220058.622,
    "update_time": 1795222767000
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 缺失或不符合 `MARKET.CODE` 格式 |
| -7 | invalid_symbol | 標的代碼不存在或未在證券庫中匹配到 |
| -10 | no_data | 標的當前無資金分佈數據（例如指數、窩輪或當日無交易） |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 支持 HK、US、SH、SZ、BJ、SG、JP、KR、BMS、AU、CA 市場的股票、ETF、REIT，以及加密貨幣（`CC.*`）。
- 指數、窩輪、期權、期貨或停牌/當日無交易的標的會返回 `-10 no_data`。
- 淨流入可由 `capital_in_* - capital_out_*` 計算；如需分鐘級時間序列請使用[資金流向（日內）](./capital-flow)，如需歷史日/周/月級數據請使用[資金流向（歷史）](./capital-flow-history)。
