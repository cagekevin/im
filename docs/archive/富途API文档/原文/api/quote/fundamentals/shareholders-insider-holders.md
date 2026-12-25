---
title: 內部人持股
sidebar_position: 25
---

# 內部人持股

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/shareholders/insider-holders`

獲取公司內部人（董事、高管等）的持股列表及買/賣彙總統計。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `US.AAPL`、`JP.7203` |
| `next_key` | string | 查詢 | 否 | 翻頁遊標，首頁留空；續頁時回傳上一頁返回的 `pagination.next_key` |
| `limit` | integer | 查詢 | 否 | 每頁條數，默認 `10`，最大 `30` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.AAPL/shareholders/insider-holders?limit=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `insiders` | object[] | 內部人持股列表；無內部人數據時為空數組 |
| `insiders[].holder_id` | integer | 內部人 ID |
| `insiders[].name` | string | 內部人姓名；缺失時為 `null` |
| `insiders[].title` | string | 內部人職位；缺失時為 `null` |
| `insiders[].holder_quantity` | integer | 持股數量（股） |
| `insiders[].holder_pct` | number | 持股比例（百分數，如 `0.024` 表示 `0.024%`） |
| `insiders[].insider_total_count` | integer | 該公司內部人總數 |
| `insiders[].insider_bought_count` | integer | 有買入交易的內部人數 |
| `insiders[].insider_sold_count` | integer | 有賣出交易的內部人數 |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `total` | integer | 內部人記錄總數 |
| `has_more` | boolean | 是否還有下一頁；為 `false` 時停止翻頁 |
| `next_key` | string | 下一頁遊標，無更多頁時為 `"-1"` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "insiders": [
      {
        "holder_id": 234085,
        "name": "Arthur Levinson",
        "title": "Lead Independent Director",
        "holder_quantity": 3615576,
        "holder_pct": 0.024,
        "insider_total_count": 18,
        "insider_bought_count": 4,
        "insider_sold_count": 8
      },
      {
        "holder_id": 169600,
        "name": "Timothy Cook",
        "title": "Executive Chairperson",
        "holder_quantity": 3237843,
        "holder_pct": 0.022,
        "insider_total_count": 18,
        "insider_bought_count": 4,
        "insider_sold_count": 8
      }
    ]
  },
  "pagination": {
    "total": 18,
    "has_more": true,
    "next_key": "5"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式非法或 `limit` 超出上限 `30` |
| -7 | invalid_symbol | 標的代碼不存在或未在證券庫中匹配到 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 覆蓋具有內部人持股申報制度的市場（以美股為主，實測包含 JP、AU、CA 正股）。
- 港股、A 股及 ETF 等無該制度的標的返回 `insiders: []` 且 `pagination.has_more: false`、`pagination.next_key: "-1"`。
