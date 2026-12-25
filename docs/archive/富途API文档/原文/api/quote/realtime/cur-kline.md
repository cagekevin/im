---
title: 當前 K 線
sidebar_position: 4
---

# 當前 K 線

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/cur-kline`

獲取單個標的距今最新的 N 根 K 線數據（1~370 條）。支持秒、分、日、周、月、季、年週期及復權、美股盤前盤後與夜盤開關。需登錄且具備對應市場實時行情權限。按指定日期區間查詢請使用歷史 K 線接口。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `HK.00700`、`US.AAPL`，最長 160 字符 |
| `num` | integer | 查詢 | 是 | 返回的 K 線條數，範圍 1~370 |
| `ktype` | integer | 查詢 | 否 | K 線類型，默認 `2`（日 K），詳見下方 `ktype` 取值 |
| `autype` | integer | 查詢 | 否 | 復權類型，默認 `1`（前復權，不含股息），詳見下方 `autype` 取值 |
| `extended_time` | integer | 查詢 | 否 | 美股盤前盤後與夜盤開關，默認 `0`，對美股秒 K 與分 K 生效，詳見下方 `extended_time` 取值 |
| `pred_side` | integer | 查詢 | 否 | 僅事件合約生效，默認 `0`，詳見下方 `pred_side` 取值；其他品類忽略 |

**`ktype` 取值（K 線類型）**

| 取值 | 週期 | 取值 | 週期 | 取值 | 週期 |
| --- | --- | --- | --- | --- | --- |
| `101` | 1 秒 | `1` | 1 分鐘 | `14` | 120 分鐘 |
| `105` | 5 秒 | `10` | 3 分鐘 | `29` | 180 分鐘 |
| `110` | 10 秒 | `6` | 5 分鐘 | `15` | 240 分鐘 |
| `115` | 15 秒 | `26` | 10 分鐘 | `2` | 日（默認） |
| `130` | 30 秒 | `7` | 15 分鐘 | `3` | 周 |
| `145` | 45 秒 | `8` | 30 分鐘 | `4` | 月 |
| `—` | — | `9` | 60 分鐘 | `11` | 季 |
| `—` | — | `—` | — | `5` | 年 |

**`autype` 取值（復權類型）**

| 取值 | 含義 |
| --- | --- |
| `0` | 不復權 |
| `1` | 前復權（不含股息，默認） |
| `2` | 後復權（不含股息） |
| `3` | 前復權（含股息） |
| `4` | 後復權（含股息） |

**`extended_time` 取值（盤前盤後與夜盤開關）**

| 取值 | 含義 |
| --- | --- |
| `0` | 僅常規交易時段（默認） |
| `1` | 含盤前與盤後時段（對美股秒 K 與分 K 生效） |
| `2` | 含夜盤時段（對美股秒 K 與分 K 生效） |

**`pred_side` 取值（事件合約方向）**

| 取值 | 含義 |
| --- | --- |
| `0` | 按 `symbol` 原樣查詢（默認） |
| `1` | 解析為 YES 子合約 |
| `2` | 解析為 NO 子合約（即使代碼已帶 `.YES`/`.NO` 後綴也以 `pred_side` 為準） |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/cur-kline?num=2&ktype=2&autype=1" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `kline_list` | object[] | K 線數據列表，按時間升序排列；無數據時為空數組 |
| `kline_list[].code` | string | 標的代碼，格式 `MARKET.CODE` |
| `kline_list[].name` | string | 標的英文名稱 |
| `kline_list[].sc_name` | string | 標的簡體中文名稱 |
| `kline_list[].tc_name` | string | 標的繁體中文名稱 |
| `kline_list[].time_key` | integer | K 線時間，Unix 毫秒時間戳 |
| `kline_list[].date` | integer | K 線日期，`YYYYMMDD` 整數（秒 K 與分 K 為所屬交易日，日 K 及以上為市場本地日期） |
| `kline_list[].open_price` | number | 開盤價 |
| `kline_list[].close_price` | number | 收盤價（盤中最新一根為當前最新價） |
| `kline_list[].high_price` | number | 最高價 |
| `kline_list[].low_price` | number | 最低價 |
| `kline_list[].volume` | integer | 成交量；股票、基金、期貨、期權等以股/份/張為單位，加密貨幣等高精度品類按後端精度放大 |
| `kline_list[].turnover` | number | 成交額，以標的交易貨幣計價 |
| `kline_list[].last_close_price` | number | 昨收價 |
| `kline_list[].pe` | number | 市盈率（PE）；無數據或非適用標的為 `0` |
| `kline_list[].change_rate` | number | 漲跌幅百分數（如 `20` 表示 `20%`），公式 `(close_price - last_close_price) / last_close_price × 100`；`last_close_price` 為 `0` 時返回 `0` |
| `kline_list[].turnover_rate` | number | 換手率小數比率（如 `0.00243` 表示 `0.243%`）；無數據或非適用標的為 `0` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "kline_list": [
      {
        "code": "HK.00700",
        "name": "TENCENT",
        "sc_name": "腾讯控股",
        "tc_name": "騰訊控股",
        "time_key": 1780416000000,
        "date": 20260603,
        "open_price": 484,
        "close_price": 466.4,
        "high_price": 484,
        "low_price": 461.6,
        "last_close_price": 481.6,
        "volume": 49104320,
        "turnover": 22994821512,
        "turnover_rate": 0.00539,
        "pe": 17.083,
        "change_rate": -3.1561461794019934
      },
      {
        "code": "HK.00700",
        "name": "TENCENT",
        "sc_name": "腾讯控股",
        "tc_name": "騰訊控股",
        "time_key": 1780502400000,
        "date": 20260604,
        "open_price": 462.6,
        "close_price": 459,
        "high_price": 468.6,
        "low_price": 454.8,
        "last_close_price": 466.4,
        "volume": 29053909,
        "turnover": 13328580540,
        "turnover_rate": 0.00319,
        "pe": 16.812,
        "change_rate": -1.5866209262435675
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 必填參數缺失、標的代碼格式非法或參數超出允許範圍/枚舉 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | 標的代碼不存在 |
| -8 | unsupported | 不支持的市場前綴或標的品類（如美股期貨期權） |
| -9 | permission_denied | 未登錄，或缺少對應市場實時行情權限（含美股期貨 LV2） |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 支持港股、美股、A 股（`SH`/`SZ`/`BJ`）、新加坡、日本、韓國、澳大利亞、加拿大、馬來西亞（`BMS`）、外匯（`FX`）、環球指數（`GI`）、加密貨幣（`CC`）及事件合約（`KS`）等已註冊市場；秒 K 覆蓋股票、場內基金、信託、期貨與期權（期權秒 K 主要支持 `110`/`115`/`130`）。
- `extended_time=1`（盤前盤後）和 `extended_time=2`（常規+夜盤）對美股秒 K 和全部週期分 K 均生效；日 K 及以上週期和非美股市場會忽略該參數。
- 注意區分比率與百分數單位：`turnover_rate` 為小數比率（如 `0.00539` 表示 `0.539%`），`change_rate` 為百分數（如 `-3.156` 表示 `-3.156%`）。
- 本接口不返回 `volume_precision` 字段；對於加密貨幣等成交量按精度放大的品類（如 `CC.BTCUSD` 按 `10^3` 縮放），可通過歷史 K 線接口確認 `volume_precision`。
