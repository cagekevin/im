---
title: 板塊列表
sidebar_position: 4
---

# 板塊列表

<Badge type="info" text="GET" /> `/api/v1.0/quote/plate-list`

獲取指定市場和板塊分類下的全部板塊信息。返回的板塊 `code` 可直接用於行情訂閱或查詢板塊成分股。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `market` | string | 查詢 | 是 | 市場代碼：`HK`、`US`、`SH`、`SZ`、`SG`、`JP`、`AU`、`CA`、`MY`、`KR`；`SH` 與 `SZ` 共用 A 股板塊集合 |
| `plate_class` | string | 查詢 | 是 | 板塊分類：`ALL`（全部）、`INDUSTRY`（行業）、`REGION`（地域，僅支持 `SH` 與 `SZ`）、`CONCEPT`（概念）、`OTHER`（其他） |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/plate-list?market=HK&plate_class=INDUSTRY" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `plate_list` | object[] | 板塊列表；無數據時為空數組 |
| `plate_list[].code` | string | 板塊代碼（含市場前綴），如 `HK.LIST1270` |
| `plate_list[].plate_name` | string | 板塊英文名稱 |
| `plate_list[].sc_name` | string | 板塊簡體中文名稱 |
| `plate_list[].tc_name` | string | 板塊繁體中文名稱 |
| `plate_list[].plate_id` | string | 板塊 ID（不含市場前綴），如 `LIST1270` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "plate_list": [
      {
        "code": "HK.LIST1270",
        "plate_id": "LIST1270",
        "plate_name": "Apparel Retailers",
        "sc_name": "服装零售商",
        "tc_name": "服裝零售商"
      },
      {
        "code": "HK.LIST1083",
        "plate_id": "LIST1083",
        "plate_name": "Catering",
        "sc_name": "餐饮",
        "tc_name": "餐飲"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `market` 或 `plate_class` 缺失或不在允許範圍內 |
| -5 | backend_biz_error / internal_error | 數據查詢或服務異常 |
| -8 | unsupported | `plate_class` 為 `REGION` 但 `market` 不是 `SH` 或 `SZ` |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 獲取板塊內的成分股列表請使用 [板塊成分股](./plate-stock)。
