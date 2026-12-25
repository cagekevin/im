---
title: 查詢訂閱額度
sidebar_position: 30
---

# 查詢訂閱額度

<Badge type="info" text="GET" /> `/api/v1.0/quote/quotas/subscription`

查詢當前已認證用戶的訂閱額度使用情況。各地區內相同訂閱鍵跨連接去重（K 線按標的、週期和復權方式參與計數），賬號總用量 `used` 按各地區賬本計數相加；派生深度不重複佔用，期權與正股共用同一訂閱池。無分頁。

## 請求參數

本接口無需請求參數。

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/quotas/subscription" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `total` | integer | 當前權限總額度上限 |
| `used` | integer | 當前已佔用數量 |
| `remaining` | integer | 扣除已佔用後的剩餘額度（`max(total - used, 0)`） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "remaining": 2000,
    "total": 2000,
    "used": 0
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | `missing_uid` | 缺少已認證用戶身份 |
| -9 | `permission_denied` | 當前訪問策略拒絕 |
| -11 | `rate_limited` | 請求頻率超出限制；若返回 `Retry-After`，按其秒數退避 |
| -13 | `quota_unavailable` | 權限或用量查詢依賴暫時不可用 |

## 說明

- 總額度由賬號行情權限決定（示例數值僅作演示，不代表所有賬號的固定配額），WebAPI 使用量獨立於 OpenD。
- 權限或用量查詢失敗時直接返回業務錯誤，不會以零用量代替查詢失敗。
