---
title: 財務報表
sidebar_position: 7
---

# 財務報表

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/financials/statements`

獲取公司利潤表、資產負債表、現金流量表或主要指標明細數據，按財報期返回。已內聯英文字段名 `display_name` 與數值口徑 `value_type`，過濾純分組標題行，並通過頂層 `pagination.next_key` 複合遊標翻頁。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `HK.00700`、`US.AAPL` |
| `statement_type` | integer | 查詢 | 否 | 報表類型，默認 `1`：`1`=利潤表、`2`=資產負債表、`3`=現金流量表、`4`=主要指標 |
| `financial_type` | integer | 查詢 | 否 | 財報期類型選擇器，默認 `10`。具體期：`1`=Q1 單季、`2`=Q2 單季、`3`=Q3 單季、`4`=Q4 單季、`5`=Q6 累計、`6`=Q9 累計、`7`=年報；多期選擇：`9`=全部單季報、`10`=單季報+年報、`11`=全部累計季報 |
| `currency_code` | string | 查詢 | 否 | 貨幣代碼（ISO 4217 大寫字母），如 `CNY`、`USD`、`HKD`；不傳則返回報表原始披露幣種 |
| `next_key` | string | 查詢 | 否 | 翻頁遊標，首頁留空；下一頁原樣回傳上一次響應的 `pagination.next_key`，當 `pagination.has_more` 為 `false` 時停止 |
| `limit` | integer | 查詢 | 否 | 每頁財報期條數，默認 `10`，範圍 `1~50` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/financials/statements?statement_type=1&financial_type=10&limit=1" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `report_list` | object[] | 按財報期排列的財務報表列表 |
| `report_list[].date_time` | integer | 財報報告期，Unix 毫秒時間戳 |
| `report_list[].fiscal_year` | integer | 財年；缺省時為 `null` |
| `report_list[].financial_type` | integer | 本期具體財報期類型代碼（出參為具體期）：`1`=Q1、`2`=Q2、`3`=Q3、`4`=Q4、`5`=Q6 累計、`6`=Q9 累計、`7`=年報；缺省時為 `null` |
| `report_list[].structure` | integer | 本期所屬財報結構編號（決定 `item_list` 字段集，隨市場與行業而異），取值見下方枚舉表 |
| `report_list[].structure_name` | string | 財報結構名稱（`structure` 的可讀映射），如 `NORMAL_HK`、`NORMAL_MSTAR`；未知結構為空串 |
| `report_list[].period_text` | string | 財報期文本（財年 + 期類型後綴），如 `2026/Q3` |
| `report_list[].currency_code` | string | 貨幣代碼（ISO 4217），如 `CNY`、`USD`；缺省時為 `null` |
| `report_list[].accounting_standards` | string | 會計準則，如 `IAS`、`HKAS`、`US_GAAP`、`CAS (2007)`；主要指標（`statement_type=4`）無會計準則時為空串 |
| `report_list[].auditor_report` | string | 審計意見（多在年報返回，季報通常為 `null`），如 `Unqualified Opinion`；無數據時為 `null` |
| `report_list[].item_list` | object[] | 本期報表字段明細列表 |
| `report_list[].item_list[].field_id` | integer | 財務字段 ID |
| `report_list[].item_list[].display_name` | string | 字段英文名，如 `Total Revenue`、`Cost of Revenue`；無對應名稱時為空串 |
| `report_list[].item_list[].value_type` | string | 數值口徑：`amount`=原始數值（具體單位取決於指標本身，可為以該報告期 `currency_code` 計價的金額、每股數值、無量綱比率或週轉倍數）、`percent`=百分數（已乘 100）；未知時為空串 |
| `report_list[].item_list[].data` | number | 字段數值；當 `value_type` 為 `percent` 時如 `47.86` 表示 `47.86%`；無數據時為 `null` |
| `report_list[].item_list[].yoy` | number | 同比增長率（百分數）；無同比數據時為 `null` |
| `report_list[].item_list[].qoq` | number | 環比增長率（百分數）；年報或無環比數據時為 `null` |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `has_more` | boolean | 是否還有下一頁 |
| `next_key` | string | 複合翻頁遊標，原樣回傳為下次請求的 `next_key` 參數；無更多頁時為 `"-1"` |

**`structure` 與 `structure_name` 取值**

| 取值 | structure_name | 含義（市場 × 行業） |
| --- | --- | --- |
| `1` | `NORMAL_KCB` | 科創板 - 普通 |
| `2` | `BANK_KCB` | 科創板 - 金融 |
| `3` | `NORMAL_A` | A 股 - 普通 |
| `4` | `BANK_A` | A 股 - 金融 |
| `5` | `NORMAL_HK` | 港股 - 普通 |
| `6` | `BANK_HK` | 港股 - 銀行 |
| `7` | `INSURANCE_HK` | 港股 - 保險 |
| `8` | `NORMAL_MSTAR` | 美 / 新 / 加 / 澳股 - 普通 |
| `9` | `BANK_MSTAR` | 美 / 新 / 加 / 澳股 - 銀行 |
| `10` | `INSURANCE_MSTAR` | 美 / 新 / 加 / 澳股 - 保險 |
| `11` | `NONNORMAL_MSTAR` | 美 / 新 / 加 / 澳股 - 普通（非標準） |
| `12` | `NONBANK_MSTAR` | 美 / 新 / 加 / 澳股 - 銀行（非標準） |
| `13` | `NONINSURANCE_MSTAR` | 美 / 新 / 加 / 澳股 - 保險（非標準） |
| `14` | `NORMAL_MAIN_INDEX_US` | 美股主要指標 - 普通 |
| `15` | `BANK_MAIN_INDEX_US` | 美股主要指標 - 銀行 |
| `16` | `INSURANCE_MAIN_INDEX_US` | 美股主要指標 - 保險 |
| `17` | `NORMAL_MAIN_INDEX_MSTAR` | 新 / 加 / 澳股主要指標 - 普通 |
| `18` | `BANK_MAIN_INDEX_MSTAR` | 新 / 加 / 澳股主要指標 - 銀行 |
| `19` | `INSURANCE_MAIN_INDEX_MSTAR` | 新 / 加 / 澳股主要指標 - 保險 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "report_list": [
      {
        "accounting_standards": "IAS",
        "auditor_report": null,
        "currency_code": "CNY",
        "date_time": 1790697600000,
        "financial_type": 3,
        "fiscal_year": 2026,
        "item_list": [
          {
            "data": 207336000000,
            "display_name": "Total Revenue",
            "field_id": 1,
            "qoq": 1.245696706301731,
            "value_type": "amount",
            "yoy": 7.500946238120175
          },
          {
            "data": 207336000000,
            "display_name": "Operating Revenue",
            "field_id": 2,
            "qoq": 1.245696706301731,
            "value_type": "amount",
            "yoy": 7.500946238120175
          },
          {
            "data": 91425000000,
            "display_name": "Cost of Revenue",
            "field_id": 5,
            "qoq": 5.874791550861589,
            "value_type": "amount",
            "yoy": 8.74736829584518
          }
        ],
        "period_text": "2026/Q3",
        "structure": 5,
        "structure_name": "NORMAL_HK"
      }
    ]
  },
  "pagination": {
    "has_more": true,
    "next_key": "1790697601|2026_3"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式非法、`statement_type` 或 `financial_type` 不在允許範圍內，或 `limit` 超出 `1~50` |
| -7 | invalid_symbol | 標的代碼不存在或未在證券庫中匹配到 |
| -8 | unsupported | 不支持的市場前綴 |
| -10 | no_data | 合法標的但該報表或期類型無數據（如 ETF、指數、期貨等非公司品類） |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 支持市場：HK / US / SH / SZ / BJ / SG / JP / CA / AU / KR / MY（`BMS.*`）。
- 支持品類：披露公開財報的公司類標的；指數、板塊、ETF、基金、窩輪、期權、期貨等無財務報表數據，返回 `-10 no_data`。
- 翻頁時必須原樣傳入上一次響應的 `pagination.next_key`（含 `|` 分隔的日期與唯一鍵），以區分同日披露的 Q4 與年報。
