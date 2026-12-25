---
title: 分紅派息
sidebar_position: 17
---

# 分紅派息

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/corporate-actions/dividends`

獲取單隻股票的歷史分紅派息記錄，按時間倒序返回，包含方案、每股現金分紅、股利支付率、分紅類型、處理狀態、關鍵日期和部分市場的歷史累計統計。無派息記錄時返回空列表；無需實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，例：`HK.00700`、`US.AAPL`，最多 32 字節 |
| `min_payable_date` | string | 查詢 | 否 | 派息日起點（含），格式 `YYYY-MM-DD`，按 `UTC+08:00` 當日 `00:00` 解析；省略則不限下界 |
| `max_payable_date` | string | 查詢 | 否 | 派息日終點（不含），格式 `YYYY-MM-DD`，按 `UTC+08:00` 當日 `00:00` 解析；省略則不限上界 |

按派息日（`dividend_payable_date`，不是除息日）篩選。可只傳一個邊界，也可都不傳；同時傳入時須滿足 `min_payable_date < max_payable_date`。日期無效或區間不合法時返回 `-3 invalid_parameter`。

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/corporate-actions/dividends?min_payable_date=2026-06-01&max_payable_date=2026-07-01" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `dividend_list` | object[] | 歷史分紅派息記錄列表（最多 100 條）；無派息記錄時為空數組 `[]` |
| `dividend_list[].fiscal_year` | string | 財年字符串，例：`2025`；僅港股與 A 股填充，其它市場為 `null` 或空字符串 |
| `dividend_list[].statement` | string | 分紅派息英文描述（自由文本），港美股與亞太等市場為 `Cash Dividend: X CCY Per Share`，A 股為 `Cash Dividend: X CNY Per 10 Shares (Before Tax)` |
| `dividend_list[].process` | string | 事件處理狀態：`Implementation`（已實施）或 `Plan`（預案）；僅港股與 A 股填充，其它市場為 `null` 或空字符串 |
| `dividend_list[].dividend_per_share` | number | 每股現金分紅（按報告幣種）；僅港股、美股及部分市場（如韓股）提供結構化金額，A 股及新加坡/日本/澳大利亞/馬來西亞等市場返回 `0`（具體金額見 `statement`） |
| `dividend_list[].currency` | string | 派息幣種，如 `HKD`、`USD`、`KRW`；A 股及新加坡/日本/澳大利亞/馬來西亞等未單獨提供幣種時省略 |
| `dividend_list[].payout_ratio` | number | 股利支付率（百分數，如 `79.000436` 表示約 `79.00%`）；僅 A 股提供，其它市場省略 |
| `dividend_list[].dividend_type` | string | 分紅類型描述，如 `Regular Cash`；僅新加坡/日本/澳大利亞/馬來西亞/加拿大等市場及部分 ETF 有值時提供，其它市場省略 |
| `dividend_list[].ex_date` | string | 除權除息日，格式 `yyyy/MM/dd`（缺數據時為空字符串或 `"--"`） |
| `dividend_list[].record_date` | string | 股權登記日，格式 `yyyy/MM/dd`（缺數據時為空字符串或 `"--"`） |
| `dividend_list[].dividend_payable_date` | string | 派息日，格式 `yyyy/MM/dd`（未公佈或缺失時為空字符串或 `"--"`） |
| `dividend_list[].pub_date` | string | 公告日，格式 `yyyy/MM/dd`（缺數據時為空字符串或 `"--"`） |
| `total_dividend_count` | integer | 歷史累計分紅次數；美股與韓股等不提供該字段時省略 |
| `total_dividend_money` | number | 歷史累計分紅金額；港股與 A 股為公司累計派息總金額（按報告幣種），新加坡/日本/澳大利亞/馬來西亞等市場為累計每股派息金額；美股與韓股等不提供時省略 |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `limit_reached` | boolean | 返回 100 條時為 `true`，不足 100 條時為 `false`；達到上限不代表一定還有數據 |
| `has_more` | boolean | 不足 100 條時為 `false`；達到 100 條時為 `null`（是否還有數據未知） |

單次最多返回 100 條，不提供遊標。若 `pagination.limit_reached=true`，無法區分恰好 100 條與結果被截斷；請將派息日區間拆成不重疊的小區間分別查詢。

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "total_dividend_count": 26,
    "total_dividend_money": 220851421161.2,
    "dividend_list": [
      {
        "fiscal_year": "2025",
        "statement": "Cash Dividend: 5.30000 HKD Per Share",
        "dividend_per_share": 5.3,
        "currency": "HKD",
        "process": "Implementation",
        "ex_date": "2026/05/15",
        "record_date": "2026/05/18",
        "dividend_payable_date": "2026/06/01",
        "pub_date": "2026/03/18"
      }
    ]
  },
  "pagination": {
    "limit_reached": false,
    "has_more": false
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式非法、派息日格式或日期無效，或 `min_payable_date >= max_payable_date` |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | 標的代碼不存在 |
| -8 | unsupported | 不支持的市場前綴 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 支持港股、美股、A 股（`SH` / `SZ` / `BJ`）、新加坡、日本、澳大利亞、加拿大、馬來西亞（`BMS`）及韓國等市場；無派息記錄的標的（如部分成長股、ETF、債券、期權、期貨或指數）返回空 `dividend_list`。
- 不同市場返回字段存在差異：結構化每股金額主要在港股、美股及韓股填充，A 股返回 `payout_ratio`，新加坡/日本/澳大利亞/馬來西亞等市場返回 `dividend_type`。
- 統計摘要與年度彙總請用 `GET /api/v1.0/quote/{symbol}/corporate-actions/dividend-statistics`，復權因子請用 `GET /api/v1.0/quote/{symbol}/corporate-actions/rehab`。
