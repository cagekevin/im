---
title: "數字貨幣關聯正股"
sidebar_position: 7
---

# 數字貨幣關聯正股

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/crypto/related-equity`

查詢指定數字貨幣（如 `CC.BTC`、`CC.ETH`）關聯的加密貨幣概念正股列表（如 `US.MSTR`、`US.COIN`、`US.MARA`、`US.RIOT` 等），支持按正股所屬市場過濾及多字段排序。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 數字貨幣標的代碼，格式 `MARKET.CODE`（長度不超過 32 字節），如 `CC.BTC`、`CC.ETH` |
| `market` | string | 查詢 | 否 | 按正股所屬市場過濾：`ALL`（默認）、`US`、`HK`、`CA`、`AU`、`SG`、`JP` |
| `sort_field` | string | 查詢 | 否 | 排序字段：`PRICE`、`CHANGE_RATE`（默認）、`YTD_CHANGE_RATE`、`VOLUME`、`TURNOVER`、`MARKET_CAP` |
| `sort_dir` | string | 查詢 | 否 | 排序方向：`DESCENDING`（默認）或 `ASCENDING` |
| `page_size` | integer | 查詢 | 否 | 返回條數，默認 `50`，支持 `1`~`200` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/CC.BTC/crypto/related-equity?market=ALL&sort_field=CHANGE_RATE&sort_dir=DESCENDING&page_size=50" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 關聯正股列表；無數據時為空數組 |
| `items[].code` | string | 關聯正股標的代碼，如 `US.MSTR` |
| `items[].name` | string | 標的名稱 |
| `items[].price` | number | 最新價 |
| `items[].change_rate` | number | 漲跌幅，百分數（如 `1.2` 表示 1.2%） |
| `items[].ytd_change_rate` | number | 年初至今漲跌幅，百分數 |
| `items[].volume` | string | 成交量數字字符串 |
| `items[].turnover` | string | 成交額數字字符串 |
| `items[].market_cap` | string | 總市值數字字符串（僅正股返回；無數據或為空時省略） |
| `items[].assets_size` | string | 資產管理規模（AUM）數字字符串（僅 ETF 返回；正股接口通常省略） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "code": "US.MSTR",
        "name": "Strategy",
        "price": 185.4,
        "change_rate": 3.25,
        "ytd_change_rate": 42.1,
        "volume": "12450300",
        "turnover": "2308285620",
        "market_cap": "45120000000"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如 `symbol` 格式非 `MARKET.CODE`、`market`/`sort_field`/`sort_dir` 不在枚舉內或 `page_size` 超出範圍 |
| -5 | backend_biz_error / internal_error | 服務端業務錯誤或內部調用異常 |
| -7 | invalid_symbol | `symbol` 格式合法但標的不存在 |
| -8 | unsupported | `symbol` 使用了不支持的市場前綴 |
| -9 | permission_denied | 訪問策略拒絕 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | quota_unavailable | 限頻服務暫不可用 |
