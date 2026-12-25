---
title: 分紅派息日曆
sidebar_position: 12
---

# 分紅派息日曆

<Badge type="info" text="GET" /> `/api/v1.0/quote/dividend-calendar`

按市場與除淨日查詢分紅派息日曆。傳入單個市場與日期（`yyyy-MM-dd`），返回當日除淨的標的代碼、名稱、方案說明、股權登記日、除淨日和派息日；支持使用 `page_flag` 與 `page_size` 翻頁。個股歷史分紅詳情請用 `quote.corporate_actions_dividends`；股息率排行請用 `quote.rank.dividend`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `market` | string | 查詢 | 是 | 市場代碼：`HK`（港股）、`US`（美股）、`SG`（新加坡）、`JP`（日本）、`MY`（馬來西亞）、`CN`（A 股）、`CA`（加拿大）、`AU`（澳大利亞） |
| `date` | string | 查詢 | 是 | 除淨日，格式 `yyyy-MM-dd`（按標的市場時區），如 `2026-09-18` |
| `page_flag` | string | 查詢 | 否 | 翻頁遊標（非負整數偏移量字符串，長度不超過 64 字節）；首頁留空，下一頁回傳上一頁的 `pagination.page_flag` |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 `50`，支持 `1`~`200` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/dividend-calendar?market=HK&date=2026-09-18&page_size=20" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 當日除淨的標的列表；無數據時為空數組 |
| `items[].code` | string | 標的代碼，如 `HK.00639` |
| `items[].name` | string | 標的名稱 |
| `items[].statement` | string | 分紅或公司行動方案說明；未提供時為 `null` |
| `items[].record_date` | string | 股權登記日，格式 `yyyy-MM-dd`（部分市場未公佈或不適用時返回 `"--"`） |
| `items[].ex_date` | string | 除淨日，格式 `yyyy-MM-dd` |
| `items[].dividend_payable_date` | string | 派息日，格式 `yyyy-MM-dd`（未公佈或不適用時返回 `"--"`） |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `total` | integer | 當日符合條件的標的記錄總數 |
| `completed` | boolean | 是否已到末頁；僅 `true` 時停止翻頁 |
| `page_flag` | string | 下一頁遊標；`completed` 為 `false` 時回傳給請求參數 `page_flag`，末頁為空串 `""` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "code": "HK.00639",
        "name": "首钢资源",
        "statement": "0.1 HKD Dividend Per Share",
        "record_date": "--",
        "ex_date": "2026-09-18",
        "dividend_payable_date": "2026-11-05"
      },
      {
        "code": "HK.06929",
        "name": "业聚医疗",
        "statement": "0.08 HKD Dividend Per Share",
        "record_date": "--",
        "ex_date": "2026-09-18",
        "dividend_payable_date": "2026-10-06"
      }
    ]
  },
  "pagination": {
    "total": 3,
    "completed": true,
    "page_flag": ""
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如 `market` 不在枚舉內、`date` 不是有效的 `yyyy-MM-dd` 日期或 `page_size` 超出範圍 |
| -5 | backend_biz_error / internal_error | 服務端業務錯誤或內部調用異常，例如 `page_flag` 非數字字符串 |
| -9 | permission_denied | 訪問策略拒絕 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | quota_unavailable | 限頻服務暫不可用 |

## 說明

- 日期均按標的市場所在時區解釋與返回；港股、A 股的 `record_date` 以及部分未明確派息日的標的可能返回 `"--"`。
- `market=CN` 返回滬深標的（`SH.` / `SZ.` 前綴）；`market=MY` 返回馬來西亞標的（`BMS.` 前綴）。
- `page_flag` 須為非負整數偏移量字符串；傳非數字字符串會導致 `-5 internal_error`。
