---
title: "市場無風險利率"
sidebar_position: 21
---

# 市場無風險利率

<Badge type="info" text="GET" /> `/api/v1.0/quote/risk-free-rate`

查詢港股、美股及日股市場的無風險利率。不傳 `rate_time` 時返回最新可用值，傳入整數 Unix 秒時返回最接近該時刻的記錄。利率以小數表示（例如 `0.05` 表示 `5%`）；某市場沒有記錄時省略對應字段，不補零。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `rate_time` | integer | 查詢 | 否 | 查詢時間，整數 Unix 秒（如 `1704067200`），範圍 `1` 到 `253402300799`；不傳則查詢最新利率，不接受毫秒或小數 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/risk-free-rate" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。成功時 `code=0`、`message="success"`；失敗時返回負數 `code`、`message` 與 `trace_id`。各利率字段均為小數形式（如 `0.05` 表示 `5%`），無記錄時省略。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `hk_rate` | number | 港股無風險利率 |
| `us_rate` | number | 美股無風險利率 |
| `jp_rate` | number | 日股無風險利率 |
| `update_time` | integer | 利率更新時間，Unix 秒時間戳；缺失時省略 |

## 響應示例

查詢最新利率：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "hk_rate": 0.042095,
    "jp_rate": 0.013311,
    "us_rate": 0.042095
  }
}
```

傳入 `rate_time=1704067200` 查詢歷史記錄時，若日本市場該時刻暫無數據，`jp_rate` 將被省略：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "hk_rate": 0.052637,
    "us_rate": 0.052637
  }
}
```

## 錯誤碼

| code | 說明 |
| --- | --- |
| -3 | 參數不合法，例如 `rate_time` 小於 `1`、大於 `253402300799`、或傳入小數/毫秒時間戳 |
| -5 | 數據服務返回異常（例如指定時間無可用歷史記錄） |
| -11 | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | 限頻服務暫不可用 |
