---
title: CCASS 持股比例分佈
sidebar_position: 12
---

# CCASS 持股比例分佈

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/broker-hold-ratio`

獲取港股標的在 CCASS 中介經紀商及香港結算通道（如滬港通 `A00003`、深港通 `A00004`）中的持股佔比分佈列表，按持股佔比降序返回並支持分頁。僅支持港股（`HK.*`）。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 港股代碼，格式 `MARKET.CODE`，最多 32 字節，僅支持港股（如 `HK.00700`） |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 20，範圍 1~100 |
| `page_flag` | string | 查詢 | 否 | 翻頁遊標；首頁不傳或傳空串，下一頁回傳上一頁響應中的 `pagination.page_flag`，最多 20 字節 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/broker-hold-ratio?page_size=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `data_time` | integer | CCASS 數據更新 Unix 毫秒時間戳 |
| `data_date` | string | CCASS 數據日期，格式 `YYYY-MM-DD`（香港時區）；時間戳為 `0` 時為空串 |
| `items` | object[] | 按持股比例降序排列的經紀商列表；無數據時為空數組 |
| `items[].broker_code` | string | CCASS 經紀商代碼，如 `C00019`、`A00003`（滬港通）、`A00004`（深港通）；缺失時為 `null` |
| `items[].broker_name` | string | 經紀商名稱，如 `THE HONGKONG AND SHANGHAI BANKING`；缺失時為 `null` |
| `items[].hold_ratio` | number | 持股佔已發行股份比例，百分數（如 `32.39` 表示 `32.39%`） |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `completed` | boolean | 是否已到末頁；僅在為 `true` 時停止翻頁 |
| `page_flag` | string | 下一頁遊標；`completed` 為 `false` 時回傳為下一次請求的 `page_flag`，末頁為空串 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "data_date": "2026-11-20",
    "data_time": 1795104000000,
    "items": [
      {
        "broker_code": "C00019",
        "broker_name": "THE HONGKONG AND SHANGHAI BANKING",
        "hold_ratio": 32.39
      },
      {
        "broker_code": "A00003",
        "broker_name": "(SH)-HK Stock Connect",
        "hold_ratio": 6.82
      }
    ]
  },
  "pagination": {
    "completed": false,
    "page_flag": "20"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式不合法，或 `page_size`、`page_flag` 參數不合法 |
| -7 | invalid_symbol | `symbol` 對應的標的不存在 |
| -8 | unsupported | 非港股市場（僅支持 `HK.*`） |
| -10 | no_data | 該標的無 CCASS 經紀商持股數據（如指數） |
| -5 | backend_biz_error / internal_error | 遊標 `page_flag` 非合法整數或後端服務異常 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 查詢單家經紀商的歷史每日持股量與佔比變化請使用 [經紀商曆史持股](./quote-broker-hold-detail)；本接口頂層 `pagination` 不返回 `total` 字段。
