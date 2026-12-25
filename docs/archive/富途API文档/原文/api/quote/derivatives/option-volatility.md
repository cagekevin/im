---
title: 期權波動率
sidebar_position: 5
---

# 期權波動率

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/option-volatility`

獲取單個期權合約在指定週期內的隱含波動率（IV）、歷史波動率（HV）與波動率溢價時間序列，同時返回區間平均 IV、波動率狀態和英文分析總結。僅支持期權合約代碼（HK / US / JP 正股期權及 HK / US 指數期權）。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 期權合約代碼（不能傳正股代碼），格式 `MARKET.CODE`，不超過 64 字節，如 `HK.TCH261127C215000` |
| `query_time_period` | integer | 查詢 | 否 | 查詢時間週期，默認 `2`：`1`=1 周，`2`=1 月，`3`=3 月，`4`=6 月，`5`=1 年 |
| `hv_time_period` | integer | 查詢 | 否 | 歷史波動率計算週期（自然日），默認 `30`，範圍 `5~250` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.TCH261127C215000/option-volatility?query_time_period=2&hv_time_period=30" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `item_list` | object[] | 按數據時間升序排列的波動率時間序列 |
| `item_list[].timestamp` | integer | 數據時間，Unix 毫秒時間戳 |
| `item_list[].implied_volatility` | number | 隱含波動率（百分數，如 `91.402` 表示 `91.402%`） |
| `item_list[].history_volatility` | number | 歷史波動率（百分數，如 `30.256` 表示 `30.256%`） |
| `item_list[].volatility_premium` | number | 波動率溢價（`IV - HV`，百分數，如 `61.146` 表示 `+61.146%`） |
| `average_impvol` | number | 查詢區間內的平均隱含波動率（百分數，如 `60.896` 表示 `60.896%`） |
| `impvol_status` | string | 波動率分析狀態：`FLUCTUATING`（震盪中）、`OVERVALUED`（高估）或 `UNDERVALUED`（低估） |
| `analysis` | string | 波動率分析英文總結文本，多行以 `\n` 分隔 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "item_list": [
      {
        "timestamp": 1792944000000,
        "implied_volatility": 91.402,
        "history_volatility": 30.256,
        "volatility_premium": 61.146
      },
      {
        "timestamp": 1793030400000,
        "implied_volatility": 132.34,
        "history_volatility": 30.115,
        "volatility_premium": 102.225
      }
    ],
    "average_impvol": 60.896,
    "impvol_status": "FLUCTUATING",
    "analysis": "For 100.00% of the time in the recent 1 month, the IV is greater than the HV.\nThe mean value of the IV is 60.90%, which is less than the IV of the option 269.02%.\nVolatility Premium: The Maximum value is +424.64%, the Minimum value is +61.15%, the current value +228.85% is greater than that in 53.85% of the time in the period."
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式不合法、傳入正股而非期權合約，或 `query_time_period` / `hv_time_period` 超出允許範圍 |
| -7 | invalid_symbol | `symbol` 在證券庫中不存在 |
| -8 | unsupported | 不支持的市場前綴 |
| -9 | permission_denied | 當前賬號無該合約的波動率分析權限 |
| -10 | no_data | 該合約暫無可用波動率數據（如停牌、歷史數據不足或隱含波動率不可用） |
| -11 | rate_limited | 觸發接口限頻，可按 `Retry-After` 響應頭等待後再次請求 |

## 說明

- `symbol` 必須傳入期權合約代碼，傳入正股或指數標的代碼將返回 `-3 invalid_parameter`。
- 返回時間序列長度受 `query_time_period` 限制。
