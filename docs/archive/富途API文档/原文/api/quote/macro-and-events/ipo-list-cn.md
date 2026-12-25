---
title: A 股新股
sidebar_position: 21
---

# A 股新股

<Badge type="info" text="GET" /> `/api/v1.0/quote/ipo-list/cn`

獲取 A 股近期新股 IPO 列表，包含申購代碼、發行價、中籤率及上市日期等信息，不含歷史已上市新股。數據按當前賬戶所屬券商返回（不支持指定券商），若當前賬戶在 A 股市場無可用券商或暫無近期新股，返回空數組 `[]`。無需實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `request_type` | integer | 查詢 | 否 | 篩選範圍：`1` 新股預告、`2` 可申購、`3` 公佈中籤、`4` 待上市（默認）、`5` 全部 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/ipo-list/cn?request_type=4" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

`data` 為對象數組，以下為數組元素字段（無記錄時返回 `[]`）。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `[].code` | string | 股票代碼，格式 `MARKET.CODE`，如 `SH.601077`、`SZ.301661`、`BJ.830000` |
| `[].name` | string | 股票名稱（可能為英文，如 `Zhejiang King`）；缺省時為 `null` |
| `[].list_time` | string | 上市日期字符串，格式 `YYYY-MM-DD`；未上市為 `"--"`，缺省時為 `null` |
| `[].list_timestamp` | integer | 上市時間，Unix 毫秒時間戳；未上市或無數據時為 `0` |
| `[].apply_code` | string | 新股申購代碼；缺省時為 `null` |
| `[].apply_upper_limit` | integer | 網上申購上限（股）；無數據時為 `0` |
| `[].is_estimate_apply_limit` | boolean | 申購上限是否為預估值 |
| `[].is_estimate_ipo_price` | boolean | 招股價是否為預估值 |
| `[].ipo_price` | number | 發行價（CNY）；未定價或無數據時為 `0` |
| `[].is_estimate_winning_ratio` | boolean | 中籤率是否為預估值 |
| `[].winning_ratio` | number | 網上中籤率，百分數形式（如 `0.032` 表示 `0.032%`）；未公佈或無數據時為 `0` |
| `[].issue_pe_rate` | number | 發行市盈率（倍）；無數據時為 `0` |
| `[].apply_time` | integer | 申購日期，Unix 毫秒時間戳（對應北京當地日期 00:00:00）；無數據時為 `0` |
| `[].apply_timestamp` | integer | 申購時間，Unix 毫秒時間戳（與 `apply_time` 語義相同）；無數據時為 `0` |
| `[].winning_time` | string | 公佈中籤日期字符串，格式 `YYYY-MM-DD`；缺省時為 `null` |
| `[].winning_timestamp` | integer | 公佈中籤時間，Unix 毫秒時間戳；無數據時為 `0` |
| `[].is_has_won` | boolean | 是否已公佈中籤結果 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": [
    {
      "apply_code": "732361",
      "apply_time": 1696780800000,
      "apply_timestamp": 1696780800000,
      "apply_upper_limit": 12500,
      "code": "SH.603361",
      "ipo_price": 68.07,
      "is_estimate_apply_limit": false,
      "is_estimate_ipo_price": false,
      "is_estimate_winning_ratio": false,
      "is_has_won": false,
      "issue_pe_rate": 51.29,
      "list_time": "--",
      "list_timestamp": 0,
      "name": "Zhejiang King",
      "winning_ratio": 0,
      "winning_time": "2023-10-11",
      "winning_timestamp": 1696953600000
    }
  ]
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `request_type` 不在允許值 `1~5` 內 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 查詢其他市場近期新股列表，請使用對應市場接口：港股 `GET /api/v1.0/quote/ipo-list/hk`、美股 `GET /api/v1.0/quote/ipo-list/us`、新加坡 `GET /api/v1.0/quote/ipo-list/sg`、馬來西亞 `GET /api/v1.0/quote/ipo-list/my`、日股 `GET /api/v1.0/quote/ipo-list/jp`。
