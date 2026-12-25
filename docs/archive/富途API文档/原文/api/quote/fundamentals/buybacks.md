---
title: 股票回購
sidebar_position: 18
---

# 股票回購

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/corporate-actions/buybacks`

獲取公司股票回購歷史記錄，按標的市場分別返回港股（`hk_buy_back_list`）或 A 股（`a_buy_back_list`）口徑數據；美股及其他市場無記錄時兩列表均返回 `null`。支持遊標分頁，無需實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，例：`HK.00700`、`SH.600519`，最多 32 字節 |
| `next_key` | string | 查詢 | 否 | 翻頁遊標，首頁留空，續頁回傳上次響應 `pagination.next_key`，無更多頁時為 `"-1"` |
| `limit` | integer | 查詢 | 否 | 每頁返回條數，默認 `10`，最大 `50` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/corporate-actions/buybacks?limit=1" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `hk_buy_back_list` | object[] | 港股回購記錄列表；非港股或無記錄時為 `null` |
| `hk_buy_back_list[].publ_date` | integer | 公告日期，Unix 毫秒時間戳；缺失時省略 |
| `hk_buy_back_list[].publ_date_str` | string | 公告日期字符串（按市場時區），格式 `yyyy-MM-dd`；缺失時省略 |
| `hk_buy_back_list[].end_date` | integer | 回購結束日，Unix 毫秒時間戳；缺失時省略 |
| `hk_buy_back_list[].end_date_str` | string | 回購結束日字符串（按市場時區），格式 `yyyy-MM-dd`；缺失時省略 |
| `hk_buy_back_list[].buy_back_money` | number | 回購金額（按報告幣種，幣種見 `currency`）；缺失時為 `null` |
| `hk_buy_back_list[].currency` | string | 回購金額與價格幣種（港股通常為 `HKD`，部分標的為 `GBP`、`CNY` 等）；缺失時為 `null` |
| `hk_buy_back_list[].buy_back_sum` | integer | 回購股數；缺失時省略 |
| `hk_buy_back_list[].percentage` | number | 本次回購佔總股本比例（百分數，如 `0.002632` 表示 `0.002632%`）；缺失時省略 |
| `hk_buy_back_list[].high_price` | number | 本次回購最高價（按報告幣種，幣種見 `currency`）；缺失時為 `null` |
| `hk_buy_back_list[].low_price` | number | 本次回購最低價（按報告幣種，幣種見 `currency`）；缺失時為 `null` |
| `hk_buy_back_list[].cumulative_sum` | integer | 年初迄今累計回購股數；缺失時省略 |
| `hk_buy_back_list[].cumulative_percentage` | number | 年初迄今累計回購佔總股本比例（百分數，如 `0.55347` 表示 `0.55347%`）；缺失時省略 |
| `hk_buy_back_list[].share_type` | string | 股份類型，例：`Ordinary shares`；缺失時為 `null` |
| `a_buy_back_list` | object[] | A 股回購記錄列表；非 A 股或無記錄時為 `null` |
| `a_buy_back_list[].change_reg_date` | integer | 變更登記日，Unix 毫秒時間戳；未登記時省略 |
| `a_buy_back_list[].change_reg_date_str` | string | 變更登記日字符串（按市場時區），格式 `yyyy-MM-dd`；未登記時省略 |
| `a_buy_back_list[].change_date` | integer | 變動日期，Unix 毫秒時間戳；未變動時省略 |
| `a_buy_back_list[].change_date_str` | string | 變動日期字符串（按市場時區），格式 `yyyy-MM-dd`；未變動時省略 |
| `a_buy_back_list[].event_proce_desc` | string | 事件進度描述，例：`Implementation completed`、`Under implementation`；缺失時為 `null` |
| `a_buy_back_list[].advance_date` | integer | 預案日期，Unix 毫秒時間戳；缺失時省略 |
| `a_buy_back_list[].advance_date_str` | string | 預案日期字符串（按市場時區），格式 `yyyy-MM-dd`；缺失時省略 |
| `a_buy_back_list[].meet_pass_date` | integer | 股東大會通過日，Unix 毫秒時間戳；未披露或未通過時省略 |
| `a_buy_back_list[].meet_pass_date_str` | string | 股東大會通過日字符串（按市場時區），格式 `yyyy-MM-dd`；未披露或未通過時省略 |
| `a_buy_back_list[].start_date` | integer | 回購開始日，Unix 毫秒時間戳；缺失時省略 |
| `a_buy_back_list[].start_date_str` | string | 回購開始日字符串（按市場時區），格式 `yyyy-MM-dd`；缺失時省略 |
| `a_buy_back_list[].end_date` | integer | 回購結束日，Unix 毫秒時間戳；缺失時省略 |
| `a_buy_back_list[].end_date_str` | string | 回購結束日字符串（按市場時區），格式 `yyyy-MM-dd`；缺失時省略 |
| `a_buy_back_list[].pay_date` | integer | 支付日期，Unix 毫秒時間戳；無獨立支付日期時省略 |
| `a_buy_back_list[].pay_date_str` | string | 支付日期字符串（按市場時區），格式 `yyyy-MM-dd`；無獨立支付日期時省略 |
| `a_buy_back_list[].seller` | string | 出讓方（股份被回購方），例：`Public shareholders`；缺失時為 `null` |
| `a_buy_back_list[].buy_back_mode` | string | 回購方式，例：`Centralized bidding`、`Agreement repurchase`；缺失時為 `null` |
| `a_buy_back_list[].share_type` | string | 股份類型，例：`A shares in circulation`；缺失時為 `null` |
| `a_buy_back_list[].buy_back_sum` | integer | 已回購股數；未實施完成或缺失時省略 |
| `a_buy_back_list[].buy_back_money` | number | 已回購金額（CNY）；未實施完成或缺失時為 `null` |
| `a_buy_back_list[].percentage` | number | 回購佔總股本比例（百分數）；未實施完成或缺失時省略 |
| `a_buy_back_list[].value_floor` | number | 擬回購金額下限（CNY）；未設置時為 `null` |
| `a_buy_back_list[].value_ceiling` | number | 擬回購金額上限（CNY）；未設置時為 `null` |
| `a_buy_back_list[].price_floor` | number | 擬回購價格下限（CNY）；未設置時為 `null` |
| `a_buy_back_list[].price_ceiling` | number | 擬回購價格上限（CNY）；未設置時為 `null` |
| `a_buy_back_list[].volume_floor` | integer | 擬回購數量下限（股）；未設置時為 `null` |
| `a_buy_back_list[].volume_ceiling` | integer | 擬回購數量上限（股）；未設置時為 `null` |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `pagination.has_more` | boolean | 是否還有下一頁 |
| `pagination.next_key` | string | 下一頁遊標，下次請求回傳 `next_key`；無更多頁時為 `"-1"` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "a_buy_back_list": null,
    "hk_buy_back_list": [
      {
        "buy_back_money": 100385040,
        "buy_back_sum": 240000,
        "cumulative_percentage": 0.55347,
        "cumulative_sum": 50465700,
        "currency": "HKD",
        "end_date": 1791993600000,
        "end_date_str": "2026-10-15",
        "high_price": 422.4,
        "low_price": 414.2,
        "percentage": 0.002632,
        "publ_date": 1791993600000,
        "publ_date_str": "2026-10-15",
        "share_type": "Ordinary shares"
      }
    ]
  },
  "pagination": {
    "has_more": true,
    "next_key": "1"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式非法或 `limit` 超過 `50` |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | 標的代碼不存在 |
| -8 | unsupported | 不支持的市場前綴 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 僅港股（`HK`）和 A 股（`SH` / `SZ`）正股有回購記錄；美股及其他已註冊市場請求成功時返回 `hk_buy_back_list: null` 與 `a_buy_back_list: null`。
- 分紅派息記錄請用 `GET /api/v1.0/quote/{symbol}/corporate-actions/dividends`，拆合股記錄請用 `GET /api/v1.0/quote/{symbol}/corporate-actions/splits`，復權因子請用 `GET /api/v1.0/quote/{symbol}/corporate-actions/rehab`。
