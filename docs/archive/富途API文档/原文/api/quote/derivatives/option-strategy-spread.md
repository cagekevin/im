---
title: 組合期權價差
sidebar_position: 8
---

# 組合期權價差

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/option-strategy-spread`

查詢指定標的、策略類型和到期日下的可用價差列表及默認價差，用於後續調用組合期權策略接口。支持美股（含美股指數期權）和港股正股/ETF 期權；港股指數、日股及其他市場不支持。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 期權標的代碼，支持美股或港股正股/ETF（美股可為指數），格式 `MARKET.CODE`，不超過 32 字節，如 `US.AAPL` / `HK.00700` |
| `strategy` | integer | 查詢 | 是 | 組合策略類型，取值同組合期權策略接口，港股不支持 `2` 與 `8`，可選值見下方說明 |
| `expire_time` | string | 查詢 | 是 | 近月到期日，格式 `yyyy-MM-dd`，如 `2026-11-20` |
| `far_expire_time` | string | 查詢 | 否 | 遠月到期日，格式 `yyyy-MM-dd`；`CalendarSpread(15)` 與 `DiagonalSpread(16)` 必填且須晚於 `expire_time` |
| `index_option_type` | integer | 查詢 | 否 | 美股指數期權類型，僅美股指數標的需傳（1000~1024，不支持 SPX/NDX），普通正股不傳；港指沒有組合策略，勿傳 1~5 |
| `filter_standard` | string | 查詢 | 否 | 按標準或非標準期權過濾，默認 `ALL`：`ALL`（全部）、`STANDARD`（僅標準期權）、`NON_STANDARD`（僅非標準期權） |

**`strategy` 取值**

| 值 | 含義 |
| --- | --- |
| `1` | SingleOption |
| `2` | Covered（港股不支持） |
| `4` | Spread |
| `6` | Straddle |
| `7` | Strangle |
| `8` | Collar（港股不支持） |
| `9` | Butterfly |
| `11` | Condor |
| `13` | IronButterfly |
| `14` | IronCondor |
| `15` | CalendarSpread |
| `16` | DiagonalSpread |
| `100` | Customize |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.AAPL/option-strategy-spread?strategy=4&expire_time=2026-11-20" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `spread_list` | number[] | 可用價差列表（實際價格）；無匹配合約時為空數組 |
| `default_spread` | number | 默認推薦價差（實際價格）；無匹配到期日時省略，無需價差的策略可能返回 `0` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "spread_list": [
      2.5,
      5,
      7.5
    ],
    "default_spread": 10
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失、格式或枚舉值不合法（如 `index_option_type` 不在 `1000~1024` 內），或 `CalendarSpread(15)` / `DiagonalSpread(16)` 未傳 `far_expire_time` 或遠月日期不晚於近月 |
| -7 | invalid_symbol | `symbol` 在證券庫中不存在 |
| -8 | unsupported | 不支持的市場（僅支持 US 與 HK）、傳入港股指數代碼，或港股請求 `Covered(2)` / `Collar(8)` |
| -11 | rate_limited | 觸發接口限頻，可按 `Retry-After` 響應頭等待後再次請求 |
