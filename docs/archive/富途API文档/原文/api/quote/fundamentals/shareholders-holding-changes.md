---
title: 持股變動
sidebar_position: 22
---

# 持股變動

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/shareholders/holding-changes`

獲取單隻股票的股東持股變動記錄，支持按持有人範圍與增減持方向篩選及多維度排序。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `HK.00700`、`US.AAPL` |
| `limit` | integer | 查詢 | 否 | 每頁條數，默認 `30`，最大 `50` |
| `next_key` | string | 查詢 | 否 | 翻頁遊標，首頁留空；續頁時回傳上一頁返回的 `pagination.next_key` |
| `sort_column` | integer | 查詢 | 否 | 排序列，默認 `1`：`1`=變動股數、`2`=持股日期、`3`=變動比例、`4`=變動金額、`5`=持股比例 |
| `sort_type` | integer | 查詢 | 否 | 排序方向，默認 `0`：`0`=降序、`1`=升序 |
| `filter_type` | integer | 查詢 | 否 | 增減持篩選，默認 `0`：`0`=不篩選、`1`=增持、`2`=減持、`3`=建倉、`4`=清倉 |
| `holder_category` | string | 查詢 | 否 | 持有人範圍，默認 `INSTITUTIONS`；可選 `INSTITUTIONS`（機構）、`INDIVIDUALS`（個人）、`CORPORATIONS`（公司法人）、`ALL`（全部） |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/shareholders/holding-changes?limit=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `changes` | object[] | 股東持股變動記錄列表 |
| `changes[].period_text` | string | 報告期文本（季度），格式 `YYYY/QN`，如 `2026/Q3` |
| `changes[].name` | string | 股東名稱；缺失時為 `null` |
| `changes[].holder_id` | integer | 股東 ID；缺失時為 `null` |
| `changes[].share_change_num` | integer | 持股變動數量（股；正數為增持，負數為減持） |
| `changes[].shares_change_price` | integer | 變動金額，單位為標的市場計價貨幣 |
| `changes[].share_ratio` | number | 持股比例（百分數，如 `0.279` 表示 `0.279%`） |
| `changes[].holder_type` | string | 股東類型英文名稱（詳見[命名詞典](/zh-hk/api/quote/naming-dictionary#holder-type)） |
| `changes[].holder_type_id` | integer | 股東類型 ID 枚舉值；缺失時為 `null` |
| `changes[].holding_date` | integer | 持股日期，Unix 毫秒時間戳 |
| `changes[].holding_date_str` | string | 持股日期字符串，格式 `yyyy-MM-dd`（UTC） |
| `changes[].share_ratio_change` | number | 持股比例變動（百分點，如 `0.124` 表示上升 `0.124` 個百分點） |
| `changes[].share_num` | integer | 當前持股數量（股） |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `has_more` | boolean | 是否還有下一頁；為 `false` 時停止翻頁 |
| `next_key` | string | 下一頁遊標，無更多頁時為 `"-1"` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "changes": [
      {
        "period_text": "2026/Q3",
        "name": "Strategic Advisers LLC",
        "holder_id": 22571957,
        "share_change_num": 11165685,
        "shares_change_price": 3840995640,
        "share_ratio": 0.279,
        "holder_type": "Traditional Investment Manager",
        "holder_type_id": 2,
        "holding_date": 1788105600000,
        "holding_date_str": "2026-08-30",
        "share_ratio_change": 0.124,
        "share_num": 25150945
      },
      {
        "period_text": "2026/Q3",
        "name": "Vanguard Capital Management, LLC",
        "holder_id": 1951572549,
        "share_change_num": 3633200,
        "shares_change_price": 1249820800,
        "share_ratio": 2.967,
        "holder_type": "Traditional Investment Manager",
        "holder_type_id": 2,
        "holding_date": 1790697600000,
        "holding_date_str": "2026-09-29",
        "share_ratio_change": 0.04,
        "share_num": 266898767
      }
    ]
  },
  "pagination": {
    "has_more": true,
    "next_key": "5"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式非法或查詢參數超出允許範圍 |
| -7 | invalid_symbol | 標的代碼不存在或未在證券庫中匹配到 |
| -10 | no_data | 合法標的但當前條件下無持股變動數據 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 支持 HK、US、JP、SG、CA、AU、KR、BMS 市場的正股；A 股（SH/SZ/BJ）、ETF 及衍生品無持股變動數據，返回 `-10 no_data`。
- 翻頁請以 `pagination.has_more` 為準：為 `true` 時將 `pagination.next_key` 回傳至 `next_key` 參數，為 `false` 時 `next_key` 為 `"-1"`。
