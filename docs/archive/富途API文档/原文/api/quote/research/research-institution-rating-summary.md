---
title: 機構個股評級彙總
sidebar_position: 53
---

# 機構個股評級彙總

<Badge type="info" text="GET" /> `/api/v1.0/quote/{code}/research/institution-rating-summary`

查詢指定機構在單個標的下的機構基礎信息（僅返回 `institution_uid` 與 `institution_name`；未查到對應機構時返回空對象 `{}`）。如需查詢該機構對標的的具體歷史評級列表，請調用 `GET /api/v1.0/quote/{code}/research/institution-ratings`。無需實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `code` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `US.AAPL` |
| `institution_uid` | string | 查詢 | 是 | 機構 UID |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.AAPL/research/institution-rating-summary?institution_uid=f5ec822c-d561-4db3-a09d-a1e71a9a832f" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `institution_name` | string | 機構名稱；未查到對應機構信息時省略 |
| `institution_uid` | string | 機構 UID；未查到對應機構信息時省略 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "institution_name": "J.P. Morgan",
    "institution_uid": "f5ec822c-d561-4db3-a09d-a1e71a9a832f"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `code` 格式不符合 `MARKET.CODE` 或 `institution_uid` 缺失 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | 標的代碼在證券庫中不存在 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 若傳入未知的 `institution_uid`，接口仍返回 `ret_code: 0`，`data` 為空對象 `{}`。
- 本接口目前僅返回機構標識信息，不含逐條評級明細；查詢某機構對單個標的的歷史評級與目標價請使用 `GET /api/v1.0/quote/{code}/research/institution-ratings`。
