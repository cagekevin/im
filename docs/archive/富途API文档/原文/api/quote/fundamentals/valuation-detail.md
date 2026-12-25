---
title: 估值詳情
sidebar_position: 13
---

# 估值詳情

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/valuation/detail`

獲取個股或指數的估值指標（PE/PB/PS）、歷史估值走勢、市場估值分佈、所屬行業板塊估值分佈及盈利與市值增長率對比。正股返回完整四部分數據；指數僅返回 `trend` 與成分股 `market_distribution`，無估值覆蓋的證券返回零值或空結構。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 證券代碼，格式 `MARKET.CODE`，如 `HK.00700`（正股）或 `HK.800000`（指數） |
| `valuation_type` | integer | 查詢 | 否 | 估值指標類型，默認 `1`：`1` 為 PE，`2` 為 PB，`3` 為 PS |
| `interval_type` | integer | 查詢 | 否 | 歷史走勢時間跨度，默認 `3`：`1` 為 3 個月，`2` 為 6 個月，`3` 為 1 年，`4` 為 3 年，`5` 為 2019 年 5 月至今，`6` 為 5 年，`7` 為 10 年，`8` 為 2 年，`9` 為 20 年，`10` 為 30 年 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/valuation/detail?valuation_type=1&interval_type=3" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `valuation_type` | integer | 估值類型，與入參一致（`1` 為 PE，`2` 為 PB，`3` 為 PS） |
| `last_update_time` | integer | 數據最後更新時間，Unix 秒級時間戳（無估值覆蓋的指數省略） |
| `last_update_time_str` | string | 數據最後更新時間字符串，標的市場時區，格式 `yyyy-MM-dd HH:mm:ss`（無估值覆蓋的指數省略） |
| `trend` | object | 所選時間跨度的估值走勢及統計指標；無估值覆蓋的指數省略 |
| `trend.current_value` | number | 當前估值數值（無數據時為 `0`） |
| `trend.average_value` | number | 所選時間區間內的估值均值（無數據時為 `0`） |
| `trend.avg_minus_1_stddev` | number | 區間均值減 1 倍標準差（無數據時為 `0`） |
| `trend.avg_plus_1_stddev` | number | 區間均值加 1 倍標準差（無數據時為 `0`） |
| `trend.forward_value` | number | 前瞻估值數值（僅非指數標的返回；指數不返回該字段） |
| `trend.valuation_percentile` | number | 當前估值在所選區間內的歷史分位，百分數（範圍 `0~100`，如 `5.69` 表示 `5.69%`；無數據時為 `0`） |
| `trend.historical_items` | object[] | 歷史估值走勢數據點列表，按時間升序排列；無數據時為空數組 |
| `trend.historical_items[].time` | integer | 數據日期，Unix 秒級時間戳 |
| `trend.historical_items[].time_str` | string | 數據日期字符串，標的市場時區，格式 `yyyy-MM-dd` |
| `trend.historical_items[].value` | number | 該日標的估值數值 |
| `trend.historical_items[].plate_value` | number | 該日所屬行業板塊平均估值（僅非指數標的返回，無板塊數據時為 `0`；指數不返回該字段） |
| `market_distribution` | object | 市場或指數成分股估值分佈統計；無分佈數據時為空對象 `{}` |
| `market_distribution.sections` | object[] | 各估值區間分佈桶列表（非指數標的為全市場樣本統計，指數為成分股估值分佈） |
| `market_distribution.sections[].start` | number | 區間下限（`start` 與 `end` 均為 `0` 表示負值或未歸類區間） |
| `market_distribution.sections[].end` | number | 區間上限（`0` 表示無上限或未歸類區間） |
| `market_distribution.sections[].number` | integer | 落入該估值區間的證券數量 |
| `market_distribution.total` | integer | 納入有效區間統計的證券樣本總數 |
| `market_distribution.ranking` | integer | 當前標的在所屬市場中的估值排名（僅非指數標的返回；無排名時為 `0`） |
| `market_distribution.average_value` | number | 所屬市場估值均值（僅非指數標的返回） |
| `market_distribution.median_value` | number | 所屬市場估值中位數（僅非指數標的返回） |
| `plate_distribution` | object | 所屬行業板塊平均估值、排名及成分股對比；指數或無所屬板塊的標的返回空對象 `{}` 或省略 |
| `plate_distribution.plate` | string | 所屬行業板塊代碼，格式 `MARKET.CODE`，如 `HK.LIST23363` |
| `plate_distribution.plate_name` | string | 所屬行業板塊英文名稱 |
| `plate_distribution.plate_sc_name` | string | 所屬行業板塊簡體中文名稱 |
| `plate_distribution.plate_tc_name` | string | 所屬行業板塊繁體中文名稱 |
| `plate_distribution.plate_average_value` | number | 所屬行業板塊平均估值 |
| `plate_distribution.plate_ranking` | integer | 當前標的在所屬行業板塊內的估值排名 |
| `plate_distribution.plate_stock_item_count` | integer | 所屬行業板塊成分股數量 |
| `plate_distribution.stock_items` | object[] | 同行業板塊成分股估值列表 |
| `plate_distribution.stock_items[].symbol` | string | 成分股代碼，格式 `MARKET.CODE` |
| `plate_distribution.stock_items[].name` | string | 成分股英文名稱 |
| `plate_distribution.stock_items[].sc_name` | string | 成分股簡體中文名稱 |
| `plate_distribution.stock_items[].tc_name` | string | 成分股繁體中文名稱 |
| `plate_distribution.stock_items[].value` | number | 成分股當前估值數值 |
| `plate_distribution.stock_items[].market_cap` | number | 成分股總市值，單位為標的市場計價貨幣元 |
| `profit_growth_rate` | object | 盈利或營收增速與市值增長倍數對比；指數返回空對象 `{}`，無財報數據的標的返回零值與空列表 |
| `profit_growth_rate.financial_ttm_multiple` | number | 統計週期內財務 TTM 指標增長倍數（無數據時為 `0`） |
| `profit_growth_rate.market_cap_multiple` | number | 統計週期內總市值增長倍數（無數據時為 `0`） |
| `profit_growth_rate.year_count` | integer | 統計覆蓋年數（無數據時為 `0`） |
| `profit_growth_rate.conclusion_detailed` | string | 估值結論英文說明（固定返回英文文本；無數據時為空串） |
| `profit_growth_rate.profit_data` | object[] | 各報告期財務指標與市值倍數明細列表；末項通常為虛擬 `"Current"` 當前點 |
| `profit_growth_rate.profit_data[].financial_year` | integer | 財報年份（虛擬 `"Current"` 點為 `0`） |
| `profit_growth_rate.profit_data[].financial_quarter` | integer | 財報季度（`1~4`，`4` 表示年報；虛擬 `"Current"` 點為 `0`） |
| `profit_growth_rate.profit_data[].period_str` | string | 報告期標籤，如 `"2021/FY"`、`"2024/Q2"`，虛擬當前點為 `"Current"` |
| `profit_growth_rate.profit_data[].report_date` | integer | 報告期截止日期，Unix 秒級時間戳 |
| `profit_growth_rate.profit_data[].report_date_str` | string | 報告期截止日期字符串，標的市場時區，格式 `yyyy-MM-dd` |
| `profit_growth_rate.profit_data[].market_cap_multiple` | number | 該報告期相對基期的市值倍數 |
| `profit_growth_rate.profit_data[].finance_data_multiple` | number | 該報告期相對基期的財務指標倍數（虛擬 `"Current"` 點為 `0`） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "valuation_type": 1,
    "last_update_time": 1795415328,
    "last_update_time_str": "2026-11-23 14:28:48",
    "trend": {
      "current_value": 11.331,
      "average_value": 17.605,
      "avg_minus_1_stddev": 14.039,
      "avg_plus_1_stddev": 21.171,
      "forward_value": 10.907,
      "valuation_percentile": 0.406504,
      "historical_items": [
        {
          "time": 1763913600,
          "time_str": "2025-11-24",
          "value": 23.927,
          "plate_value": 23.881
        },
        {
          "time": 1764000000,
          "time_str": "2025-11-25",
          "value": 23.947,
          "plate_value": 23.917
        }
      ]
    },
    "market_distribution": {
      "sections": [
        {
          "start": 0,
          "end": 5,
          "number": 292
        },
        {
          "start": 5,
          "end": 10,
          "number": 445
        }
      ],
      "total": 1501,
      "ranking": 824,
      "average_value": 9.365,
      "median_value": 10.172
    },
    "plate_distribution": {
      "plate": "HK.LIST23363",
      "plate_name": "Digital Solution Services",
      "plate_sc_name": "数码解决方案服务",
      "plate_tc_name": "數碼解決方案服務",
      "plate_average_value": 11.584,
      "plate_ranking": 5,
      "plate_stock_item_count": 21,
      "stock_items": [
        {
          "symbol": "HK.06636",
          "name": "EXTREME VISION",
          "sc_name": "极视角",
          "tc_name": "極視角",
          "value": -159.222,
          "market_cap": 8090344201.95
        },
        {
          "symbol": "HK.01037",
          "name": "MAXNERVA TECH",
          "sc_name": "云智汇科技",
          "tc_name": "雲智匯科技",
          "value": -120,
          "market_cap": 423704068.8
        }
      ]
    },
    "profit_growth_rate": {
      "financial_ttm_multiple": 0.993,
      "market_cap_multiple": 0.892,
      "year_count": 5,
      "conclusion_detailed": "5-year net income and market cap growth align, indicating fair valuation with no significant over/undervaluation.",
      "profit_data": [
        {
          "financial_year": 2021,
          "financial_quarter": 4,
          "period_str": "2021/FY",
          "report_date": 1640880000,
          "report_date_str": "2021-12-31",
          "market_cap_multiple": 1,
          "finance_data_multiple": 1
        },
        {
          "financial_year": 0,
          "financial_quarter": 0,
          "period_str": "Current",
          "report_date": 1795415328,
          "report_date_str": "2026-11-23",
          "market_cap_multiple": 0.709,
          "finance_data_multiple": 0
        }
      ]
    }
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式不合法、`valuation_type` 不在 `[1, 2, 3]` 或 `interval_type` 不在 `1~10` 範圍 |
| -7 | invalid_symbol | 證券代碼不存在 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |
| -13 | quota_unavailable | 限頻服務暫不可用 |

## 說明

- 查詢行業板塊成分股估值排行請使用[板塊估值成分股](./valuation-plate-stocks)，查詢指數成分股估值排行請使用[指數成分股估值](./valuation-index-stocks)，獲取指數成分股所屬板塊列表請使用[指數所屬板塊](./valuation-index-stock-plates)。
