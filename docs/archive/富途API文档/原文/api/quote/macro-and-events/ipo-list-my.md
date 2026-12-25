---
title: 馬來西亞新股
sidebar_position: 20
---

# 馬來西亞新股

<Badge type="info" text="GET" /> `/api/v1.0/quote/ipo-list/my`

獲取馬來西亞近期新股 IPO 列表，包含招股價、發行規模、承銷商、申購時間及融資認購信息等，不含歷史已上市新股。數據按當前賬戶所屬券商返回（不支持指定券商），若當前賬戶在馬來西亞市場無可用券商或暫無近期新股，返回空數組 `[]`。無需實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `request_type` | integer | 查詢 | 否 | 篩選範圍：`9` 可認購、`10` 待上市、`11` 即將上市（默認，含可認購與待上市） |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/ipo-list/my?request_type=11" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

`data` 為對象數組，以下為數組元素字段（無記錄時返回 `[]`）。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `[].code` | string | 股票代碼，格式 `BMS.CODE`，如 `BMS.0483` |
| `[].name` | string | 股票名稱；缺省時為 `null` |
| `[].list_time` | string | 上市日期字符串（按 UTC 格式化），格式 `YYYY-MM-DD`；無數據時為空串 `""` |
| `[].list_timestamp` | integer | 上市時間，Unix 毫秒時間戳；無數據時為 `0` |
| `[].ipo_price` | number | 招股價（MYR）；無數據時為 `0` |
| `[].issue_size` | integer | 發行規模（股數）；無數據時為 `0` |
| `[].fund_amount` | number | 募資總額（MYR）；無數據時為 `0` |
| `[].market_cap` | integer | 市值（MYR）；無數據時為 `0` |
| `[].currency` | string | 計價貨幣代碼（如 `MYR`）；缺少幣種信息時為空串 `""` |
| `[].manager_code` | string | 承銷商代碼；無數據時為空串 `""` |
| `[].manager` | string | 承銷商名稱或簡稱；無數據時為空串 `""` |
| `[].industry_plate_id` | integer | 行業板塊 ID；無數據時為 `0` |
| `[].industry_plate` | string | 行業板塊名稱；無數據時為空串 `""` |
| `[].business` | string | 公司簡介或主營業務說明；無數據時為空串 `""` |
| `[].ipo_book_link` | string | 招股書或公告鏈接；無數據時為空串 `""` |
| `[].security_type` | string | 證券類型，詳見下方 `security_type` 取值 |
| `[].apply_start_timestamp` | integer | 申購開始時間，Unix 毫秒時間戳；部分記錄缺少該字段時為 `0` |
| `[].apply_end_timestamp` | integer | 申購截止時間，Unix 毫秒時間戳；部分記錄缺少該字段時為 `0` |
| `[].draw_timestamp` | integer | 零售抽籤時間，Unix 毫秒時間戳；無數據時為 `0` |
| `[].lucky_timestamp` | integer | 中籤公佈時間，Unix 毫秒時間戳；無數據時為 `0` |
| `[].apply_limit` | number | 最小申購金額（MYR）；無數據時為 `0` |
| `[].is_subscribe_status` | boolean | 當前是否處於可申購狀態（支持認購且未到截止時間；無截止時間時僅按支持認購標識判定） |
| `[].is_user_applied` | boolean | 當前用戶是否已認購 |
| `[].support_leverage` | boolean | 是否支持融資槓桿認購 |
| `[].user_leverage_multiple` | number | 當前用戶可用融資槓桿倍數（倍）；不支持或無數據時為 `0` |
| `[].user_leverage_rate` | number | 當前用戶融資利率（小數比率，如 `0.068` 表示 `6.8%`）；不支持或無數據時為 `0` |
| `[].leverage_end_timestamp` | integer | 當前用戶融資認購截止時間，Unix 毫秒時間戳；無數據時為 `0` |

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
  "data": [
    {
      "apply_end_timestamp": 1793955600000,
      "apply_limit": 22,
      "apply_start_timestamp": 1793081400000,
      "business": "",
      "code": "BMS.0483",
      "currency": "",
      "draw_timestamp": 1794412800000,
      "fund_amount": 5280000,
      "industry_plate": "",
      "industry_plate_id": 0,
      "ipo_book_link": "https://www.bursamalaysia.com/market_information/announcements/company_announcement/announcement_details?ann_id=3718830",
      "ipo_price": 0.22,
      "is_subscribe_status": false,
      "is_user_applied": false,
      "issue_size": 24000000,
      "leverage_end_timestamp": 1793953800000,
      "list_time": "2026-11-23",
      "list_timestamp": 1795449600000,
      "lucky_timestamp": 1795017600000,
      "manager": "ACM",
      "manager_code": "111",
      "market_cap": 0,
      "name": "IMPACT CAPITAL HOLDINGS BERHAD",
      "security_type": "NORMAL",
      "support_leverage": true,
      "user_leverage_multiple": 2,
      "user_leverage_rate": 0.068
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

- 查詢其他市場近期新股列表，請使用對應市場接口：港股 `GET /api/v1.0/quote/ipo-list/hk`、美股 `GET /api/v1.0/quote/ipo-list/us`、A 股 `GET /api/v1.0/quote/ipo-list/cn`、新加坡 `GET /api/v1.0/quote/ipo-list/sg`、日股 `GET /api/v1.0/quote/ipo-list/jp`。
