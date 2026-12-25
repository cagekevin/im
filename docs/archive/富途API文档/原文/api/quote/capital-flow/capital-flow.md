---
title: 資金流向（日內）
sidebar_position: 1
---

# 資金流向（日內）

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/capital-flow`

獲取標的當日分鐘級資金流入流出時間序列及最後有效時間。默認返回當日正常盤中時段（港股自動含暗盤），可通過 `section` 切換為完整時段、盤前或盤後。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `HK.00700`、`US.AAPL`、`CC.BTCUSD` |
| `section` | string | 查詢 | 否 | 交易時段，默認 `NORMAL`；詳見下方 `section` 取值 |

**`section` 取值**

| 取值 | 說明 |
| --- | --- |
| `NORMAL` | 正常盤中（默認；港股自動含暗盤） |
| `FULL` | 完整時段（含盤前、盤中與盤後） |
| `PREMARKET` | 僅盤前時段 |
| `AFTERHOURS` | 僅盤後時段 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/capital-flow" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `flow_list` | object[] | 分鐘級資金流向序列，按時間升序排列；無數據時為空數組 |
| `flow_list[].capital_flow_item_time` | integer | 數據時間，Unix 毫秒時間戳 |
| `flow_list[].in_flow` | number | 整體淨流入金額（正為淨流入，負為淨流出），單位為標的市場計價貨幣 |
| `flow_list[].super_in_flow` | number | 特大單淨流入金額，單位為標的市場計價貨幣 |
| `flow_list[].big_in_flow` | number | 大單淨流入金額，單位為標的市場計價貨幣 |
| `flow_list[].mid_in_flow` | number | 中單淨流入金額，單位為標的市場計價貨幣 |
| `flow_list[].sml_in_flow` | number | 小單淨流入金額，單位為標的市場計價貨幣 |
| `last_valid_time` | integer | 數據最後有效時間，Unix 毫秒時間戳；當日無數據時省略該字段 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "flow_list": [
      {
        "capital_flow_item_time": 1795397400000,
        "in_flow": 0,
        "super_in_flow": 0,
        "big_in_flow": 0,
        "mid_in_flow": 0,
        "sml_in_flow": 0
      },
      {
        "capital_flow_item_time": 1795397460000,
        "in_flow": 36377500,
        "super_in_flow": 24533580,
        "big_in_flow": -11056700,
        "mid_in_flow": 13561000,
        "sml_in_flow": 9339620
      }
    ],
    "last_valid_time": 1795406397000
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式錯誤或 `section` 不在枚舉範圍內 |
| -7 | invalid_symbol | 標的代碼不存在或未在證券庫中匹配到 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 支持 HK、US、SH、SZ、BJ、SG、JP、KR、BMS、AU、CA 市場的股票、ETF、REIT，以及加密貨幣（`CC.*`）。
- 指數、窩輪或停牌無數據的標的返回 `flow_list: []` 且省略 `last_valid_time`。
- 本接口僅返回當日數據，不包含主力淨流入和每點漲跌幅；歷史日/周/月級數據請使用[資金流向（歷史）](./capital-flow-history)，當日分檔累計快照請使用[資金分佈](./capital-distribution)。
