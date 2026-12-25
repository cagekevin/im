---
title: "歷史證券代碼解析"
sidebar_position: 11
---

# 歷史證券代碼解析

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/historical-info`

按歷史日期解析證券代碼。傳入當前證券代碼（如 `HK.00700`）與日期，返回該日對應的證券代碼、交易所代碼、名稱及上市和退市時間，可用於關聯舊新聞、歷史財報或識別代碼複用。該日無記錄時 `items` 為空數組。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 當前證券代碼，格式 `MARKET.CODE`，如 `HK.00700`、`US.AAPL`（最多 32 字節） |
| `date` | string | 查詢 | 是 | 解析日期，格式 `yyyy-MM-dd`（含），按該日解析代碼 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.AAPL/historical-info?date=2020-01-02" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 匹配的歷史證券列表，無記錄時為空數組 |
| `items[].code` | string | 解析後的當前證券代碼，如 `HK.00700`；歷史標的已退市或無法解析時為空串 |
| `items[].src_code` | string | 該日交易所代碼，如 `00700`、`AAPL` |
| `items[].exchange` | string | 交易所代碼，如 `SEHK`、`US`、`SSE`、`SZSE` |
| `items[].name` | string | 英文名稱 |
| `items[].sc_name` | string | 簡體中文名稱 |
| `items[].tc_name` | string | 繁體中文名稱 |
| `items[].listing_time` | integer | 上市或生效時間，Unix 秒時間戳；無數據時省略 |
| `items[].delisting_flag` | boolean | 該日是否已退市 |
| `items[].delisting_time` | integer | 退市時間，Unix 秒時間戳；未退市或無數據時省略 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "code": "US.AAPL",
        "delisting_flag": false,
        "exchange": "US",
        "listing_time": 345398400,
        "name": "Apple",
        "sc_name": "苹果",
        "src_code": "AAPL",
        "tc_name": "蘋果"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失、格式不合法或日期不是有效日曆日 |
| -5 | backend_biz_error | 內部查詢處理失敗 |
| -9 | permission_denied | 當前訪問策略拒絕 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | quota_unavailable | 限頻服務暫不可用 |
