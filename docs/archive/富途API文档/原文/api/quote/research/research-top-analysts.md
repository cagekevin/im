---
title: 高星分析師列表
sidebar_position: 51
---

# 高星分析師列表

<Badge type="info" text="GET" /> `/api/v1.0/quote/research/top-analysts`

獲取美股或加拿大市場的高星分析師列表，返回分析師 UID、姓名、星級評分、推薦成功率與超額回報率，支持遊標分頁，單頁最多返回 20 條。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `market` | string | 查詢 | 否 | 目標市場，默認 `US`；可選值：`US`、`CA` |
| `page_flag` | string | 查詢 | 否 | 翻頁遊標，默認為空串；首頁不傳或傳空串，續頁原樣回傳上一頁 `pagination.page_flag`，最多 64 字節 |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 `10`，範圍 1~20 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/research/top-analysts?market=US&page_size=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 高星分析師列表；無數據時為空數組 |
| `items[].analyst_uid` | string | 分析師唯一 ID；缺失時為 `null` |
| `items[].analyst_name` | string | 分析師姓名；缺失時為 `null` |
| `items[].stars` | number | 分析師星級評分（1~5 星）；缺失時為 `0` |
| `items[].success_rate` | number | 推薦成功率，單位為百分數（例如 `89` 表示 `89%`）；缺失時為 `0` |
| `items[].excess_return` | number | 超額回報率，單位為百分數（例如 `41.4` 表示 `41.4%`）；缺失時為 `0` |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `total` | integer | 符合條件的總記錄數 |
| `completed` | boolean | 是否已到末頁；僅當為 `true` 時停止翻頁 |
| `page_flag` | string | 下一頁遊標；`completed` 為 `false` 時原樣回傳給下一次請求的 `page_flag` 參數，末頁為空串 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "analyst_name": "Alfredo Alonso Estudillo",
        "analyst_uid": "d8c8509ab0d6522e292182cf0dd542cdc37a971e",
        "excess_return": 41.4,
        "stars": 5,
        "success_rate": 89
      },
      {
        "analyst_name": "Mehmet Sevim",
        "analyst_uid": "c0fd7998bdf89b7a96df67adb1da3339befcf190",
        "excess_return": 42.4,
        "stars": 5,
        "success_rate": 88.8
      }
    ]
  },
  "pagination": {
    "completed": false,
    "page_flag": "2",
    "total": 3643
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `market` 不在 `US`/`CA` 枚舉內、`page_flag` 超過 64 字節或 `page_size` 超出 1~20 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時（如傳入非數字 `page_flag`） |
| -11 | rate_limited | 請求頻率超出限制 |
