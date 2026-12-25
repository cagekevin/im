---
title: 牛熊證街貨分佈
sidebar_position: 33
---

# 牛熊證街貨分佈

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/cbbc/distribution`

獲取港股正股（個股或指數）在指定交易日和回收價粒度下的牛熊證街貨分佈。不傳 `date` 或 `interval` 時，默認使用 `GET /api/v1.0/quote/{symbol}/cbbc/basic-info` 返回的最新交易日與默認粒度；`count` 指定離收市價最近的區間個數，默認 `10`。價格已還原為實際貨幣單位，無需實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 港股正股代碼，格式 `MARKET.CODE`，如 `HK.00700`、`HK.800000`（最多 32 字符） |
| `date` | string | 查詢 | 否 | 交易日，格式 `yyyy-MM-dd`；不傳或傳空串 `""` 時取最新交易日 |
| `interval` | integer | 查詢 | 否 | 回收價粒度（正整數，如 `5` 表示 5 港元）；傳 `0`（默認）或不傳時使用默認粒度 |
| `count` | integer | 查詢 | 否 | 離收市價最近的區間個數，默認 `10`，範圍 1~50 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/cbbc/distribution?count=10" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `currency` | string | 正股報價貨幣（如 `HKD`）；部分指數正股無報價貨幣時省略 |
| `bulls` | object[] | 牛證回收價區間分佈列表，按回收價區間從高到低排列；無數據時為空數組 `[]` |
| `bulls[].lower` | string | 回收價區間下界（十進制字符串，已還原） |
| `bulls[].upper` | string | 回收價區間上界（十進制字符串，已還原） |
| `bulls[].shares` | integer | 區間內相對街貨股數 |
| `bulls[].variation` | integer | 相對街貨變化量（較前一交易日，可為負值） |
| `bulls[].index_pages` | integer | 相對期指張數（僅指數正股返回，個股正股省略） |
| `bulls[].index_page_variation` | integer | 相對期指張數變化量（僅指數正股返回，個股正股省略） |
| `bulls[].heavy_cargo` | boolean | 是否為當前分佈中的全局重貨區 |
| `bulls[].largest_increase` | boolean | 是否為當前分佈中街貨新增最多的區間 |
| `bears` | object[] | 熊證回收價區間分佈列表，按回收價區間從低到高排列；無數據時為空數組 `[]` |
| `bears[].lower` | string | 回收價區間下界（十進制字符串，已還原） |
| `bears[].upper` | string | 回收價區間上界（十進制字符串，已還原） |
| `bears[].shares` | integer | 區間內相對街貨股數 |
| `bears[].variation` | integer | 相對街貨變化量（較前一交易日，可為負值） |
| `bears[].index_pages` | integer | 相對期指張數（僅指數正股返回，個股正股省略） |
| `bears[].index_page_variation` | integer | 相對期指張數變化量（僅指數正股返回，個股正股省略） |
| `bears[].heavy_cargo` | boolean | 是否為當前分佈中的全局重貨區 |
| `bears[].largest_increase` | boolean | 是否為當前分佈中街貨新增最多的區間 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "bears": [
      {
        "heavy_cargo": false,
        "largest_increase": true,
        "lower": "385",
        "shares": 11960,
        "upper": "389.99",
        "variation": 11960
      },
      {
        "heavy_cargo": false,
        "largest_increase": false,
        "lower": "390",
        "shares": 0,
        "upper": "394.99",
        "variation": 0
      }
    ],
    "bulls": [
      {
        "heavy_cargo": false,
        "largest_increase": false,
        "lower": "335",
        "shares": 100529,
        "upper": "339.99",
        "variation": -19711
      },
      {
        "heavy_cargo": false,
        "largest_increase": false,
        "lower": "330",
        "shares": 48895,
        "upper": "334.99",
        "variation": 4170
      }
    ],
    "currency": "HKD"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式不合法、`date` 非有效 `yyyy-MM-dd` 日期、`interval` 小於 0 或非整數、`count` 超出 1~50 |
| -5 | backend_biz_error / internal_error | 非港股正股、標的無牛熊證數據，或服務調用異常、超時 |
| -7 | invalid_symbol | 標的在證券庫中不存在 |
| -11 | rate_limited | 請求頻率超出限制 |
