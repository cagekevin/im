---
title: 拆合股
sidebar_position: 19
---

# 拆合股

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/corporate-actions/splits`

獲取單隻股票或 ETF 的拆合股事件記錄，支持港股、美股、A 股、日股、新股、馬股、加股、澳股正股及 ETF。港股正股返回決議日期、並行交易日期、新面值、新每手股數與臨時代碼等完整字段；非港股正股返回生效日、重組類型、比例與方案說明；ETF 返回拆合日期、方式與比例。無需實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，例：`HK.00700`、`US.NVDA`、`US.SQQQ`，最多 32 字節 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/corporate-actions/splits" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `split_list` | object[] | 拆合股事件列表；無事件時為空數組 `[]` |
| `split_list[].dir_deci_pub_date` | integer | 董事會決議公告日，Unix 秒級時間戳（僅港股正股返回） |
| `split_list[].dir_deci_pub_date_str` | string | 董事會決議公告日字符串（按市場時區），格式 `yyyy-MM-dd`（僅港股正股返回） |
| `split_list[].reform_type` | string | 重組類型；正股取值 `SPLIT`（拆股）、`CONSOLIDATION`（並股）、`CONSOLIDATION_THEN_SPLIT`（先並後拆）或 `SPLIT_THEN_CONSOLIDATION`（先拆後並，僅港股），ETF 返回文本如 `Split` / `Reverse Split` |
| `split_list[].rate` | string | 拆/合股比例，格式 `x→y`（如 `1→5` 表示 1 股拆 5 股）；港股雙向重組以分號分隔兩段（如 `10→1;1→5`） |
| `split_list[].ex_date` | integer | 拆合股生效日，Unix 秒級時間戳（僅正股返回，ETF 不返回） |
| `split_list[].ex_date_str` | string | 拆合股生效日字符串；正股格式為 `yyyy-MM-dd`（例：`2014-05-15`），ETF 為文本日期（例：`Nov 20, 2025`） |
| `split_list[].sm_deci_date` | integer | 股東大會決議日，Unix 秒級時間戳（僅港股正股返回，缺失時省略） |
| `split_list[].sm_deci_date_str` | string | 股東大會決議日字符串（按市場時區），格式 `yyyy-MM-dd`（僅港股正股返回，缺失時省略） |
| `split_list[].temp_trade_begin_date` | integer | 臨時代碼開始交易日，Unix 秒級時間戳（僅港股正股返回，缺失時省略） |
| `split_list[].temp_trade_begin_date_str` | string | 臨時代碼開始交易日字符串（按市場時區），格式 `yyyy-MM-dd`（僅港股正股返回，缺失時省略） |
| `split_list[].simul_trade_begin_date` | integer | 新舊並行交易開始日，Unix 秒級時間戳（僅港股正股返回，缺失時省略） |
| `split_list[].simul_trade_begin_date_str` | string | 新舊並行交易開始日字符串（按市場時區），格式 `yyyy-MM-dd`（僅港股正股返回，缺失時省略） |
| `split_list[].simul_trade_end_date` | integer | 新舊並行交易結束日，Unix 秒級時間戳（僅港股正股返回，缺失時省略） |
| `split_list[].simul_trade_end_date_str` | string | 新舊並行交易結束日字符串（按市場時區），格式 `yyyy-MM-dd`（僅港股正股返回，缺失時省略） |
| `split_list[].event_status` | string | 事件狀態文本，例：`Plan Implementation`（僅港股正股返回） |
| `split_list[].scheme_statement` | string | 方案說明文本（正股返回，ETF 不返回） |
| `split_list[].new_par_value` | number | 變更後每股面值，按報告幣種計價（僅港股正股返回），例：`0.00002` |
| `split_list[].temp_share_code` | string | 臨時股票代碼（不含市場前綴），例：`02988`（僅港股正股返回，無臨時代碼時為 `null`） |
| `split_list[].temp_share_abbr_name` | string | 臨時股票簡稱，例：`Tencent`（僅港股正股返回，無臨時簡稱時為 `null`） |
| `split_list[].new_trade_unit` | integer | 變更後每手股數，例：`100`（僅港股正股返回） |
| `split_list[].shares_after_effect` | number | 生效後總股本（股），例：`9319999970`（僅港股正股返回，缺失時省略） |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `pagination.has_more` | boolean | 是否還有下一頁（本接口不分頁，固定為 `false`） |
| `pagination.next_key` | string | 下一頁遊標（固定為 `"-1"`） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "split_list": [
      {
        "dir_deci_pub_date": 1395158400,
        "dir_deci_pub_date_str": "2014-03-19",
        "event_status": "Plan Implementation",
        "ex_date": 1400083200,
        "ex_date_str": "2014-05-15",
        "new_par_value": 0.00002,
        "new_trade_unit": 100,
        "rate": "1→5",
        "reform_type": "SPLIT",
        "scheme_statement": "Each of the existing issued and unissued shares with a par value of HK$0.0001 per share shall be subdivided into five (5) subdivided shares, each with a par value of HK$0.00002; the trading lot size will remain 100 subdivided shares.",
        "shares_after_effect": 9319999970,
        "simul_trade_begin_date": 1401292800,
        "simul_trade_begin_date_str": "2014-05-29",
        "simul_trade_end_date": 1403107200,
        "simul_trade_end_date_str": "2014-06-19",
        "sm_deci_date": 1399996800,
        "sm_deci_date_str": "2014-05-14",
        "temp_share_abbr_name": "Tencent",
        "temp_share_code": "02988",
        "temp_trade_begin_date": 1400083200,
        "temp_trade_begin_date_str": "2014-05-15"
      }
    ]
  },
  "pagination": {
    "has_more": false,
    "next_key": "-1"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式非法 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | 標的代碼不存在 |
| -8 | unsupported | 不支持的市場前綴 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 返回字段子集按標的品類與市場區分：港股正股返回最多 21 個明細字段；非港股正股（如 `US`、`SH`、`SZ`、`BJ`、`JP`、`SG`、`BMS`、`CA`、`AU`）僅返回 `ex_date`、`ex_date_str`、`reform_type`、`rate`、`scheme_statement`；ETF（含港股和美股 ETF）僅返回 `ex_date_str`、`reform_type`、`rate`。
- 本接口不支持分頁，頂層 `pagination` 固定返回 `{"has_more": false, "next_key": "-1"}`。
- 復權因子請用 `GET /api/v1.0/quote/{symbol}/corporate-actions/rehab`，分紅派息請用 `GET /api/v1.0/quote/{symbol}/corporate-actions/dividends`。
