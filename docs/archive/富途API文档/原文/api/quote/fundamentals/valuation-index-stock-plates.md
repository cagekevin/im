---
title: 指數所屬板塊
sidebar_position: 16
---

# 指數所屬板塊

<Badge type="info" text="GET" /> `/api/v1.0/quote/valuation/index-stock-plates`

獲取指定指數成分股所屬的行業板塊列表，可用於[指數成分股估值](./valuation-index-stocks)接口的 `filter_security` 參數篩選。傳入非指數標的或無估值覆蓋的指數時返回 `-10 no_data`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 查詢 | 是 | 指數代碼，格式 `MARKET.CODE`，如 `HK.800000` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/valuation/index-stock-plates?symbol=HK.800000" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `plate_list` | object[] | 指數成分股所屬板塊列表 |
| `plate_list[].symbol` | string | 板塊代碼，格式 `MARKET.CODE`，如 `HK.LIST1001` |
| `plate_list[].name` | string | 板塊英文名稱 |
| `plate_list[].sc_name` | string | 板塊簡體中文名稱 |
| `plate_list[].tc_name` | string | 板塊繁體中文名稱 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "plate_list": [
      {
        "symbol": "HK.LIST1001",
        "name": "Dairy",
        "sc_name": "乳制品",
        "tc_name": "乳製品"
      },
      {
        "symbol": "HK.LIST1002",
        "name": "Procurement & Supply Chain Management",
        "sc_name": "采购及供应链管理",
        "tc_name": "採購及供應鏈管理"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 缺失或格式不合法（需為 `MARKET.CODE` 格式） |
| -7 | invalid_symbol | 指數代碼不存在 |
| -10 | no_data | 非指數標的或該指數暫無估值所屬板塊數據 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |
| -13 | quota_unavailable | 限頻服務暫不可用 |
