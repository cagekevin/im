---
title: "滬深港通累計淨流入"
sidebar_position: 4
---

# 滬深港通累計淨流入

<Badge type="info" text="GET" /> `/api/v1.0/quote/stock-connect/cumulative`

獲取滬深港通單個通道近 1、5、20、60 日累計淨流入數據，金額單位為元。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `channel` | string | 查詢 | 是 | 通道代碼：`SH` 為滬股通，`SZ` 為深股通，`HK_SH` 為港股通（滬），`HK_SZ` 為港股通（深） |
| `data_kind` | string | 查詢 | 否 | 數據口徑，默認 `QUOTA`：`QUOTA` 為額度使用淨流入，`NET_TURNOVER` 為成交淨買賣，`TRADING_AMOUNT` 為成交總額 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/stock-connect/cumulative?channel=HK_SH&data_kind=NET_TURNOVER" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `channel_id` | integer | 通道數字 ID（`1000159` 為滬股通，`10000922` 為深股通，`9700902` 為港股通（滬），`10001922` 為港股通（深）） |
| `flow_in_1d` | string | 今日淨流入金額，單位元（十進制數字字符串；非交易時段或無當日實時數據時省略） |
| `flow_in_5d` | string | 近 5 日累計淨流入金額，單位元（十進制數字字符串） |
| `flow_in_20d` | string | 近 20 日累計淨流入金額，單位元（十進制數字字符串） |
| `flow_in_60d` | string | 近 60 日累計淨流入金額，單位元（十進制數字字符串） |
| `update_time` | integer | 今日數據更新時間，Unix 秒級時間戳 |
| `cumulative_time` | integer | 累計數據截止日期，Unix 秒級時間戳（精確到日） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "channel_id": 9700902,
    "flow_in_1d": "2469700000",
    "flow_in_5d": "16001752749",
    "flow_in_20d": "23553303943",
    "flow_in_60d": "72397781910",
    "update_time": 1795415100,
    "cumulative_time": 1795363200
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `channel` 缺失或參數值不在允許枚舉範圍內 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |
| -13 | quota_unavailable | 限頻服務暫不可用 |

## 說明

- 獲取當日分時資金流請使用[滬深港通分時資金流](./stock-connect-intraday)。
