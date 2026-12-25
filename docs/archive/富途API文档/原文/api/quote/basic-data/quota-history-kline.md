---
title: 查詢歷史 K 線額度
sidebar_position: 29
---

# 查詢歷史 K 線額度

<Badge type="info" text="GET" /> `/api/v1.0/quote/quotas/history-kline`

查詢當前已認證用戶在指定歷史 K 線額度池的用量。普通標的和期權分池統計，兩池上限相同且獨立計量；期權按市場、標的和到期日去重計數。首次成功取得非空歷史 K 線數據時佔用額度，默認有效期 7 天（7×24 小時），重複讀取不延期。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `pool` | string | 查詢 | 否 | 額度池，可選 `standard`（普通標的，默認）或 `option`（期權鏈） |
| `offset` | integer | 查詢 | 否 | 已佔用明細的起始偏移量，從 `0` 開始，默認 `0` |
| `limit` | integer | 查詢 | 否 | 每頁最多返回的明細數，範圍 1~200，默認 `100` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/quotas/history-kline?pool=standard&offset=0&limit=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `pool` | string | 本次查詢的額度池（`standard` 或 `option`） |
| `total` | integer | 當前權限總額度上限 |
| `used` | integer | 當前已佔用數量 |
| `reserved` | integer | 尚在處理中的請求臨時預佔的新標的數（預佔有效期 60 秒） |
| `remaining` | integer | 扣除已佔用後的剩餘額度（`max(total - used, 0)`） |
| `available` | integer | 扣除已佔用與預佔後可立即使用的額度（`max(total - used - reserved, 0)`） |
| `details` | object[] | 本頁已佔用目標列表，按釋放時間升序排列（不含預佔）；無佔用時為空數組 |
| `details[].target_id` | string | 不透明的計量目標 ID（不可作為行情標的代碼使用） |
| `details[].expires_at` | integer | 額度釋放時間，Unix 秒時間戳 |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `offset` | integer | 本頁起始偏移量 |
| `limit` | integer | 本頁請求的最大明細數 |
| `has_more` | boolean | 是否還有更多明細；為 `true` 時可用 `offset + limit` 獲取下一頁 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "available": 1876,
    "details": [
      {
        "target_id": "82673841484938",
        "expires_at": 1795857225
      },
      {
        "target_id": "82673841483487",
        "expires_at": 1795857237
      }
    ],
    "pool": "standard",
    "remaining": 1876,
    "reserved": 0,
    "total": 2000,
    "used": 124
  },
  "pagination": {
    "has_more": true,
    "limit": 2,
    "offset": 0
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | `missing_uid` | 缺少已認證用戶身份 |
| -3 | `invalid_parameter` | `pool`、`offset` 或 `limit` 參數不合法 |
| -9 | `permission_denied` | 當前訪問策略拒絕 |
| -11 | `rate_limited` | 請求頻率超出限制；若返回 `Retry-After`，按其秒數退避 |
| -13 | `quota_unavailable` | 權限或用量查詢依賴暫時不可用 |

## 說明

- 總額度由賬號行情權限決定（示例數值僅作演示，不代表所有賬號的固定配額），WebAPI 使用量獨立於 OpenD。
- 權限或用量查詢失敗時直接返回業務錯誤，不會以零用量代替查詢失敗。
