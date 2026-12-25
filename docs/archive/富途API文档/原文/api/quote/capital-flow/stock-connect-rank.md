---
title: "滬深港通個股資金榜"
sidebar_position: 9
---

# 滬深港通個股資金榜

<Badge type="info" text="GET" /> `/api/v1.0/quote/stock-connect/rank`

獲取滬深港通個股淨流入排行榜，支持滬股通、深股通和港股通，金額單位為元。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `market` | string | 查詢 | 是 | 市場通道：`SH` 為滬股通，`SZ` 為深股通，`HK` 為港股通 |
| `period_type` | string | 查詢 | 否 | 統計週期，默認 `DAY`：`DAY` 為日，`WEEK` 為周，`MONTH` 為月，`QUARTER` 為季 |
| `sort_field` | string | 查詢 | 否 | 排序字段，默認 `AMOUNT`：`SHARES` 為淨流入股數，`AMOUNT` 為淨流入金額，`RATIO` 為佔流通股比例 |
| `sort_dir` | string | 查詢 | 否 | 排序方向，默認 `DESC`：`DESC` 為降序，`ASC` 為升序 |
| `date` | string | 查詢 | 否 | 查詢日期，格式 `yyyy-MM-dd`；不傳默認取最近有數據交易日 |
| `limit` | integer | 查詢 | 否 | 每頁返回條數，默認 `20`，範圍 `1~100` |
| `page_flag` | string | 查詢 | 否 | 翻頁遊標，首頁留空；下一頁傳入上一次響應頂層 `pagination.page_flag` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/stock-connect/rank?market=HK&period_type=DAY&sort_field=AMOUNT&limit=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `update_time` | integer | 榜單數據日期，Unix 秒級時間戳（精確到日） |
| `items` | object[] | 個股淨流入排行列表；無數據時為空數組 |
| `items[].code` | string | 股票代碼，格式 `MARKET.CODE`，如 `HK.00700`、`SH.600519` |
| `items[].name` | string | 股票名稱（優先返回簡體中文名稱，無則回退英文名稱） |
| `items[].net_inflow_shares` | integer | 淨流入股數 |
| `items[].net_inflow_amount` | string | 淨流入金額，單位元（十進制數字字符串） |
| `items[].inflow_ratio` | string | 淨流入股數佔流通股比例（小數形式，範圍 `0~1`，如 `"0.00249"` 表示 `0.249%`；缺失時省略） |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `completed` | boolean | 是否已到末頁，`true` 時停止翻頁 |
| `page_flag` | string | 下一頁遊標；末頁為空串 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "update_time": 1795104000,
    "items": [
      {
        "code": "HK.00700",
        "name": "腾讯控股",
        "net_inflow_shares": 2317616,
        "net_inflow_amount": "794637178.639",
        "inflow_ratio": "0.00025"
      },
      {
        "code": "HK.00981",
        "name": "中芯国际",
        "net_inflow_shares": 14976000,
        "net_inflow_amount": "744598443.808",
        "inflow_ratio": "0.00249"
      }
    ]
  },
  "pagination": {
    "completed": false,
    "page_flag": "2"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失、枚舉值非法、`date` 格式不為 `yyyy-MM-dd` 或 `limit` 超出 `1~100` 範圍 |
| -5 | backend_biz_error / internal_error | `page_flag` 非合法整數或服務調用異常 |
| -11 | rate_limited | 請求頻率超出限制 |
| -13 | quota_unavailable | 限頻服務暫不可用 |
