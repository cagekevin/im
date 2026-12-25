---
title: 組合期權策略
sidebar_position: 7
---

# 組合期權策略

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/option-strategy`

按標的、策略類型和到期日查詢組合期權列表，每項為一套完整組合，認購與認沽組合分別返回。支持美股（含美股指數期權）和港股正股/ETF 期權；港股指數、日股及其他市場不支持。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 期權標的代碼，支持美股或港股正股/ETF（美股可為指數），格式 `MARKET.CODE`，不超過 32 字節，如 `US.AAPL` / `HK.00700` |
| `strategy` | integer | 查詢 | 是 | 組合策略類型，港股不支持 `2` 與 `8`，可選值見下方說明 |
| `expire_time` | string | 查詢 | 是 | 近月到期日，格式 `yyyy-MM-dd`，如 `2026-11-20` |
| `far_expire_time` | string | 查詢 | 否 | 遠月到期日，格式 `yyyy-MM-dd`；`CalendarSpread(15)` 與 `DiagonalSpread(16)` 必填且須晚於 `expire_time` |
| `spread` | number | 查詢 | 否 | 價差（實際價格，範圍 `0~9223372036`）；策略 `4/7/8/9/11/13/14/16` 必填（不傳返回 `-5`），可先調用組合期權價差接口獲取 |
| `index_option_type` | integer | 查詢 | 否 | 美股指數期權類型，僅美股指數標的需傳（1000~1024，不支持 SPX/NDX），普通正股不傳；港指不支持組合策略，勿傳 1~5 |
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
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.AAPL/option-strategy?strategy=2&expire_time=2026-11-20" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `combo_list` | object[] | 匹配的組合期權列表，每項為一套完整組合；無匹配組合時為空數組 |
| `combo_list[].strategy` | integer | 組合策略類型，取值同入參 `strategy` |
| `combo_list[].legs` | object[] | 組合腿列表；不含買賣方向與數量，詢價或分析時由調用方指定 |
| `combo_list[].legs[].code` | string | 腿代碼，如期權 `US.AAPL261120C100000` 或正股 `US.AAPL` |
| `combo_list[].legs[].instrument` | string | 腿品類：`OPTION`（期權合約）或 `STOCK`（標的正股，僅 `Covered` 與 `Collar` 會在期權腿前補齊正股腿） |
| `combo_list[].legs[].strike_price` | number | 行權價（實際價格）；`STOCK` 正股腿省略該字段 |
| `combo_list[].legs[].option_standard_type` | string | 期權規格類型：`STANDARD`、`NON_STANDARD` 或 `N/A`；`STOCK` 正股腿省略該字段 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "combo_list": [
      {
        "strategy": 2,
        "legs": [
          {
            "code": "US.AAPL",
            "instrument": "STOCK"
          },
          {
            "code": "US.AAPL261120C100000",
            "instrument": "OPTION",
            "strike_price": 100,
            "option_standard_type": "STANDARD"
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
| -3 | invalid_parameter | 參數缺失、格式或枚舉值不合法（如 `index_option_type` 不在 `1000~1024` 內），或 `CalendarSpread(15)` / `DiagonalSpread(16)` 未傳 `far_expire_time` 或遠月日期不晚於近月 |
| -5 | backend_biz_error | 需傳 `spread` 的策略（`4/7/8/9/11/13/14/16`）未傳 `spread` |
| -7 | invalid_symbol | `symbol` 在證券庫中不存在 |
| -8 | unsupported | 不支持的市場（僅支持 US 與 HK）、傳入港股指數代碼，或港股請求 `Covered(2)` / `Collar(8)` |
| -11 | rate_limited | 觸發接口限頻，可按 `Retry-After` 響應頭等待後再次請求 |

## 說明

- 返回的腿列表不包含 `side` 與 `quantity`；調用組合期權詢價或盈虧分析接口時，需自行指定每條腿的買賣方向與數量。
- 當該到期日在當前 `filter_standard` 條件下沒有匹配合約時，接口返回 `ret_code: 0` 且 `combo_list` 為空數組。
