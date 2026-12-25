---
title: 關聯期貨
sidebar_position: 1
---

# 關聯期貨

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/reference-future`

獲取指定期貨所屬品種下的全部關聯期貨合約列表（含主連、當月/下月連續合約及各到期月份合約）。非期貨標的或無關聯期貨時返回空列表。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 期貨代碼，格式 `MARKET.CODE`，如 `HK.HSImain`、`US.CLmain`、`HK.HSI2611`。傳入合法非期貨代碼時返回空列表 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.HSImain/reference-future" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `reference_list` | object[] | 關聯期貨合約列表；非期貨標的或無關聯期貨時為空數組 |
| `reference_list[].code` | string | 關聯期貨合約代碼，如 `HK.HSImain`、`HK.HSI2611` |
| `reference_list[].lot_size` | integer | 每手股數（期貨合約乘數），如 50 |
| `reference_list[].stock_type` | string | 證券類型，固定為 `FUTURE` |
| `reference_list[].stock_name` | string | 合約英文名稱 |
| `reference_list[].sc_name` | string | 合約簡體中文名稱 |
| `reference_list[].tc_name` | string | 合約繁體中文名稱 |
| `reference_list[].list_time` | integer | 上市時間，Unix 毫秒時間戳；無上市時間記錄或連續合約為 0 |
| `reference_list[].future_valid` | boolean | 期貨字段有效標識，固定為 `true` |
| `reference_list[].future_main_contract` | boolean | 是否為主連合約 |
| `reference_list[].future_last_trade_time` | string | 期貨最後交易日，格式 `yyyy-MM-dd`（UTC）；連續合約（如主連、當月、下月）為空字符串 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "reference_list": [
      {
        "code": "HK.HSImain",
        "lot_size": 50,
        "stock_type": "FUTURE",
        "stock_name": "HSI Futures (NOV6)",
        "sc_name": "恒指期货主连 (2611)",
        "tc_name": "恒指期貨主連 (2611)",
        "list_time": 0,
        "future_valid": true,
        "future_main_contract": true,
        "future_last_trade_time": ""
      },
      {
        "code": "HK.HSI2611",
        "lot_size": 50,
        "stock_type": "FUTURE",
        "stock_name": "HSI NOV6",
        "sc_name": "恒指期货2611",
        "tc_name": "恒指期貨2611",
        "list_time": 0,
        "future_valid": true,
        "future_main_contract": false,
        "future_last_trade_time": "2026-11-27"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 缺失、格式不合法或長度超過 32 |
| -5 | backend_biz_error / internal_error | 數據查詢或處理異常 |
| -7 | invalid_symbol | `symbol` 對應的標的不存在 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 支持市場包括 `HK`、`US`、`SG`、`JP` 下的期貨合約；其他無期貨品種的市場返回空列表 `[]`。
- 傳入同一期貨品種下的任意合約（主連、當月/下月連續或具體月份合約），均返回該品種全量關聯合約列表。
- 傳入正股、指數或 ETF 等非期貨合法代碼（如 `HK.800000`、`HK.00700`），接口返回 `ret_code: 0` 且 `reference_list` 為空數組 `[]`。
