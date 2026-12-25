---
title: K 線形態分析
sidebar_position: 28
---

# K 線形態分析

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/kline-shape`

識別指定標的在日 K 或 60 分鐘 K 下當前命中的 K 線經典形態及關鍵控制點座標；命中有效形態時，同步返回未來 3 天走勢預測與歷史回測勝率統計。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `US.INQQ`、`US.TSLA`、`HK.00700`，最長 32 字符 |
| `ktype` | integer | 查詢 | 否 | K 線週期，默認 `2`（日 K），可選 `2`（日 K）、`9`（60 分鐘 K） |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.INQQ/kline-shape?ktype=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `kline_shape` | integer | 命中的形態類型 ID；`0` 表示當前未命中任何形態，其餘取值與形態列表一致 |
| `shape_name` | string | 形態枚舉名稱；未命中形態時為 `NONE` |
| `direction` | string | 多空方向：`BULLISH`（看漲）、`BEARISH`（看跌）或 `NONE`（無形態） |
| `shape_brief` | string | 形態技術含義英文簡介；未命中形態或為空時省略 |
| `points` | object[] | 形態關鍵控制點座標列表；未命中形態時為空數組 `[]` |
| `points[].timestamp` | integer | 控制點時間，Unix 毫秒時間戳 |
| `points[].price` | number | 控制點價格 |
| `forecast` | object | 未來 3 天走勢預測數據；未命中形態或無預測數據時為 `null` |
| `forecast.rise_prob` | number | 未來 3 天上漲概率（百分數，如 `81.27` 表示 `81.27%`） |
| `forecast.rise_upper_bound` | number | 未來 3 天預測漲幅上限（百分數，如 `1.8515` 表示 `+1.8515%`） |
| `forecast.rise_lower_bound` | number | 未來 3 天預測跌幅下限（百分數，如 `-1.9215` 表示 `-1.9215%`） |
| `forecast.price_upper_bound` | number | 未來 3 天預測價格上限 |
| `forecast.price_lower_bound` | number | 未來 3 天預測價格下限 |
| `forecast.is_risk` | boolean | 是否高風險提示 |
| `backtest_statistic` | object | 歷史同形態回測統計數據；未命中形態或無統計數據時為 `null` |
| `backtest_statistic.total_count` | integer | 歷史出現總次數 |
| `backtest_statistic.profit_prob` | number | 歷史盈利概率（百分數，如 `44.43` 表示 `44.43%`） |
| `backtest_statistic.rise_upper_bound` | number | 歷史平均漲幅上限（百分數） |
| `backtest_statistic.rise_lower_bound` | number | 歷史平均跌幅下限（百分數） |
| `backtest_statistic.annual_period` | integer | 回測統計年限（年） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "kline_shape": 1,
    "shape_name": "DOUBLE_BOTTOMS",
    "direction": "BULLISH",
    "shape_brief": "A double bottom is a bullish pattern with two lows at roughly the same level. This pattern indicates a bottom might show up and the trend might reverse.",
    "points": [
      {
        "timestamp": 1787630400000,
        "price": 14.255
      },
      {
        "timestamp": 1791432000000,
        "price": 12.61
      }
    ],
    "forecast": {
      "rise_prob": 81.2658699,
      "rise_upper_bound": 1.8515,
      "rise_lower_bound": -1.9215,
      "price_upper_bound": 14.305246878,
      "price_lower_bound": 13.775321482,
      "is_risk": false
    },
    "backtest_statistic": {
      "total_count": 35523,
      "profit_prob": 44.4275539,
      "rise_upper_bound": 1.9534,
      "rise_lower_bound": -2.0548,
      "annual_period": 2
    }
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式非法或 `ktype` 不在允許範圍內 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | 標的代碼不存在 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 當標的不存在明顯形態或不在識別覆蓋範圍內（如期權）時，接口正常返回 `ret_code: 0`，此時 `kline_shape` 為 `0`、`shape_name` 與 `direction` 為 `NONE`、`points` 為 `[]`、`forecast` 與 `backtest_statistic` 為 `null`，且省略 `shape_brief`。
