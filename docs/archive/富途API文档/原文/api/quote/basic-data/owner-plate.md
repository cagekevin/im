---
title: 所屬板塊
sidebar_position: 4
---

# 所屬板塊

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/owner-plate`

獲取單個標的所屬的行業、概念、地域或特色板塊列表，不支持期權、期貨與窩輪等衍生品。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`（如 `HK.00700`、`US.FUTU`、`SH.600036`、`BMS.1155`），最大長度 32 字節 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/owner-plate" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `sectors` | object[] | 所屬板塊列表；無所屬板塊的標的返回空數組 |
| `sectors[].name` | string | 被查詢標的英文名稱 |
| `sectors[].sc_name` | string | 被查詢標的簡體中文名稱 |
| `sectors[].tc_name` | string | 被查詢標的繁體中文名稱 |
| `sectors[].plate_code` | string | 板塊代碼，如 `HK.LIST1107`；板塊資料不在緩存中時省略 |
| `sectors[].plate_name` | string | 板塊英文名稱；板塊資料不在緩存中時省略 |
| `sectors[].plate_sc_name` | string | 板塊簡體中文名稱；板塊資料不在緩存中時省略 |
| `sectors[].plate_tc_name` | string | 板塊繁體中文名稱；板塊資料不在緩存中時省略 |
| `sectors[].plate_type` | string | 板塊類型，取值見下表 |

**plate_type 取值**

| 取值 | 說明 |
| --- | --- |
| `INDUSTRY` | 行業板塊 |
| `CONCEPT` | 概念板塊 |
| `REGION` | 地域板塊（A 股使用） |
| `SPECIAL` | 特色板塊 |
| `OTHER` | 其他板塊（如藍籌、成分股等分類） |
| `ALL` | 全量板塊集合 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "sectors": [
      {
        "name": "TENCENT",
        "plate_code": "HK.LIST1107",
        "plate_name": "Blue Chip",
        "plate_sc_name": "蓝筹股",
        "plate_tc_name": "藍籌股",
        "plate_type": "OTHER",
        "sc_name": "腾讯控股",
        "tc_name": "騰訊控股"
      },
      {
        "name": "TENCENT",
        "plate_code": "HK.LIST23363",
        "plate_name": "Digital Solution Services",
        "plate_sc_name": "数码解决方案服务",
        "plate_tc_name": "數碼解決方案服務",
        "plate_type": "INDUSTRY",
        "sc_name": "腾讯控股",
        "tc_name": "騰訊控股"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 路徑參數 `symbol` 格式不合法或超過 32 字節 |
| -5 | backend_biz_error / internal_error | 服務端異常或請求超時 |
| -7 | invalid_symbol | `symbol` 無法解析為已知證券 |
| -8 | unsupported | `symbol` 屬於不支持的衍生品品類（期權 `OPTION`、期貨 `FUTURE` 或窩輪 `WARRANT`） |
| -11 | rate_limited | 請求超過限頻策略 |

## 說明

- 支持正股、ETF、指數等基礎證券（馬來西亞股票前綴為 `BMS`，如 `BMS.1155`）；單次僅查詢一個標的。
- 屬於期權、期貨或窩輪的標的會直接返回 `-8`（`unsupported`）。
