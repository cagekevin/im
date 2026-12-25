---
title: 美股新股
sidebar_position: 18
---

# 美股新股

<Badge type="info" text="GET" /> `/api/v1.0/quote/ipo-list/us`

獲取美股近期新股 IPO 列表，包含招股價區間、發行規模、認購狀態及國際配售相關信息，不含歷史已上市新股。數據按當前賬戶所屬券商返回（不支持指定券商），若當前賬戶在美股市場無可用券商或暫無近期新股，返回空數組 `[]`。無需實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `request_type` | integer | 查詢 | 否 | 篩選範圍：`9` 可認購、`10` 待上市、`11` 即將上市（默認，含可認購與待上市） |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/ipo-list/us?request_type=11" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

`data` 為對象數組，以下為數組元素字段（無記錄時返回 `[]`）。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `[].code` | string | 股票代碼，格式 `US.CODE`，如 `US.YNTE` |
| `[].name` | string | 股票名稱（英文）；缺省時為 `null` |
| `[].list_time` | string | 預計上市日期字符串，格式通常為 `YYYY-MM-DD`；未確定時可能為 `"To Be Disclosed"`，無數據時為空串 `""` |
| `[].list_timestamp` | integer | 上市時間，Unix 毫秒時間戳；未確定或無數據時為 `0` |
| `[].ipo_price_min` | number | 招股價區間下限（USD）；無數據時為 `0` |
| `[].ipo_price_max` | number | 招股價區間上限（USD）；無數據時為 `0` |
| `[].issue_size` | integer | 發行規模（股數）；無數據時為 `0` |
| `[].apply_limit` | number | 公開認購最低金額（USD）；僅支持公開認購時有值，否則為 `0` |
| `[].apply_start_timestamp` | integer | 公開認購開始時間，Unix 毫秒時間戳；無數據時為 `0` |
| `[].apply_end_timestamp` | integer | 公開認購截止時間，Unix 毫秒時間戳；無數據時為 `0` |
| `[].lucky_timestamp` | integer | 預計公佈中籤時間，Unix 毫秒時間戳；無數據時為 `0` |
| `[].stock_status` | string | 新股認購狀態，詳見下方 `stock_status` 取值 |
| `[].is_user_applied` | boolean | 當前用戶是否已參與公開認購 |
| `[].offer_type` | string | 新股發售類型，詳見下方 `offer_type` 取值 |
| `[].placing_apply_limit` | number | 國際配售最小認購金額（USD）；僅支持國際配售且有權限時有值，否則為 `0` |
| `[].placing_apply_start_timestamp` | integer | 國際配售開始認購時間，Unix 毫秒時間戳；無數據時為 `0` |
| `[].placing_apply_end_timestamp` | integer | 國際配售截止認購時間，Unix 毫秒時間戳；無數據時為 `0` |
| `[].placing_user_has_permission` | boolean | 國際配售開放前提下，當前用戶是否具備認購權限 |
| `[].is_placing_user_applied` | boolean | 當前用戶是否已參與國際配售 |

**`stock_status` 取值**

| 取值 | 說明 |
| --- | --- |
| `PENDING` | 待認購 |
| `APPLYING` | 認購中 |
| `CLOSED` | 截止認購 |

**`offer_type` 取值**

| 取值 | 說明 |
| --- | --- |
| `UNSUPPORTED` | 不支持認購 |
| `PUBLIC_OFFER_ONLY` | 僅公開發售 |
| `INTERNATIONAL_PLACING_ONLY` | 僅國際配售 |
| `PUBLIC_AND_INTER_PLACING` | 公開發售+國際配售 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": [
    {
      "apply_end_timestamp": 0,
      "apply_limit": 0,
      "apply_start_timestamp": 0,
      "code": "US.YNTE",
      "ipo_price_max": 6,
      "ipo_price_min": 4,
      "is_placing_user_applied": false,
      "is_user_applied": false,
      "issue_size": 6300000,
      "list_time": "2026-11-30",
      "list_timestamp": 1796014800000,
      "lucky_timestamp": 0,
      "name": "Primagrove",
      "offer_type": "UNSUPPORTED",
      "placing_apply_end_timestamp": 0,
      "placing_apply_limit": 0,
      "placing_apply_start_timestamp": 0,
      "placing_user_has_permission": false,
      "stock_status": "PENDING"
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

- 查詢其他市場近期新股列表，請使用對應市場接口：港股 `GET /api/v1.0/quote/ipo-list/hk`、A 股 `GET /api/v1.0/quote/ipo-list/cn`、新加坡 `GET /api/v1.0/quote/ipo-list/sg`、馬來西亞 `GET /api/v1.0/quote/ipo-list/my`、日股 `GET /api/v1.0/quote/ipo-list/jp`。
