---
title: 新加坡新股
sidebar_position: 19
---

# 新加坡新股

<Badge type="info" text="GET" /> `/api/v1.0/quote/ipo-list/sg`

獲取新加坡近期新股 IPO 列表，包含招股價區間、發行規模、最低申購金額及申購時間等，不含歷史已上市新股。數據按當前賬戶所屬券商返回（不支持指定券商），若當前賬戶在新加坡市場無可用券商或暫無近期新股，返回空數組 `[]`。無需實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `request_type` | integer | 查詢 | 否 | 篩選範圍：`9` 可認購、`10` 待上市、`11` 即將上市（默認，含可認購與待上市） |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/ipo-list/sg?request_type=11" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

`data` 為對象數組，以下為數組元素字段（無記錄時返回 `[]`）。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `[].code` | string | 股票代碼，格式 `SG.CODE`，如 `SG.1V2` |
| `[].name` | string | 股票名稱；缺省時為 `null` |
| `[].list_time` | string | 上市日期字符串（按 UTC 格式化），格式 `YYYY-MM-DD`；無數據時為空串 `""` |
| `[].list_timestamp` | integer | 上市時間，Unix 毫秒時間戳；無數據時為 `0` |
| `[].ipo_price_min` | number | 招股價區間下限（SGD）；無數據時為 `0` |
| `[].ipo_price_max` | number | 招股價區間上限（SGD）；無數據時為 `0` |
| `[].offer_price_display` | string | 發行價展示文本；無數據時為空串 `""` |
| `[].issue_size` | integer | 發行規模（股數）；無數據時為 `0` |
| `[].issue_size_display` | string | 發行規模展示文本；無數據時為空串 `""` |
| `[].apply_limit` | number | 最小申購金額（SGD）；不支持認購或無數據時為 `0` |
| `[].apply_limit_display` | string | 最小申購金額展示文本；不支持認購或無數據時為空串 `""` |
| `[].market_cap_display` | string | 市值展示文本；無數據時為空串 `""` |
| `[].fund_amount_display` | string | 募資金額展示文本；無數據時為空串 `""` |
| `[].industry_display` | string | 行業信息展示文本；無數據時為空串 `""` |
| `[].managers_display` | string | 承銷商信息展示文本；無數據時為空串 `""` |
| `[].business_display` | string | 公司簡介展示文本；無數據時為空串 `""` |
| `[].security_type` | string | 證券類型，詳見下方 `security_type` 取值 |
| `[].ipo_book_link` | string | 招股書鏈接；無數據時為空串 `""` |
| `[].apply_start_timestamp` | integer | 申購開始時間，Unix 毫秒時間戳；無數據時為 `0` |
| `[].apply_end_timestamp` | integer | 申購截止時間，Unix 毫秒時間戳；無數據時為 `0` |
| `[].lucky_timestamp` | integer | 中籤公佈時間，Unix 毫秒時間戳；無數據時為 `0` |
| `[].is_subscribe_status` | boolean | 當前是否處於可申購狀態（當前時間位於申購起止時間區間內） |
| `[].is_user_applied` | boolean | 當前用戶是否已認購 |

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

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": []
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `request_type` 不在允許值 `9`、`10`、`11` 內 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 查詢其他市場近期新股列表，請使用對應市場接口：港股 `GET /api/v1.0/quote/ipo-list/hk`、美股 `GET /api/v1.0/quote/ipo-list/us`、A 股 `GET /api/v1.0/quote/ipo-list/cn`、馬來西亞 `GET /api/v1.0/quote/ipo-list/my`、日股 `GET /api/v1.0/quote/ipo-list/jp`。
