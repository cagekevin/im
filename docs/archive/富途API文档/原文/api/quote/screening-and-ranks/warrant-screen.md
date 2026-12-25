---
title: 窩輪篩選
sidebar_position: 2
---

# 窩輪篩選

<Badge type="tip" text="POST" /> `/api/v1.0/quote/warrant-screen`

在窩輪市場（認購證 `CALL`、認沽證 `PUT`、牛證 `BULL`、熊證 `BEAR`、界內證 `INLINE`）中按發行商、正股、價格、行使價、到期日、街貨比、引伸波幅、槓桿、對沖值、輪證狀態等維度組合篩選，支持多級排序與分頁。支持港股（`market_type=1`）、新加坡（`market_type=4`）與馬來西亞（`market_type=15`）市場。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `market_type` | integer | 請求體 | 否 | 市場類型，默認 `1`：`1`（港股 HK）、`4`（新加坡 SG）、`15`（馬來西亞 MY） |
| `is_delay` | boolean | 請求體 | 否 | 是否使用延時數據，默認 `false` |
| `only_count` | boolean | 請求體 | 否 | 是否僅返回命中總數而不返回列表明細，默認 `false`；為 `true` 時返回 `data.warrants=[]`，`pagination.has_more=false`，`pagination.next_key="-1"` |
| `stock_owner` | string | 請求體 | 否 | 正股代碼，如 `HK.00700`；僅在未傳 `screen_groups`（或為空數組）時生效，若需與其他 `screen_groups` 條件同時篩選正股，請在 `screen_groups` 中傳入 `field_id=5`（`STOCK_OWNER`） |
| `screen_groups` | object[] | 請求體 | 否 | 篩選條件列表。每項結構為 `{field_id, interval{lower{value,is_included}, upper{value,is_included}}, choices[{content_type, value}]}`；離散選擇使用 `choices`（多項表示 OR），區間篩選使用 `interval`；`field_id` 見下方 `wrnt_field` 枚舉表 |
| `sorts` | object[] | 請求體 | 否 | 排序字段列表（按數組順序分主次），最多 10000 項；每項包含 `sort_field_id`（見下方 `wrnt_field`）與 `sort_flag`（`true` 降序、`false` 升序） |
| `next_key` | string | 請求體 | 否 | 翻頁遊標；首頁不傳或傳空串，後續回傳上一頁響應中的 `pagination.next_key`，最長 1000 字符，格式 `^(-?[0-9]+)?$` |
| `limit` | integer | 請求體 | 否 | 單頁返回條數，默認 `200`，有效範圍 `0~1000` |

### 枚舉 wrnt_field（篩選 / 排序字段 field_id）

| field_id | 含義 | 形態/精度 |
| --- | --- | --- |
| 4 | ISSUER_ID 發行商 ID | choice |
| 5 | STOCK_OWNER 正股 ID | choice |
| 6 | WARRANT_TYPE 窩輪類型 | choice（1=CALL, 2=PUT, 3=BULL, 4=BEAR, 5=INLINE） |
| 7 | CONVERSION_RATIO 換股比率 | interval, x1e3 |
| 8 | CURRENT_PRICE 當前價 | interval, x1e3 |
| 9 | STREET_RATIO 街貨佔比 | interval, 百分數 x1e3（如 `10%` 傳 `10000`） |
| 10 | VOLUME 成交量 | interval |
| 11 | MATURITY_DATE 到期日 | interval（秒級時間戳） |
| 12 | STRIKE_PRICE 行使價 | interval, x1e3 |
| 13 | PREMIUM 溢價 | interval, 小數比率 x1e5（即百分數 x1e3，如 `10%` 傳 `10000`） |
| 14 | RECOVERY_PRICE 收回價 | interval, x1e3 |
| 15 | IMPLIED_VOLATILITY 引伸波幅 | interval, 百分數 x1e2（如 `50%` 傳 `5000`） |
| 16 | LEVERAGE_RATIO 槓桿 | interval, x1e3 |
| 17 | PRICE_RECOVERY_RATIO 正股距收回價 | interval, 小數比率 x1e5（即百分數 x1e3，如 `10%` 傳 `10000`） |
| 18 | DELTA 對沖值 | interval, x1e3 |
| 19 | STATUS 狀態 | choice（0=NORMAL, 2=STOP_TRADE, 3=PRE_IPO） |
| 20 | IPO_TIME 上市時間 | interval（秒級時間戳） |
| 21 | BUY_VOL 買量 | interval |
| 22 | SELL_VOL 賣量 | interval |
| 23 | EFFECTIVE_LEVERAGE 有效槓桿 | interval, x1e3 |
| 24 | LAST_CLOSE_PRICE 昨收價 | interval, x1e3 |
| 25 | TURNOVER 成交額 | interval |
| 26 | SELL_PRICE 賣價 | interval, x1e3 |
| 27 | BUY_PRICE 買價 | interval, x1e3 |
| 28 | HIGH_PRICE 最高價 | interval, x1e3 |
| 29 | LOW_PRICE 最低價 | interval, x1e3 |
| 30 | RATIO_ITM_OTM 價內/價外 | interval, 小數比率 x1e5（即百分數 x1e3，如 `10%` 傳 `10000`） |
| 31 | BREAK_EVEN_POINT 打和點 | interval, x1e5 |
| 32 | AMPLITUDE 振幅 | interval, 小數比率 x1e5（即百分數 x1e3，如 `10%` 傳 `10000`） |
| 33 | SCORE_FAXING 法興評分 | interval, x1e5 |
| 34 | LAST_TRADE_DATE 最後交易日 | interval（秒級時間戳） |
| 35 | STREET_VOLUME 街貨量 | interval |
| 36 | LOT_SIZE 每手股數 | interval |
| 37 | ISSUE_SIZE 發行量 | interval |
| 38 | IPO_PRICE 發行價 | interval, x1e3 |
| 39 | LOWER_STRIKE_PRICE 下限價 | interval, x1e3（僅界內證） |
| 40 | UPPER_STRIKE_PRICE 上限價 | interval, x1e3（僅界內證） |
| 41 | IW_PRICE_STATUS 界內/界外 | choice（0=界內, 1=界外） |
| 42 | SENSITIVITY 敏感度 | interval, x1e3 |
| 43 | CONVERSION_PRICE 換股價 | interval |
| 44 | CHANGE_RATE 漲跌幅 | interval, 百分數 x1e3（如 `10%` 傳 `10000`） |
| 45 | CHANGE_VALUE 漲跌額 | interval |
| 51 | SCORE 評分 | interval, x1e5 |
| 52 | FILTER_NO_TRADE 過濾無成交 | choice（0=不過濾, 1=過濾） |
| 53 | CURRENCY_CODE 幣種 | choice |
| 54 | STOCK_OWNER_PRICE 正股價格 | interval, x1e3 |

