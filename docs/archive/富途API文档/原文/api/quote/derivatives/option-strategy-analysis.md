---
title: 組合期權盈虧分析
sidebar_position: 22
---

# 組合期權盈虧分析

<Badge type="info" text="POST" /> `/api/v1.0/quote/option-strategy-analysis`

對調用方給定的一組期權組合腿進行到期盈虧分析，返回最大盈利、最大虧損、盈虧平衡點、盈利概率、權利金、剩餘天數和標的現價。支持美股（含美股指數期權）與港股期權合約，需要登錄且具備對應市場實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `combo_list` | object[] | 請求體 | 是 | 組合列表，每次固定傳 1 組；組內至少包含 1 條期權腿，可附帶最多 1 條同標的股腿 |
| `combo_list[].legs` | object[] | 請求體 | 是 | 組合腿列表，至少包含 1 項 |
| `combo_list[].legs[].code` | string | 請求體 | 是 | 腿代碼，格式 `MARKET.CODE`，不超過 64 字節，如 `US.AAPL261127C340000` 或 `US.AAPL` |
| `combo_list[].legs[].side` | string | 請求體 | 是 | 買賣方向：`BUY`（買）或 `SELL`（賣） |
| `combo_list[].legs[].quantity` | integer | 請求體 | 是 | 數量，正整數（最小 1）；期權為張數，正股為股數 |
| `strategy` | integer | 請求體 | 否 | 策略類型，未傳時默認按 `100`（Customize）分析，可選值見下方說明 |

**`strategy` 取值**

| 值 | 含義 |
| --- | --- |
| `1` | SingleOption |
| `2` | CoveredCall |
| `3` | ProtectivePut |
| `4` | SpreadCall |
| `5` | SpreadPut |
| `6` | Straddle |
| `7` | Strangle |
| `8` | Collar |
| `9` | ButterflyCall |
| `10` | ButterflyPut |
| `11` | CondorCall |
| `12` | CondorPut |
| `13` | IronButterfly |
| `14` | IronCondor |
| `15` | CalendarSpread |
| `16` | DiagonalSpread |
| `100` | Customize |

## 請求示例

```bash
curl -s -X POST "https://webapi.futunn.com/api/v1.0/quote/option-strategy-analysis" \
  -H "Authorization: Bearer <AccessToken>" \
  -H "Content-Type: application/json" \
  -d '{"combo_list":[{"legs":[{"code":"US.AAPL261127C340000","side":"BUY","quantity":1},{"code":"US.AAPL261127P340000","side":"BUY","quantity":1}]}],"strategy":6}'
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `legs` | object[] | 回顯的請求腿列表 |
| `legs[].code` | string | 腿代碼 |
| `legs[].side` | string | 買賣方向：`BUY` 或 `SELL` |
| `legs[].quantity` | integer | 數量；期權為張數，正股為股數 |
| `strategy` | integer | 實際用於分析的策略類型，未傳時為 `100` |
| `break_even_points` | number[] | 盈虧平衡點價格列表（標的達到該價格時組合到期盈虧為 0，單位為標的價格幣種）；無盈虧平衡點時為空數組 |
| `max_profit` | number | 最大盈利金額（按合約張數與乘數折算後的標的幣種金額）；盈利無上限時為 `null` |
| `max_loss` | number | 最大虧損金額（有符號負數或 0，按合約張數與乘數折算後的標的幣種金額，如 `-1305`）；虧損無下限時為 `null` |
| `profit_probability` | number | 盈利概率，取值範圍 0~1（如 `0.381259624` 表示約 38.13%） |
| `underlying_price` | string | 計算時使用的標的現價（數字字符串，實際價格） |
| `premium` | string | 組合內期權的淨權利金總額（數字字符串，按合約張數與乘數折算後的標的幣種金額；正數表示淨支出，負數表示淨收入）；自定義組合價或部分含正股策略下可能省略 |
| `days_to_expiry` | integer | 距到期日剩餘自然日天數 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "legs": [
      {
        "code": "US.AAPL261127C340000",
        "side": "BUY",
        "quantity": 1
      },
      {
        "code": "US.AAPL261127P340000",
        "side": "BUY",
        "quantity": 1
      }
    ],
    "strategy": 6,
    "break_even_points": [
      326.95,
      353.05
    ],
    "max_profit": null,
    "max_loss": -1305,
    "profit_probability": 0.381259624,
    "underlying_price": "343.6",
    "premium": "1305",
    "days_to_expiry": 4
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 請求體不合法、`combo_list` 不滿足 1 組、缺少期權腿、包含多條正股腿、各腿標的不一致或參數超出範圍 |
| -7 | invalid_symbol | 腿代碼在證券庫中不存在 |
| -8 | unsupported | 僅支持 US 與 HK 市場期權及對應標的正股 |
| -9 | permission_denied | 未登錄或無對應市場實時期權行情權限 |
| -10 | no_data | 數據不足，無法計算策略盈虧 |
| -11 | rate_limited | 觸發接口限頻，可按 `Retry-After` 響應頭等待後再次請求 |

## 說明

- 一次請求僅分析一組策略；如需批量查詢組合實時報價（含買賣一檔），請調用組合期權詢價接口。
- 本接口不返回損益曲線及組合 Greeks（Delta / Theta 等）。
