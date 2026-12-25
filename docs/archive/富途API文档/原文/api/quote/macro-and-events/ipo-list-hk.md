---
title: 港股新股
sidebar_position: 17
---

# 港股新股

<Badge type="info" text="GET" /> `/api/v1.0/quote/ipo-list/hk`

獲取港股近期新股 IPO 列表，包含招股價、入場費、暗盤信息、融資認購及中籤情況等，不含歷史已上市新股。數據按當前賬戶所屬券商返回（不支持指定券商），若當前賬戶在港股市場無可用券商或暫無近期新股，返回空數組 `[]`。無需實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `request_type` | integer | 查詢 | 否 | 篩選範圍：`9` 可認購、`10` 待上市、`11` 即將上市（默認，含可認購與待上市） |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/ipo-list/hk?request_type=11" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

`data` 為對象數組，以下為數組元素字段（無記錄時返回 `[]`）。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `[].code` | string | 股票代碼，格式 `HK.CODE`，如 `HK.01821` |
| `[].name` | string | 英文名稱 |
| `[].sc_name` | string | 簡體中文名稱 |
| `[].tc_name` | string | 繁體中文名稱 |
| `[].list_time` | string | 上市日期字符串，格式 `YYYY-MM-DD`；無數據時為 `"--"`，缺省時為 `null` |
| `[].list_timestamp` | integer | 上市時間，Unix 毫秒時間戳；無數據時為 `0` |
| `[].ipo_price_min` | number | 招股價區間下限（HKD）；無數據時為 `0` |
| `[].ipo_price_max` | number | 招股價區間上限（HKD）；無數據時為 `0` |
| `[].list_price` | number | 最終發行定價（HKD）；未定價或無數據時為 `0` |
| `[].lot_size` | integer | 每手股數；無數據時為 `0` |
| `[].entrance_price` | number | 一手入場費（HKD）；無數據時為 `0` |
| `[].apply_start_timestamp` | integer | 開始認購時間，Unix 毫秒時間戳；無數據時為 `0` |
| `[].apply_end_time` | string | 申購截止日期字符串，格式 `YYYY-MM-DD`；無數據時為 `"--"`，缺省時為 `null` |
| `[].apply_end_timestamp` | integer | 申購截止時間，Unix 毫秒時間戳；無數據時為 `0` |
| `[].apply_countdown_secs` | integer | 認購截止倒計時（秒）；未開始或已截止時為 `0` |
| `[].is_apply_started` | boolean | 是否已開始認購 |
| `[].is_support_apply` | boolean | 是否支持電子認購 |
| `[].is_subscribe_status` | boolean | 當前是否處於可申購狀態（已開放且未到截止時間） |
| `[].apply_multiple` | string | 公開認購倍數文本（如 `"12.5"`、`"To Be Announced"` 或 `"--"`） |
| `[].lucky_ratio` | string | 一手中籤率文本（如 `"30%"`、`"To Be Announced"` 或 `"--"`） |
| `[].win_ratio_msg` | string | 中籤概率說明文本（原樣返回原始文案，如 `"申购 xx.xx 手稳中一手"`、`"To Be Announced"` 或 `"--"`；中文示例原樣返回簡體中文） |
| `[].lucky_time` | string | 公佈中籤日期字符串，格式 `YYYY-MM-DD`；無數據時為 `"--"`，缺省時為 `null` |
| `[].lucky_timestamp` | integer | 公佈中籤時間，Unix 毫秒時間戳；無數據時為 `0` |
| `[].margin_fee_ratio` | number | 融資認購利率；無數據時為 `0` |
| `[].margin_fee_ratio_min` | number | 最低融資認購利率；無數據時為 `0` |
| `[].margin_fee_ratio_max` | number | 最高融資認購利率；無數據時為 `0` |
| `[].margin_lever_ratio` | number | 融資槓桿倍數（倍）；不支持或無數據時為 `0` |
| `[].real_margin_lever_ratio` | number | 當前賬戶實際可用融資槓桿倍數（倍）；無數據時為 `0` |
| `[].margin_rate` | number | 融資認購倍數（倍，保留 4 位小數，如 `8.1205`）；無數據時為 `0` |
| `[].dark_trade_date` | string | 暗盤交易日期字符串，格式 `YYYY-MM-DD`；無暗盤時為 `"--"` 或空串 `""` |
| `[].dark_trade_timestamp` | integer | 暗盤交易日期時間，Unix 毫秒時間戳；無數據時為 `0` |
| `[].dark_trade_period` | string | 暗盤交易時段文本，如 `"16:15~18:30"`；無數據時為空串 `""` |
| `[].dark_trade_start_timestamp` | integer | 暗盤交易開始時間，Unix 毫秒時間戳；無數據時為 `0` |
| `[].dark_trade_end_timestamp` | integer | 暗盤交易結束時間，Unix 毫秒時間戳；無數據時為 `0` |
| `[].is_support_dark_trade` | boolean | 是否支持暗盤交易 |
| `[].is_support_intl_placing` | boolean | 該新股是否支持國際配售 |
| `[].show_intl_placing_info` | boolean | 是否向當前用戶展示國際配售數據（基於賬戶資產條件判斷） |
| `[].intl_placing_apply_start_timestamp` | integer | 國際配售開始認購時間，Unix 毫秒時間戳；無數據時為 `0` |
| `[].intl_placing_apply_end_timestamp` | integer | 國際配售截止認購時間，Unix 毫秒時間戳；無數據時為 `0` |
| `[].intl_placing_apply_limit` | number | 國際配售最低認購金額（HKD）；無數據時為 `0` |
| `[].intl_placing_apply_limit_str` | string | 國際配售最低認購金額格式化字符串（帶千分位）；無數據時為空串 `""` |
| `[].placing_countdown_secs` | integer | 國際配售截止倒計時（秒）；無數據時為 `0` |
| `[].offer_type` | string | 新股發售類型，詳見下方 `offer_type` 取值 |
| `[].security_type` | string | 證券類型，詳見下方 `security_type` 取值 |
| `[].etf_distributors` | string | ETF 發行商名稱（僅 ETF 新股有值，否則為空串 `""`） |
| `[].etf_ipo_price_display` | string | ETF 發行價展示文案（僅 ETF 新股有值，否則為空串 `""`） |
| `[].apply_status` | string | 公開認購狀態，詳見下方 `apply_status` 取值 |
| `[].placing_apply_status` | string | 國際配售認購狀態，取值與 `apply_status` 相同 |
| `[].etf_apply_status` | string | ETF 認購狀態，取值與 `apply_status` 相同（非 ETF 新股為 `NOT_APPLIED`） |

