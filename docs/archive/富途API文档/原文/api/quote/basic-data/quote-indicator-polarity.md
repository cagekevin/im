---
title: "技術指標信號"
sidebar_position: 13
---

# 技術指標信號

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/indicator-polarity`

獲取指定標的在日 K、60 分 K 或 1 分 K 下的 15 項常用技術指標多空極性綜合評分、各項指標的超買/超賣/中性判定及當前指標數值；歷史回測勝率可配合[技術指標回測](./quote-indicator-backtest)查詢。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，例如 `US.TSLA`、`US.AAPL`、`HK.00700` |
| `period` | string | 查詢 | 否 | K 線週期：`DAY_1` 日 K（默認）、`HOUR_1` 60 分 K、`MINUTE_1` 1 分 K |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.AAPL/indicator-polarity?period=DAY_1" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `overall_score` | number | 技術指標多空綜合評分 |
| `update_time` | integer | 更新時間，Unix 毫秒時間戳 |
| `items` | object[] | 各項技術指標信號列表，無數據時為空數組 |
| `items[].indicator_id` | integer | 指標枚舉 ID（`1`–`15`，見下表） |
| `items[].indicator_name` | string | 指標名稱 |
| `items[].polarity` | string | 極性狀態：`SEVERELY_OVER_BOUGHT` 嚴重超買、`OVER_BOUGHT` 超買（看空）、`NEUTRAL` 中性、`OVER_SOLD` 超賣（看多）、`SEVERELY_OVER_SOLD` 嚴重超賣 |
| `items[].values` | number[] | 當前指標數值數組：單值指標含 1 個元素；`KDJ` 依次為 `[K, D, J]`，`MA` 依次為 `[MA5, MA10, MA20, MA30, MA60]`，`BOLL` 依次為 [上軌, 中軌, 下軌]，`MACD` 依次為 `[DIF, DEA, MACD]` |

**indicator_id 取值**

| ID | 指標 | ID | 指標 | ID | 指標 |
| --- | --- | --- | --- | --- | --- |
| `1` | `AR_26` | `6` | `OSC_20` | `11` | `VR_26` |
| `2` | `BIAS_24` | `7` | `PSY_12` | `12` | `WMSR_13` |
| `3` | `BR_26` | `8` | `RSI_6` | `13` | `MA_5_10_20_30_60` |
| `4` | `CCI_14` | `9` | `RSI_12` | `14` | `BOLL_20_2` |
| `5` | `KDJ_9_3_3` | `10` | `RSI_24` | `15` | `MACD_12_26_9` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "indicator_id": 15,
        "indicator_name": "MACD_12_26_9",
        "polarity": "SEVERELY_OVER_BOUGHT",
        "values": [
          2.743255276,
          3.478977543,
          -1.471444533
        ]
      },
      {
        "indicator_id": 14,
        "indicator_name": "BOLL_20_2",
        "polarity": "SEVERELY_OVER_BOUGHT",
        "values": [
          359.371768436,
          347.306575522,
          335.241382608
        ]
      }
    ],
    "overall_score": 0.067,
    "update_time": 1795209300000
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數格式不合法或 `period` 不在允許範圍內 |
| -5 | internal_error | 內部指標計算查詢失敗 |
| -7 | invalid_symbol | 標的代碼無法解析為有效證券 |
| -9 | permission_denied | 當前訪問策略拒絕 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | quota_unavailable | 限頻服務暫不可用 |
