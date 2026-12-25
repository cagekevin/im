---
title: "滬深港通曆史資金流"
sidebar_position: 5
---

# 滬深港通曆史資金流

<Badge type="info" text="GET" /> `/api/v1.0/quote/stock-connect/history`

獲取滬深港通曆史日、周、月、季資金淨流入時間序列，按時間倒序返回，金額單位為元。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `channel` | string | 查詢 | 是 | 通道代碼：`SH` 為滬股通，`SZ` 為深股通，`HK_SH` 為港股通（滬），`HK_SZ` 為港股通（深），`NORTH` 為北向合計，`SOUTH` 為南向合計 |
| `period_type` | string | 查詢 | 否 | 週期類型，默認 `DAY`：`DAY` 為日，`WEEK` 為周，`MONTH` 為月，`QUARTER` 為季 |
| `data_kind` | string | 查詢 | 否 | 數據口徑，默認 `QUOTA`：`QUOTA` 為額度使用淨流入，`NET_TURNOVER` 為成交淨買賣，`TRADING_AMOUNT` 為成交總額 |
| `end` | string | 查詢 | 否 | 查詢結束日期（含當日），格式 `yyyy-MM-dd`，不傳默認最新；翻頁時改用 `page_flag` |
| `limit` | integer | 查詢 | 否 | 每頁返回條數，默認 `30`，範圍 `1~200` |
| `page_flag` | string | 查詢 | 否 | 翻頁遊標，首頁留空；下一頁傳入上一次響應頂層 `pagination.page_flag` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/stock-connect/history?channel=HK_SH&period_type=DAY&data_kind=QUOTA&limit=30" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `update_time` | integer | 數據更新時間，Unix 秒級時間戳 |
| `points` | object[] | 歷史資金流時間序列，按時間倒序排列；無數據時為空數組 |
| `points[].timestamp` | integer | 數據時間，Unix 秒級時間戳 |
| `points[].sh` | object | 滬股通該時點數據；未請求該通道或該時點無數據時為 `null` |
| `points[].sh.net_inflow` | string | 淨流入金額，單位元（十進制數字字符串） |
| `points[].sh.close_price` | string | 對應指數或市場收盤價（十進制數字字符串） |
| `points[].sh.last_close_price` | string | 上一時點收盤價，用於計算漲跌幅（十進制數字字符串） |
| `points[].sh.buy_turnover` | string | 買入金額，單位元（十進制數字字符串；部分口徑返回 `"0"`，缺失時省略） |
| `points[].sh.sell_turnover` | string | 賣出金額，單位元（十進制數字字符串；部分口徑返回 `"0"`，缺失時省略） |
| `points[].sh.trading_amount` | string | 成交總額，單位元（十進制數字字符串；缺失時省略） |
| `points[].sz` | object | 深股通該時點數據；未請求該通道或該時點無數據時為 `null` |
| `points[].sz.net_inflow` | string | 淨流入金額，單位元（十進制數字字符串） |
| `points[].sz.close_price` | string | 對應指數或市場收盤價（十進制數字字符串） |
| `points[].sz.last_close_price` | string | 上一時點收盤價，用於計算漲跌幅（十進制數字字符串） |
| `points[].sz.buy_turnover` | string | 買入金額，單位元（十進制數字字符串；部分口徑返回 `"0"`，缺失時省略） |
| `points[].sz.sell_turnover` | string | 賣出金額，單位元（十進制數字字符串；部分口徑返回 `"0"`，缺失時省略） |
| `points[].sz.trading_amount` | string | 成交總額，單位元（十進制數字字符串；缺失時省略） |
| `points[].hk_sh` | object | 港股通（滬）該時點數據；未請求該通道或該時點無數據時為 `null` |
| `points[].hk_sh.net_inflow` | string | 淨流入金額，單位元（十進制數字字符串） |
| `points[].hk_sh.close_price` | string | 對應指數或市場收盤價（十進制數字字符串） |
| `points[].hk_sh.last_close_price` | string | 上一時點收盤價，用於計算漲跌幅（十進制數字字符串） |
| `points[].hk_sh.buy_turnover` | string | 買入金額，單位元（十進制數字字符串；部分口徑返回 `"0"`，缺失時省略） |
| `points[].hk_sh.sell_turnover` | string | 賣出金額，單位元（十進制數字字符串；部分口徑返回 `"0"`，缺失時省略） |
| `points[].hk_sh.trading_amount` | string | 成交總額，單位元（十進制數字字符串；缺失時省略） |
| `points[].hk_sz` | object | 港股通（深）該時點數據；未請求該通道或該時點無數據時為 `null` |
| `points[].hk_sz.net_inflow` | string | 淨流入金額，單位元（十進制數字字符串） |
| `points[].hk_sz.close_price` | string | 對應指數或市場收盤價（十進制數字字符串） |
| `points[].hk_sz.last_close_price` | string | 上一時點收盤價，用於計算漲跌幅（十進制數字字符串） |
| `points[].hk_sz.buy_turnover` | string | 買入金額，單位元（十進制數字字符串；部分口徑返回 `"0"`，缺失時省略） |
| `points[].hk_sz.sell_turnover` | string | 賣出金額，單位元（十進制數字字符串；部分口徑返回 `"0"`，缺失時省略） |
| `points[].hk_sz.trading_amount` | string | 成交總額，單位元（十進制數字字符串；缺失時省略） |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `completed` | boolean | 是否已到末頁，`true` 時停止翻頁 |
| `page_flag` | string | 下一頁遊標（本頁最後一條記錄的 `timestamp`）；末頁為空串 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "update_time": 1723737600,
    "points": [
      {
        "timestamp": 1723737600,
        "sh": null,
        "sz": null,
        "hk_sh": {
          "net_inflow": "3835300000",
          "close_price": "17430.16",
          "last_close_price": "17109.14",
          "buy_turnover": "0",
          "sell_turnover": "0"
        },
        "hk_sz": null
      }
    ]
  },
  "pagination": {
    "completed": false,
    "page_flag": "1720368000"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失、枚舉值非法、`end` 格式不為 `yyyy-MM-dd` 或 `limit` 超出 `1~200` 範圍 |
| -5 | backend_biz_error / internal_error | `page_flag` 非合法整數或服務調用異常 |
| -11 | rate_limited | 請求頻率超出限制 |
| -13 | quota_unavailable | 限頻服務暫不可用 |

## 說明

- 獲取當日分時資金流請使用[滬深港通分時資金流](./stock-connect-intraday)。