**`offer_type` 取值**

| 取值 | 說明 |
| --- | --- |
| `UNSUPPORTED` | 不支持認購 |
| `PUBLIC_OFFER_ONLY` | 僅公開發售 |
| `INTERNATIONAL_PLACING_ONLY` | 僅國際配售 |
| `PUBLIC_AND_INTER_PLACING` | 公開發售+國際配售 |

**`security_type` 取值**

| 取值 | 說明 |
| --- | --- |
| `NORMAL` | 普通股 |
| `SPAC` | SPAC |
| `HK_IBOND` | 港股 iBond |
| `HK_CLIMATE_BOND` | 港股綠色債券 |
| `HK_SILVER_BOND` | 港股銀色債券 |
| `HK_ETF` | 港股 ETF |
| `SG_ETF` | 新加坡 ETF |

**`apply_status` 取值**

| 取值 | 說明 |
| --- | --- |
| `NOT_APPLIED` | 未認購 |
| `APPLY_PENDING` | 已認購待處理 |
| `APPLY_PROCESSING` | 處理中（已扣款） |
| `APPLY_WON` | 已中籤 |
| `APPLY_LOST` | 未中籤 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": [
    {
      "apply_countdown_secs": 0,
      "apply_end_time": "2026-11-19",
      "apply_end_timestamp": 1795053600000,
      "apply_multiple": "To Be Announced",
      "apply_start_timestamp": 1794792600000,
      "apply_status": "NOT_APPLIED",
      "code": "HK.09941",
      "dark_trade_date": "2026-11-23",
      "dark_trade_end_timestamp": 1795429800000,
      "dark_trade_period": "16:15~18:30",
      "dark_trade_start_timestamp": 1795421700000,
      "dark_trade_timestamp": 1795363200000,
      "entrance_price": 3434.29,
      "etf_apply_status": "NOT_APPLIED",
      "etf_distributors": "",
      "etf_ipo_price_display": "",
      "intl_placing_apply_end_timestamp": 0,
      "intl_placing_apply_limit": 0,
      "intl_placing_apply_limit_str": "",
      "intl_placing_apply_start_timestamp": 0,
      "ipo_price_max": 68,
      "ipo_price_min": 52,
      "is_apply_started": true,
      "is_subscribe_status": false,
      "is_support_apply": true,
      "is_support_dark_trade": true,
      "is_support_intl_placing": false,
      "list_price": 52,
      "list_time": "2026-11-24",
      "list_timestamp": 1795449600000,
      "lot_size": 50,
      "lucky_ratio": "To Be Announced",
      "lucky_time": "2026-11-20",
      "lucky_timestamp": 1795158000000,
      "margin_fee_ratio": 0,
      "margin_fee_ratio_max": 0,
      "margin_fee_ratio_min": 0,
      "margin_lever_ratio": 0,
      "margin_rate": 3806.2362,
      "name": "SINOTAUPHARMA-B",
      "offer_type": "PUBLIC_OFFER_ONLY",
      "placing_apply_status": "NOT_APPLIED",
      "placing_countdown_secs": 0,
      "real_margin_lever_ratio": 0,
      "sc_name": "先通医药-B",
      "security_type": "NORMAL",
      "show_intl_placing_info": false,
      "tc_name": "先通醫藥-B",
      "win_ratio_msg": "To Be Announced"
    }
  ]
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `request_type` 不在允許值 `9`、`10`、`11` 內 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 查詢其他市場近期新股列表，請使用對應市場接口：美股 `GET /api/v1.0/quote/ipo-list/us`、A 股 `GET /api/v1.0/quote/ipo-list/cn`、新加坡 `GET /api/v1.0/quote/ipo-list/sg`、馬來西亞 `GET /api/v1.0/quote/ipo-list/my`、日股 `GET /api/v1.0/quote/ipo-list/jp`。
