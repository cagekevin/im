---
title: 撤單
sidebar_position: 9
---

# 撤單

<Badge type="tip" text="POST" /> `/api/v1.0/sim-trade/{acc_id}/orders/{order_id}/cancel`

撤銷未完結的模擬交易訂單（如 `status=2` 已提交、`status=3` 部分成交等活動狀態訂單）；對已撤銷訂單（`status=5`）重複撤單冪等返回成功。需登錄用戶認證，所需權限範圍：`trade:write`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `acc_id` | string | 路徑 | 是 | 模擬交易業務賬戶 ID（完整 64 位數字字符串） |
| `order_id` | string | 路徑 | 是 | 要撤銷的訂單 ID |
| `market` | integer | 請求體 | 是 | 賬戶市場 ID，必須與 `acc_id` 對應賬戶的 `market_id` 一致（如 `1` 港股、`100` 美股融資融券） |

## 請求示例

```bash
curl -s -X POST "https://webapi.futunn.com/api/v1.0/sim-trade/10000001/orders/9000002/cancel" \
  -H "Authorization: Bearer <AccessToken>" \
  -H "Content-Type: application/json" \
  -d '{"market":100}'
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `order_id` | string | 被撤銷的訂單 ID（與路徑參數 `order_id` 一致） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "order_id": "9000002"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 缺少必填字段 `market` 或字段類型錯誤 |
| -5 | backend_biz_error | 訂單不存在、當前狀態不可撤、`market` 與賬戶不匹配或業務校驗失敗 |
| -5 | internal_error | 無法解析用戶歸屬地或內部調用異常 |
| -9 | permission_denied | 當前訪問策略拒絕 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | quota_unavailable | 限頻服務暫不可用 |