> `field_id` 為 `24`、`26~29`、`31~43`、`51`、`53`、`54` 的項在服務端僅作排序或預留，作為 `filters` 條件傳入時不參與過濾。

## 請求示例

```bash
curl -s -X POST "https://webapi.futunn.com/api/v1.0/quote/warrant-screen" \
  -H "Authorization: Bearer <AccessToken>" \
  -H "Content-Type: application/json" \
  -d '{
    "market_type": 1,
    "stock_owner": "HK.00700",
    "limit": 1,
    "sorts": [
      {
        "sort_field_id": 25,
        "sort_flag": true
      }
    ]
  }'
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `warrants` | object[] | 符合條件的窩輪列表；無數據或 `only_count=true` 時為空數組 |
| `warrants[].code` | string | 窩輪代碼，如 `HK.18968` |
| `warrants[].name` | string | 窩輪英文簡稱 |
| `warrants[].sc_name` | string | 窩輪簡體中文名稱，如 `腾讯法兴七五购A.C` |
| `warrants[].tc_name` | string | 窩輪繁體中文名稱 |
| `warrants[].stock_owner` | string | 正股代碼，如 `HK.00700` |
| `warrants[].type` | string | 窩輪類型：`CALL`（認購）、`PUT`（認沽）、`BULL`（牛證）、`BEAR`（熊證）、`INLINE`（界內證）、`N/A`（未識別值） |
| `warrants[].issuer` | string | 發行商 2 位字母代碼，如 `SG`、`GJ`、`JP`、`HS`（未識別時返回 `"N/A"`） |
| `warrants[].maturity_time` | string | 到期日字符串（市場時區），格式 `yyyy-MM-dd`，如 `2027-05-03` |
| `warrants[].maturity_timestamp` | integer | 到期日，Unix 毫秒時間戳 |
| `warrants[].list_time` | string | 上市日期字符串（市場時區），格式 `yyyy-MM-dd`，如 `2026-11-03` |
| `warrants[].list_timestamp` | integer | 上市時間，Unix 毫秒時間戳 |
| `warrants[].last_trade_time` | string | 最後交易日字符串（市場時區），格式 `yyyy-MM-dd`，如 `2027-04-27` |
| `warrants[].last_trade_timestamp` | integer | 最後交易日，Unix 毫秒時間戳 |
| `warrants[].recovery_price` | number | 收回價（僅牛熊證，其他品類為 `0`） |
| `warrants[].conversion_ratio` | number | 換股比率，如 `200` |
| `warrants[].lot_size` | integer | 每手股數，如 `20000` |
| `warrants[].strike_price` | number | 行使價，如 `425` |
| `warrants[].last_close_price` | number | 昨收價 |
| `warrants[].cur_price` | number | 窩輪當前價 |
| `warrants[].status` | string | 輪證狀態：`NORMAL`（正常）、`STOP_TRADE`（停止交易）、`PENDING_LISTING`（待上市）、`N/A`（未識別值） |
| `warrants[].bid_price` | number | 買一價 |
| `warrants[].ask_price` | number | 賣一價 |
| `warrants[].bid_vol` | integer | 買一量（股） |
| `warrants[].ask_vol` | integer | 賣一量（股） |
| `warrants[].volume` | integer | 成交量（股） |
| `warrants[].turnover` | number | 成交額 |
| `warrants[].score` | number | 窩輪評分 |
| `warrants[].premium` | number | 溢價，百分數 |
| `warrants[].break_even_point` | number | 打和點 |
| `warrants[].leverage` | number | 槓桿比率 |
| `warrants[].ipop` | number | 價內/價外程度，百分數（正值為價內，負值為價外） |
| `warrants[].price_recovery_ratio` | number | 正股距收回價百分比（小數比率，如 `0.12207` 表示 `12.207%`；僅牛熊證） |
| `warrants[].street_rate` | number | 街貨佔比，百分數 |
| `warrants[].street_vol` | integer | 街貨量（股） |
| `warrants[].amplitude` | number | 振幅（小數比率，如 `0.09677` 表示 `9.677%`） |
| `warrants[].issue_size` | integer | 發行量（股） |
| `warrants[].high_price` | number | 最高價 |
| `warrants[].low_price` | number | 最低價 |
| `warrants[].implied_volatility` | number | 引伸波幅，百分數 |
| `warrants[].delta` | number | 對沖值（Delta） |
| `warrants[].effective_leverage` | number | 有效槓桿 |
| `warrants[].upper_strike_price` | number | 上限價（僅界內證） |
| `warrants[].lower_strike_price` | number | 下限價（僅界內證） |
| `warrants[].inline_price_status` | string | 界內/界外狀態：`WITH_IN`（界內）、`OUTSIDE`（界外）、`N/A`（非界內證或未識別值；部分市場非界內證亦可能返回 `WITH_IN`） |
| `warrants[].price_change_val` | number | 漲跌額（`cur_price - last_close_price`） |
| `warrants[].change_rate` | number | 漲跌幅，百分數（相對昨收價） |
| `warrants[].conversion_price` | number | 換股價（`cur_price × conversion_ratio`） |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `has_more` | boolean | 是否還有下一頁 |
| `next_key` | string | 下一頁遊標；`has_more` 為 `true` 時原樣回傳為下一次請求的 `next_key`，無更多頁時為 `"-1"` |
| `total` | integer | 符合篩選條件的窩輪總條數 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "warrants": [
      {
        "code": "HK.18968",
        "name": "SGTENCT@EC2705A.C",
        "sc_name": "腾讯法兴七五购A.C",
        "tc_name": "騰訊法興七五購A.C",
        "stock_owner": "HK.00700",
        "type": "CALL",
        "issuer": "SG",
        "maturity_time": "2027-05-03",
        "maturity_timestamp": 1809273600000,
        "list_time": "2026-11-03",
        "list_timestamp": 1793635200000,
        "last_trade_time": "2027-04-27",
        "last_trade_timestamp": 1808755200000,
        "recovery_price": 0,
        "conversion_ratio": 200,
        "lot_size": 20000,
        "strike_price": 425,
        "last_close_price": 0.062,
        "cur_price": 0.054,
        "status": "NORMAL",
        "bid_price": 0.054,
        "ask_price": 0.055,
        "bid_vol": 30760000,
        "ask_vol": 30480000,
        "volume": 1759180000,
        "turnover": 92481180000,
        "score": 0.00004,
        "premium": 29.011,
        "break_even_point": 435.8,
        "leverage": 31.277,
        "ipop": -25.814,
        "price_recovery_ratio": 0,
        "street_rate": 4.08,
        "street_vol": 8976000,
        "amplitude": 0.09677,
        "issue_size": 220000000,
        "high_price": 0.057,
        "low_price": 0.051,
        "implied_volatility": 39.98,
        "delta": 0.233,
        "effective_leverage": 7.287,
        "upper_strike_price": 0,
        "lower_strike_price": 0,
        "inline_price_status": "WITH_IN",
        "price_change_val": -0.008,
        "change_rate": -12.903225806451612,
        "conversion_price": 10.8
      }
    ]
  },
  "pagination": {
    "has_more": true,
    "next_key": "10",
    "total": 882
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數不合法，例如 `market_type` 不在 `[1, 4, 15]`、`limit` 超出範圍、`next_key` 格式非法或 `stock_owner` 格式不正確 |
| -5 | backend_biz_error / internal_error | 篩選服務返回業務錯誤或內部異常 |
| -7 | invalid_symbol | `stock_owner` 指定的標的在對應市場不存在 |
| -8 | unsupported | `stock_owner` 使用了未支持的市場前綴 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數等待後再請求 |

## 說明

- 支持市場：`1`（港股 `HK`）、`4`（新加坡 `SG`）、`15`（馬來西亞 `MY`）。
- 支持品類：`CALL`（認購證）、`PUT`（認沽證）、`BULL`（牛證）、`BEAR`（熊證）、`INLINE`（界內證）。
- 單頁 `limit` 默認 `200`、最大 `1000`，`only_count=true` 時僅統計總數並返回空列表。
- 篩選條件合法但無匹配結果時，返回 `ret_code=0`、`data.warrants=[]` 及 `pagination.total=0`。
