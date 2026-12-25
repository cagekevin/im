---
title: 逐筆成交
sidebar_position: 6
---

# 逐筆成交

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/rt-ticker`

獲取單個標的的最新 N 筆逐筆成交明細（1~750 筆），包含成交價、成交量、成交額、買賣方向、成交類型與所在交易時段。需登錄且具備對應市場實時行情權限。不支持按時間區間篩選。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `HK.00700`、`US.AAPL`，最長 128 字符 |
| `num` | integer | 查詢 | 否 | 返回最新逐筆成交條數，默認 `500`，範圍 1~750 |
| `period` | string[] | 查詢 | 否 | 按逐筆交易時段篩選，最多 4 項；傳入多值時重複同名參數（如 `?period=BEFORE&period=AFTER`），詳見下方 `period` 取值 |

**`period` 取值（逐筆時段篩選）**

| 取值 | 說明 |
| --- | --- |
| `NORMAL` | 盤中常規時段 |
| `BEFORE` | 美股盤前時段 |
| `AFTER` | 美股盤後時段 |
| `OVERNIGHT` | 美股夜盤時段 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/rt-ticker?num=3" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `code` | string | 標的代碼，格式 `MARKET.CODE` |
| `name` | string | 標的英文名稱 |
| `sc_name` | string | 標的簡體中文名稱 |
| `tc_name` | string | 標的繁體中文名稱 |
| `last_close` | number | 昨收價 |
| `ticker_list` | object[] | 逐筆成交列表，按成交時間倒序排列；無成交記錄時可能為 `null` |
| `ticker_list[].sequence` | integer | 逐筆成交唯一遞增序號，可用於增量去重 |
| `ticker_list[].time` | integer | 成交時間，Unix 毫秒時間戳 |
| `ticker_list[].price` | number | 成交價；事件合約返回對應方向（YES 或 NO）的成交價 |
| `ticker_list[].volume` | number | 成交量；普通品類按 `10^volume_precision` 放大（通常 `volume_precision=0`，單位為股/張），加密貨幣、事件合約與永續合約已返回實際數量（可為小數） |
| `ticker_list[].turnover` | number | 成交額，以標的交易貨幣計價的實際金額，無需再按 `volume_precision` 縮放 |
| `ticker_list[].ticker_direction` | string | 買賣主動方向，詳見下方 `ticker_direction` 取值 |
| `ticker_list[].pred_side` | string | 事件合約逐筆方向，詳見下方 `pred_side` 取值；非買賣方向 |
| `ticker_list[].tick_type` | string | 兼容保留字段（當前與 `ticker_direction` 同源映射：`BUY`→`AUTO_MATCH`、`SELL`→`LATE`、`NEUTRAL`→`NON_AUTO_MATCH`、`UNKNOWN`→`UNKNOWN`），請勿用於區分自動對盤、延遲、競價或碎股等成交方式；判斷買賣方向請使用 `ticker_direction`，交易所成交條件請讀取 `trade_type` |
| `ticker_list[].period_type` | string | 逐筆所在時段，取值：`NORMAL`（盤中）、`BEFORE`（盤前）、`AFTER`（盤後）、`OVERNIGHT`（夜盤） |
| `ticker_list[].trade_type` | string | 交易所成交條件碼（ASCII 字符串，可能包含多個字符，如美股 `P` 表示前參考價成交（Prior Reference Price）、`T` 表示盤前/盤後延伸時段成交（Form-T），以及 `CO` 等多字符代碼）；判斷交易時段請讀取 `period_type`。港股與 A 股常見為空格 `" "` 或空串 |
| `volume_precision` | integer | 普通品類的成交量精度指數 `n`（實際成交量 = `volume / 10^n`，普通股票通常為 `0`）；加密貨幣（如 `CC.BTCUSD` 返回 `9`）、事件合約與永續合約的 `volume` 已為實際數量，無需再除 |

**`ticker_direction` 取值（買賣方向）**

| 取值 | 說明 |
| --- | --- |
| `BUY` | 主動買入 |
| `SELL` | 主動賣出 |
| `NEUTRAL` | 中性盤（無法判定主動方向） |
| `UNKNOWN` | 未知 |

**`pred_side` 取值（事件合約方向）**

| 取值 | 說明 |
| --- | --- |
| `NONE` | 非事件合約或事件合約彙總 |
| `YES` | YES 方向逐筆 |
| `NO` | NO 方向逐筆 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "code": "HK.00700",
    "name": "TENCENT",
    "sc_name": "腾讯控股",
    "tc_name": "騰訊控股",
    "last_close": 344,
    "ticker_list": [
      {
        "sequence": 7711211758144239853,
        "time": 1795406397044,
        "price": 337.8,
        "volume": 100,
        "turnover": 33780,
        "ticker_direction": "BUY",
        "pred_side": "NONE",
        "tick_type": "AUTO_MATCH",
        "period_type": "NORMAL",
        "trade_type": " "
      },
      {
        "sequence": 7711211753849272555,
        "time": 1795406396206,
        "price": 337.6,
        "volume": 100,
        "turnover": 33760,
        "ticker_direction": "SELL",
        "pred_side": "NONE",
        "tick_type": "LATE",
        "period_type": "NORMAL",
        "trade_type": " "
      }
    ],
    "volume_precision": 0
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式非法、`num` 超出 1~750 或 `period` 不在允許枚舉內 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | 標的代碼不存在 |
| -8 | unsupported | 不支持的市場前綴或標的品類（如美股期貨期權） |
| -9 | permission_denied | 未登錄，或缺少對應市場實時行情權限（含美股期貨 LV2） |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 支持港股、美股、A 股（`SH`/`SZ`/`BJ`）、新加坡、日本、韓國、澳大利亞、加拿大、馬來西亞（`BMS`）、加密貨幣（`CC`）及事件合約（`KS`）等已註冊市場與品類；美股期貨需 LV2 權限，美股期貨期權暫不支持。
- 加密貨幣（如 `CC.BTCUSD`）、事件合約與永續合約的 `ticker_list[].volume` 已輸出實際成交數量（如 `0.04781`），此時即使 `volume_precision` 返回非零（如 `9`），也不應再除以 `10^volume_precision`。
- 逐筆成交僅返回最新 `num` 筆記錄，不支持按起始時間或歷史窗口翻頁篩選。
