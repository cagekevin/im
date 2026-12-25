---
title: 日股業績預告修正
sidebar_position: 12
---

# 日股業績預告修正

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/financials/jp-performance-revised`

獲取日股（`JP.*`）公司歷次業績預告上調與下調修正記錄，包括髮布日期、財年、數據類型以及營業收入、營業利潤、經常利潤、歸普淨利潤的修正後數值與修正方向。僅支持 JP 市場，非 `JP.*` 標的返回 `-8 unsupported`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 日股代碼（僅支持 `JP.*`），如 `JP.7203`、`JP.6758` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/JP.7203/financials/jp-performance-revised" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `currency_code` | string | 貨幣代碼（ISO 4217），通常為 `JPY`；缺省時為 `null` |
| `items` | object[] | 歷次業績預告修正記錄列表 |
| `items[].announcement_date` | string | 發佈日期（東京時區），格式 `YYYY-MM-DD` |
| `items[].fy_end` | integer | 財年截止年月，格式 `YYYYMM`，如 `202703` |
| `items[].data_type` | string | 數據類型：`COMPANY_FORECAST`（公司預測值）、`COMPANY_ACTUAL`（公司實際值） |
| `items[].sales_value` | string | 營業收入指標值（十進制數字字符串） |
| `items[].sales_revised_type` | string | 營業收入修正方向：`FIRST`、`NOT_REVISED`、`UP`、`DOWN`、`UNKNOWN` |
| `items[].op_value` | string | 營業利潤指標值（十進制數字字符串） |
| `items[].op_revised_type` | string | 營業利潤修正方向：`FIRST`、`NOT_REVISED`、`UP`、`DOWN`、`UNKNOWN` |
| `items[].rp_value` | string | 經常利潤指標值（十進制數字字符串） |
| `items[].rp_revised_type` | string | 經常利潤修正方向：`FIRST`、`NOT_REVISED`、`UP`、`DOWN`、`UNKNOWN` |
| `items[].np_value` | string | 歸普淨利潤指標值（十進制數字字符串） |
| `items[].np_revised_type` | string | 歸普淨利潤修正方向：`FIRST`、`NOT_REVISED`、`UP`、`DOWN`、`UNKNOWN` |

**`*_revised_type` 取值**

| 取值 | 說明 |
| --- | --- |
| `FIRST` | 首次預告 |
| `NOT_REVISED` | 維持不變 |
| `UP` | 上調 |
| `DOWN` | 下調 |
| `UNKNOWN` | 未知 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "currency_code": "JPY",
    "items": [
      {
        "announcement_date": "2026-11-05",
        "data_type": "COMPANY_FORECAST",
        "fy_end": 202703,
        "np_revised_type": "UP",
        "np_value": "3570000000000",
        "op_revised_type": "UP",
        "op_value": "3900000000000",
        "rp_revised_type": "UP",
        "rp_value": "4960000000000",
        "sales_revised_type": "DOWN",
        "sales_value": "53500000000000"
      },
      {
        "announcement_date": "2026-05-08",
        "data_type": "COMPANY_ACTUAL",
        "fy_end": 202603,
        "np_revised_type": "UP",
        "np_value": "3848098000000",
        "op_revised_type": "DOWN",
        "op_value": "3766216000000",
        "rp_revised_type": "UP",
        "rp_value": "5152996000000",
        "sales_revised_type": "UP",
        "sales_value": "50684952000000"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 缺失或格式非法 |
| -7 | invalid_symbol | 標的代碼不存在或未在證券庫中匹配到 |
| -8 | unsupported | 非 `JP.*` 市場代碼 |
| -10 | no_data | 合法日股標的但無業績預告修正記錄 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 僅支持 `JP.*` 市場正股；傳入其他市場代碼返回 `-8 unsupported`。
- 最新一期達成率與預測對比請使用[日股業績達成率](./quote-financials-jp-performance-progress)。
