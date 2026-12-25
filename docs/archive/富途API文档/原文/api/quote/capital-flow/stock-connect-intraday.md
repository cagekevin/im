---
title: "滬深港通分時資金流"
sidebar_position: 6
---

# 滬深港通分時資金流

<Badge type="info" text="GET" /> `/api/v1.0/quote/stock-connect/intraday`

獲取滬深港通當日分時資金淨流入時間序列，金額單位為元。非交易時段或無數據時 `points` 返回空數組。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `channel` | string | 查詢 | 是 | 通道代碼：`SH` 為滬股通，`SZ` 為深股通，`HK_SH` 為港股通（滬），`HK_SZ` 為港股通（深），`NORTH` 為北向合計，`SOUTH` 為南向合計 |
| `data_kind` | string | 查詢 | 否 | 數據口徑，默認 `QUOTA`：`QUOTA` 為額度使用淨流入，`NET_TURNOVER` 為成交淨買賣額 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/stock-connect/intraday?channel=SOUTH&data_kind=NET_TURNOVER" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `update_time` | integer | 最近一次更新時間，Unix 秒級時間戳 |
| `next_req_interval` | integer | 建議下次刷新間隔，單位秒 |
| `sh_daily_quota` | string | 滬股通當日總額度，單位元（十進制數字字符串；查詢北向通道時返回，其餘情況省略） |
| `sz_daily_quota` | string | 深股通當日總額度，單位元（十進制數字字符串；查詢北向通道時返回，其餘情況省略） |
| `hk_sh_daily_quota` | string | 港股通（滬）當日總額度，單位元（十進制數字字符串；查詢南向通道時返回，其餘情況省略） |
| `hk_sz_daily_quota` | string | 港股通（深）當日總額度，單位元（十進制數字字符串；查詢南向通道時返回，其餘情況省略） |
| `points` | object[] | 當日分時數據點列表，按時間倒序排列；非交易時段或無數據時為空數組 |
| `points[].timestamp` | integer | 數據時間，Unix 秒級時間戳 |
| `points[].sh` | object | 滬股通該時點數據；未請求該通道或該時點無數據時為 `null` |
| `points[].sh.net_inflow` | string | 淨流入金額，單位元（十進制數字字符串） |
| `points[].sh.close_price` | string | 對應指數或市場收盤價（十進制數字字符串；缺失時省略） |
| `points[].sh.last_close_price` | string | 上一時點或上一交易日收盤價，用於計算漲跌幅（十進制數字字符串；缺失時省略） |
| `points[].sh.buy_turnover` | string | 買入金額，單位元（十進制數字字符串；僅 `data_kind=NET_TURNOVER` 時返回，否則省略） |
| `points[].sh.sell_turnover` | string | 賣出金額，單位元（十進制數字字符串；僅 `data_kind=NET_TURNOVER` 時返回，否則省略） |
| `points[].sh.trading_amount` | string | 成交總額，單位元（十進制數字字符串；缺失時省略） |
| `points[].sz` | object | 深股通該時點數據；未請求該通道或該時點無數據時為 `null` |
| `points[].sz.net_inflow` | string | 淨流入金額，單位元（十進制數字字符串） |
| `points[].sz.close_price` | string | 對應指數或市場收盤價（十進制數字字符串；缺失時省略） |
| `points[].sz.last_close_price` | string | 上一時點或上一交易日收盤價，用於計算漲跌幅（十進制數字字符串；缺失時省略） |
| `points[].sz.buy_turnover` | string | 買入金額，單位元（十進制數字字符串；僅 `data_kind=NET_TURNOVER` 時返回，否則省略） |
| `points[].sz.sell_turnover` | string | 賣出金額，單位元（十進制數字字符串；僅 `data_kind=NET_TURNOVER` 時返回，否則省略） |
| `points[].sz.trading_amount` | string | 成交總額，單位元（十進制數字字符串；缺失時省略） |
| `points[].hk_sh` | object | 港股通（滬）該時點數據；未請求該通道或該時點無數據時為 `null` |
| `points[].hk_sh.net_inflow` | string | 淨流入金額，單位元（十進制數字字符串） |
| `points[].hk_sh.close_price` | string | 對應指數或市場收盤價（十進制數字字符串；缺失時省略） |
| `points[].hk_sh.last_close_price` | string | 上一時點或上一交易日收盤價，用於計算漲跌幅（十進制數字字符串；缺失時省略） |
| `points[].hk_sh.buy_turnover` | string | 買入金額，單位元（十進制數字字符串；僅 `data_kind=NET_TURNOVER` 時返回，否則省略） |
| `points[].hk_sh.sell_turnover` | string | 賣出金額，單位元（十進制數字字符串；僅 `data_kind=NET_TURNOVER` 時返回，否則省略） |
| `points[].hk_sh.trading_amount` | string | 成交總額，單位元（十進制數字字符串；缺失時省略） |
| `points[].hk_sz` | object | 港股通（深）該時點數據；未請求該通道或該時點無數據時為 `null` |
| `points[].hk_sz.net_inflow` | string | 淨流入金額，單位元（十進制數字字符串） |
| `points[].hk_sz.close_price` | string | 對應指數或市場收盤價（十進制數字字符串；缺失時省略） |
| `points[].hk_sz.last_close_price` | string | 上一時點或上一交易日收盤價，用於計算漲跌幅（十進制數字字符串；缺失時省略） |
| `points[].hk_sz.buy_turnover` | string | 買入金額，單位元（十進制數字字符串；僅 `data_kind=NET_TURNOVER` 時返回，否則省略） |
| `points[].hk_sz.sell_turnover` | string | 賣出金額，單位元（十進制數字字符串；僅 `data_kind=NET_TURNOVER` 時返回，否則省略） |
| `points[].hk_sz.trading_amount` | string | 成交總額，單位元（十進制數字字符串；缺失時省略） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "update_time": 1795397340,
    "next_req_interval": 12,
    "hk_sh_daily_quota": "42000000000",
    "hk_sz_daily_quota": "42000000000",
    "points": [
      {
        "timestamp": 1795415280,
        "sh": null,
        "sz": null,
        "hk_sh": {
          "net_inflow": "2534700000",
          "close_price": "22370.93",
          "last_close_price": "22410.8",
          "buy_turnover": "22592000000",
          "sell_turnover": "20057300000"
        },
        "hk_sz": {
          "net_inflow": "-1327200000",
          "close_price": "22370.93",
          "last_close_price": "22410.8",
          "buy_turnover": "10752100000",
          "sell_turnover": "12079300000"
        }
      }
    ]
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

- 獲取歷史日/周/月/季資金流請使用[滬深港通曆史資金流](./stock-connect-history)，獲取累計淨流入請使用[滬深港通累計淨流入](./stock-connect-cumulative)。
