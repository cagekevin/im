---
title: "技術指標回測"
sidebar_position: 12
---

# 技術指標回測

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/indicator-backtest`

獲取指定標的在某項技術指標觸發指定極性信號後的歷史回測統計，包括歷史觸發總次數、次日上漲與下跌次數、漲跌概率、平均漲跌幅及最大漲跌幅。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，例如 `US.TSLA`、`US.AAPL`、`HK.00700` |
| `indicator_id` | integer | 查詢 | 是 | 指標枚舉 ID，取值範圍 `1`–`15`，含義見下表 |
| `polarity` | string | 查詢 | 否 | 回測極性狀態，默認 `OVER_SOLD`；可選 `SEVERELY_OVER_BOUGHT`、`OVER_BOUGHT`、`NEUTRAL`、`OVER_SOLD`、`SEVERELY_OVER_SOLD` |
| `period` | string | 查詢 | 否 | K 線週期：`DAY_1` 日 K（默認）、`HOUR_1` 60 分 K、`MINUTE_1` 1 分 K |

**indicator_id 取值**

| ID | 指標 | ID | 指標 | ID | 指標 |
| --- | --- | --- | --- | --- | --- |
| `1` | `AR_26` | `6` | `OSC_20` | `11` | `VR_26` |
| `2` | `BIAS_24` | `7` | `PSY_12` | `12` | `WMSR_13` |
| `3` | `BR_26` | `8` | `RSI_6` | `13` | `MA_5_10_20_30_60` |
| `4` | `CCI_14` | `9` | `RSI_12` | `14` | `BOLL_20_2` |
| `5` | `KDJ_9_3_3` | `10` | `RSI_24` | `15` | `MACD_12_26_9` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.AAPL/indicator-backtest?indicator_id=8&polarity=OVER_SOLD&period=DAY_1" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `occurs_total` | integer | 歷史觸發總次數 |
| `occurs_up` | integer | 次日上漲次數 |
| `occurs_down` | integer | 次日下跌次數 |
| `probability_up` | number | 次日上漲概率（百分數，`52` 表示 `52%`） |
| `probability_down` | number | 次日下跌概率（百分數，`46` 表示 `46%`） |
| `avg_change_pct` | number | 次日平均漲跌幅（百分數，`-0.001` 表示 `-0.001%`） |
| `max_up_pct` | number | 次日最大漲幅（百分數，`5.306` 表示 `5.306%`） |
| `max_down_pct` | number | 次日最大跌幅（百分數，負值表示下跌，`-6.118` 表示 `-6.118%`） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "avg_change_pct": -0.001,
    "max_down_pct": -6.118,
    "max_up_pct": 5.306,
    "occurs_down": 23,
    "occurs_total": 50,
    "occurs_up": 26,
    "probability_down": 46,
    "probability_up": 52
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失、`indicator_id` 超出 `1`–`15` 或枚舉值不在允許範圍內 |
| -5 | internal_error | 內部回測查詢失敗 |
| -7 | invalid_symbol | 標的代碼無法解析為有效證券 |
| -9 | permission_denied | 當前訪問策略拒絕 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | quota_unavailable | 限頻服務暫不可用 |
