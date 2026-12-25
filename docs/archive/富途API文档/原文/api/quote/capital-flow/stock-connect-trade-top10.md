---
title: "滬深港通十大活躍股"
sidebar_position: 10
---

# 滬深港通十大活躍股

<Badge type="info" text="GET" /> `/api/v1.0/quote/stock-connect/trade-top10`

獲取滬深港通十大成交活躍股列表，固定返回最多 10 條記錄，買賣量單位均為股。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `channel` | string | 查詢 | 是 | 通道代碼：`SH` 為滬股通，`SZ` 為深股通，`HK_SH` 為港股通（滬），`HK_SZ` 為港股通（深） |
| `date` | string | 查詢 | 否 | 查詢日期，格式 `yyyy-MM-dd`；不傳默認返回最近交易日 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/stock-connect/trade-top10?channel=HK_SH" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `update_time` | integer | 統計數據日期，Unix 秒級時間戳（精確到日） |
| `items` | object[] | 十大成交活躍股列表，按排名升序，最多 10 條；無數據時為空數組 |
| `items[].rank` | integer | 排名（`1~10`） |
| `items[].code` | string | 股票代碼，格式 `MARKET.CODE`，如 `HK.09988`、`SH.600519` |
| `items[].name` | string | 股票名稱（優先返回簡體中文名稱，無則回退英文名稱） |
| `items[].buy_shares` | integer | 買入量，單位股（港股通 `HK_SH`/`HK_SZ` 返回；缺失或為 0 時省略，如滬深股通 `SH`/`SZ`） |
| `items[].sell_shares` | integer | 賣出量，單位股（港股通 `HK_SH`/`HK_SZ` 返回；缺失或為 0 時省略，如滬深股通 `SH`/`SZ`） |
| `items[].turnover_shares` | integer | 買賣總量，單位股 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "update_time": 1795104000,
    "items": [
      {
        "rank": 1,
        "code": "HK.09988",
        "name": "阿里巴巴-W",
        "buy_shares": 1965742905,
        "sell_shares": 1365571200,
        "turnover_shares": 3331314105
      },
      {
        "rank": 2,
        "code": "HK.00700",
        "name": "腾讯控股",
        "buy_shares": 2245334540,
        "sell_shares": 1026005400,
        "turnover_shares": 3271339940
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `channel` 缺失、枚舉值非法或 `date` 格式不為 `yyyy-MM-dd` |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |
| -13 | quota_unavailable | 限頻服務暫不可用 |
