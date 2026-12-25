---
title: 公司簡介
sidebar_position: 1
---

# 公司簡介

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/company/profile`

獲取公司詳情標籤列表（公司簡介、上市信息、關鍵指標等以標籤名/標籤值展示的靜態資料）。ETF 自動返回基金資料標籤（不含 `attribute_type`），信託/REIT 與正股同源，期貨、期權等衍生品返回 `-8 unsupported`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `HK.00700`、`US.AAPL` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/company/profile" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 公司或基金資料標籤列表 |
| `items[].name` | string | 標籤名，如 `Symbol`、`Company Name`、`Listing Date`；缺省時為 `null` |
| `items[].value` | string | 標籤值（展示文本，可能為字符串、數字、日期或 URL），如 `TENCENT`、`Jun 16, 2004`；缺省時為 `null` |
| `items[].field_type` | integer | 標籤展示類型枚舉：`0`=文本、`1`=鏈接、`2`=獨立標題；缺省時為 `null` |
| `items[].attribute_type` | integer | 標籤語義類型穩定枚舉（獨立於本地化 `name` 文本）；缺省時為 `null`，ETF 標的省略該字段 |

**`field_type` 取值**

| 取值 | 說明 |
| --- | --- |
| `0` | 文本（SourceText） |
| `1` | 鏈接（LinkType） |
| `2` | 獨立標題（IndependentTitle） |

**`attribute_type` 取值**

| 取值 | 含義 | 取值 | 含義 | 取值 | 含義 |
| --- | --- | --- | --- | --- | --- |
| `1` | A 股簡稱 | `19` | 公司地址 | `37` | 董事長 |
| `2` | A 股代碼 | `20` | 辦公地址 | `38` | 法人代表 |
| `3` | B 股簡稱 | `21` | 辦公地址郵編 | `39` | 董事會祕書 |
| `4` | B 股代碼 | `22` | 註冊地址 | `40` | 營業執照號 |
| `5` | H 股簡稱 | `23` | 公司網址 | `41` | 會計師事務所 |
| `6` | H 股代碼 | `24` | 城市 | `42` | 證券事務代表 |
| `7` | 代碼（Symbol） | `25` | 國家 | `43` | 法律顧問 |
| `8` | ISIN | `26` | 郵編 | `44` | 公司類別 |
| `9` | 公司名稱 | `27` | 傳真 | `45` | 合資格會計師 |
| `10` | 上市時間 | `28` | 郵箱 | `46` | 審計機構 |
| `11` | 發行價 | `29` | 公司簡介 | `47` | 註冊辦事處 |
| `12` | 發行數量 | `30` | CEO | `48` | 總辦事處及主要營業地點 |
| `13` | 成立日期 | `31` | 證券類型 | `49` | IR 鏈接 |
| `14` | 上市交易所 | `32` | ADS 轉換比例 | `50` | 所屬行業 |
| `15` | 所屬市場 | `33` | 省份（A 股） | `51` | 所在地區 |
| `16` | 電話 | `34` | 州（美股） | `52` | 總經理 |
| `17` | 年結日 | `35` | 公司業務 | `53` | 股份登記處（目前僅 AU） |
| `18` | 員工數量 | `36` | 經營範圍 | — | — |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "attribute_type": 7,
        "field_type": 0,
        "name": "Symbol",
        "value": "00700"
      },
      {
        "attribute_type": 9,
        "field_type": 0,
        "name": "Company Name",
        "value": "TENCENT"
      },
      {
        "attribute_type": 8,
        "field_type": 0,
        "name": "ISIN",
        "value": "KYG875721634"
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
| -8 | unsupported | 品類不支持（如期貨、期權等衍生品）或不支持的市場前綴 |
| -10 | no_data | 合法標的但當前無公司資料 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 支持市場：HK / US / SH / SZ / BJ / SG / JP / CA / AU / KR / MY（`BMS.*`）。
- 支持品類：正股、ETF、信託/REIT；期貨、期權等衍生品返回 `-8 unsupported`，指數返回 `-10 no_data`。
- ETF 標的僅返回基金資料標籤（如 `ETF Name`、`Net Asset Value`、`Target Index` 等），且不包含 `attribute_type`。
