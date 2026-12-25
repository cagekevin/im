---
title: ETF 指標分析
sidebar_position: 4
---

# ETF 指標分析

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/etf/indicator-analysis`

獲取 ETF 在收益能力、抗風險能力及投資性價比三個策略維度下的量化分析、超越同類比例及明細指標對比。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | ETF 代碼，格式 `MARKET.CODE`，如 `US.SPY`、`US.VOO`，最長 32 字節 |
| `period` | integer | 查詢 | 否 | 統計週期：`1`=近 1 年（默認）、`2`=近 3 年、`3`=近 5 年 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.SPY/etf/indicator-analysis?period=1" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `update_time` | integer | 數據更新時間，Unix 秒級時間戳；無數據時為 `0` 或省略 |
| `items` | object[] | 按策略分組的量化分析列表；非 ETF 或無數據時為空數組 |
| `items[].strategy` | string | 策略維度：`PROFIT`=收益能力、`ANTI_RISK`=抗風險能力、`PRICE_PERF`=投資性價比 |
| `items[].beat_peer_pct` | string | 超越同類 ETF 的百分數（十進制數字字符串，如 `"45.1505016"` 表示 `45.1505016%`） |
| `items[].rank` | integer | 該策略維度下的同類排名；策略層級未提供時省略 |
| `items[].rank_count` | integer | 該策略維度下參與排名的同類 ETF 總數；策略層級未提供時省略 |
| `items[].indicators` | object[] | 該策略維度下的明細指標列表 |
| `items[].indicators[].name_id` | string | 指標名稱多語言資源 ID 或原始名稱文本；未返回時省略 |
| `items[].indicators[].value` | string | 指標取值（十進制數字字符串）；`value_type=PERCENT` 時單位為百分數（如 `"6.8241"` 表示 `6.8241%`），`value_type=NUMBER` 時為實際數值，均無需再縮放 |
| `items[].indicators[].mean` | string | 同類均值（十進制數字字符串，單位與 `value` 一致）；無數據時省略 |
| `items[].indicators[].value_type` | string | 指標值類型：`PERCENT`=百分數、`NUMBER`=數值 |
| `items[].indicators[].rank` | integer | 該指標的同類排名；無數據時省略 |
| `items[].indicators[].rank_count` | integer | 該指標的同類參與排名總數；無數據時省略 |
| `items[].indicators[].is_excellent` | boolean | 是否達到優秀水平（`true` 表示表現優秀） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "update_time": 1795104000,
    "items": [
      {
        "strategy": "PROFIT",
        "beat_peer_pct": "45.1505016",
        "indicators": [
          {
            "name_id": "261958",
            "value": "6.8241",
            "mean": "7.7317532",
            "value_type": "PERCENT",
            "rank": 196,
            "rank_count": 300,
            "is_excellent": false
          },
          {
            "name_id": "261959",
            "value": "-0.12",
            "mean": "-0.6502041",
            "value_type": "PERCENT",
            "rank": 150,
            "rank_count": 294,
            "is_excellent": false
          }
        ]
      },
      {
        "strategy": "ANTI_RISK",
        "beat_peer_pct": "55.4666666",
        "indicators": [
          {
            "name_id": "261961",
            "value": "-10.508632",
            "mean": "-12.6397071",
            "value_type": "PERCENT",
            "rank": 125,
            "rank_count": 376,
            "is_excellent": false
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
| -3 | invalid_parameter | `symbol` 格式非法或 `period` 不在 `1`/`2`/`3` 範圍內 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | 標的代碼不存在 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- `update_time` 單位為 Unix 秒（不同於其他部分 ETF 接口的毫秒時間戳）。
- 對非 ETF 標的或暫無數據的週期，接口返回 `ret_code: 0` 且 `data.items` 為 `[]`。
