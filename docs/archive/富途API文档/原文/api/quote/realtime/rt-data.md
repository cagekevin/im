---
title: 分時數據
sidebar_position: 5
---

# 分時數據

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/rt-data`

獲取單個標的當日按交易時段分組的分鐘級分時數據，包含各時段參考昨收價與成交量精度。需登錄且具備對應市場實時行情權限。僅支持當日交易時段，不含跨日曆史。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `HK.00700`、`US.AAPL`，最長 128 字符 |
| `request_section` | string | 查詢 | 否 | 請求的交易時段，默認 `NORMAL`，詳見下方 `request_section` 取值 |

**`request_section` 取值（請求時段）**

| 取值 | 說明 |
| --- | --- |
| `NORMAL` | 常規盤中時段（默認；港股自動包含暗盤） |
| `FULL` | 完整日內時段，含美股盤前與盤後（僅美股生效，不含夜盤） |
| `PREMARKET` | 美股盤前時段 |
| `AFTERHOURS` | 美股盤後時段 |
| `HK_DARK` | 港股暗盤時段 |
| `OVERNIGHT` | 美股夜盤時段 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/rt-data?request_section=NORMAL" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `section_list` | object[] | 按交易時段劃分的分時數據列表；非交易日或無數據時為空數組 `[]` |
| `section_list[].code` | string | 標的代碼，格式 `MARKET.CODE` |
| `section_list[].name` | string | 標的英文名稱 |
| `section_list[].sc_name` | string | 標的簡體中文名稱 |
| `section_list[].tc_name` | string | 標的繁體中文名稱 |
| `section_list[].trade_section` | string | 交易時段類型，詳見下方 `trade_section` 取值 |
| `section_list[].last_close` | number | 該時段的昨收或參考對比價，用於計算該段漲跌 |
| `section_list[].point_list` | object[] | 該時段的分鐘級數據點列表；無成交的空時段槽位僅含 `time` 字段 |
| `section_list[].point_list[].time` | integer | 數據點時間，Unix 毫秒時間戳 |
| `section_list[].point_list[].open` | number | 該分鐘開盤價；無成交數據時省略 |
| `section_list[].point_list[].high` | number | 該分鐘最高價；無成交數據時省略 |
| `section_list[].point_list[].low` | number | 該分鐘最低價；無成交數據時省略 |
| `section_list[].point_list[].cur_price` | number | 該分鐘收盤價（當前價）；無成交數據時省略 |
| `section_list[].point_list[].volume` | integer | 該分鐘成交量，已按 `10^volume_precision` 放大（實際成交量 = `volume / 10^volume_precision`）；無成交數據時省略 |
| `section_list[].point_list[].turnover` | number | 該分鐘成交額，以標的交易貨幣計價；無成交數據時省略 |
| `volume_precision` | integer | 成交量精度指數 `n`；普通股票通常為 `0`，加密貨幣（如 `CC.BTCUSD`）為 `3`；當 `section_list` 為空時可能省略 |

**`trade_section` 取值（交易時段類型）**

| 取值 | 含義 | 取值 | 含義 |
| --- | --- | --- | --- |
| `AUCTION` | 港股競價時段 | `US_REGULAR` | 美股常規交易時段 |
| `MORNING` | 港股早盤時段 | `DEFAULT` | 默認時段（常規市場） |
| `AFTERNOON` | 港股午盤時段 | `REGULAR` | 常規交易時段 |
| `NIGHT` | 夜市時段 | `US_INDEX_OPT_REGULAR` | 美股指數期權常規時段 |
| `US_PREMARKET` | 美股盤前時段 | `US_INDEX_OPT_GLOBAL` | 美股指數期權全球時段 |
| `US_AFTERHOURS` | 美股盤後時段 | `US_INDEX_OPT_CURB` | 美股指數期權尾盤時段 |
| `HK_DARK` | 港股暗盤時段 | `JP_INDEX_OPT_NIGHT` | 日股指數期權夜盤時段 |
| `FUT_PART1` | 期貨第一交易時段 | `JP_INDEX_OPT_REGULAR` | 日股指數期權常規時段 |
| `FUT_PART2` | 期貨第二交易時段 | `KR_REGULAR` | 韓股常規交易時段 |
| `STIB_AFTERHOURS` | 科創板盤後時段 | `KR_PREMARKET` | 韓股盤前時段 |
| `US_OVERNIGHT` | 美股夜盤時段 | `KR_AFTERHOURS` | 韓股盤後時段 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "section_list": [
      {
        "code": "HK.00700",
        "name": "TENCENT",
        "sc_name": "腾讯控股",
        "tc_name": "騰訊控股",
        "trade_section": "DEFAULT",
        "last_close": 344,
        "point_list": [
          {
            "time": 1795397400000,
            "open": 335,
            "high": 335,
            "low": 335,
            "cur_price": 335,
            "volume": 1205000,
            "turnover": 403675000
          },
          {
            "time": 1795397460000,
            "open": 335,
            "high": 341.4,
            "low": 335,
            "cur_price": 339.2,
            "volume": 1369200,
            "turnover": 464112520
          }
        ]
      }
    ],
    "volume_precision": 0
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式非法或 `request_section` 不在允許枚舉內 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | 標的代碼不存在 |
| -8 | unsupported | 不支持的市場前綴或標的品類（如美股期貨期權） |
| -9 | permission_denied | 未登錄，或缺少對應市場實時行情權限（含美股期貨 LV2） |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 支持港股、美股、A 股（`SH`/`SZ`/`BJ`）、新加坡、日本、韓國、澳大利亞、加拿大、馬來西亞（`BMS`）、外匯（`FX`）、環球指數（`GI`）、加密貨幣（`CC`）及事件合約（`KS`）等已註冊市場與品類；美股期貨需 LV2 權限，美股期貨期權暫不支持。
- 實際成交量計算公式為 `point_list[].volume / 10^volume_precision`。例如加密貨幣 `CC.BTCUSD` 返回 `volume_precision=3`、`volume=268` 時，表示實際成交 `0.268` 枚。
- 當日尚未開始的交易時段或無成交分鐘點，`point_list` 中對應分鐘條目可能僅返回 `time` 字段，省略價格、成交量與成交額字段。
