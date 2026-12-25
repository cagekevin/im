---
title: 分析師一致預期
sidebar_position: 5
---

# 分析師一致預期

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/research/analyst-consensus`

獲取單個標的的分析師一致預期綜合評級、各檔評級佔比與目標價區間（平均、最高、最低目標價及預測人數），不支持返回逐條機構或分析師明細。無需實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `HK.00700`、`US.AAPL`，最長 32 字節 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/research/analyst-consensus" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `rating` | integer | 綜合評級，1~5 整數，數值越大越看多（`5` = 強烈買入）；無數據時省略 |
| `total` | integer | 覆蓋該標的的分析師總人數；無數據時省略 |
| `strong_buy` | number | 強烈買入評級佔比，以百分數表示（如 `80` 表示 80%）；當該檔未返回時省略 |
| `buy` | number | 買入評級佔比，以百分數表示（如 `20` 表示 20%）；當該檔未返回時省略 |
| `hold` | number | 持有評級佔比，以百分數表示（如 `12.5` 表示 12.5%）；當該檔未返回時省略 |
| `underperform` | number | 跑輸大盤評級佔比，以百分數表示（如 `5.882` 表示 5.882%）；當該檔未返回時省略 |
| `sell` | number | 賣出評級佔比，以百分數表示（如 `25` 表示 25%）；當該檔未返回時省略 |
| `average` | number | 平均目標價（按報告幣種計價的實際價格）；無目標價數據時省略 |
| `highest` | number | 最高目標價（按報告幣種計價的實際價格）；無目標價數據時省略 |
| `lowest` | number | 最低目標價（按報告幣種計價的實際價格）；無目標價數據時省略 |
| `num_of_target_analysts` | integer | 給出目標價預測的分析師人數（可能少於 `total`）；無目標價數據時省略 |
| `update_time` | integer | 評級數據更新時間，Unix 秒級時間戳；無數據時省略 |
| `update_time_str` | string | 評級數據更新日期，按標的市場本地時區格式化，格式 `yyyy-MM-dd`；無數據時省略 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "rating": 5,
    "total": 40,
    "strong_buy": 80,
    "buy": 20,
    "hold": 0,
    "underperform": 0,
    "sell": 0,
    "average": 616.01,
    "highest": 733,
    "lowest": 420,
    "num_of_target_analysts": 40,
    "update_time": 1795408127,
    "update_time_str": "2026-11-23"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 缺失、超過 32 字節或格式不符合 `MARKET.CODE` |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | 標的代碼在證券庫中不存在 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 支持港股、美股、A 股（`SH`/`SZ`）、日股、新加坡、加拿大、澳大利亞、韓國及馬來西亞（`BMS`）等市場正股。若標的暫無分析師覆蓋數據（如部分小盤股、ETF 或指數），接口仍返回 `ret_code: 0`，`data` 為空對象 `{}`。
- 當某一評級檔位佔比未在結果中出現（常見於 0% 檔位）或缺少目標價數據時，對應字段會直接省略而非填 `null`。
- 本接口 `rating` 採用 1~5 分制，不同於單個機構或分析師列表接口中的 1~3 分制（`1`=賣出、`2`=持有、`3`=買入）。逐機構/分析師評級彙總可使用 `GET /api/v1.0/quote/{symbol}/research/rating-summary`。
