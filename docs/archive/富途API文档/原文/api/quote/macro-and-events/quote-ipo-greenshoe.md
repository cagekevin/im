---
title: 港股新股超額配售
sidebar_position: 23
---

# 港股新股超額配售

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/ipo/greenshoe`

獲取港股新股的綠鞋（超額配售權）公開資料，包括是否有綠鞋、是否已執行、計劃及實際配售股數與募資額等，不含個人申購記錄。無需實時行情權限；無綠鞋數據或非港股標的返回空對象 `{}`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 港股代碼，格式 `MARKET.CODE`，如 `HK.09660`（最多 32 字符） |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.09660/ipo/greenshoe" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `has_greenshoe` | boolean | 是否有綠鞋（超額配售權）安排；無數據時省略 |
| `executed` | boolean | 是否已執行綠鞋；未執行或無數據時省略 |
| `expire_time` | integer | 綠鞋行權完成或截止日，Unix 秒時間戳（香港當地 00:00:00）；無數據時省略 |
| `list_time` | integer | 超額配售股份上市日，Unix 秒時間戳（香港當地 00:00:00）；無數據時省略 |
| `planned_shares` | string | 預計超額配售股數（十進制數字字符串）；無數據時省略 |
| `actual_shares` | string | 實際超額配售股數（十進制數字字符串）；未執行或無數據時省略 |
| `planned_proceeds` | string | 預計超額配售所得款項（HKD，十進制數字字符串）；無數據時省略 |
| `actual_proceeds` | string | 實際超額配售募資總額（HKD，十進制數字字符串）；未執行或無數據時省略 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "actual_proceeds": "680006124",
    "actual_shares": "170427600",
    "executed": true,
    "expire_time": 1732032000,
    "has_greenshoe": true,
    "list_time": 1732464000,
    "planned_proceeds": "757000000",
    "planned_shares": "203265600"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式不合法或超過 32 字符 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |
