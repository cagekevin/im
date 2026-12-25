---
title: "數字貨幣關聯期貨"
sidebar_position: 8
---

# 數字貨幣關聯期貨

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/crypto/related-future`

查詢指定數字貨幣（如 `CC.BTC`、`CC.ETH`）關聯的 CME / 港交所期貨合約列表。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 數字貨幣標的代碼，格式 `MARKET.CODE`（長度不超過 32 字節），如 `CC.BTC`、`CC.ETH` |
| `page_size` | integer | 查詢 | 否 | 返回條數，默認 `50`，支持 `1`~`200` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/CC.BTC/crypto/related-future?page_size=50" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 關聯期貨合約列表；無數據時為空數組 |
| `items[].code` | string | 期貨合約代碼 |
| `items[].name` | string | 期貨合約名稱 |
| `items[].price` | number | 最新價 |
| `items[].change_rate` | number | 漲跌幅，百分數（如 `1.2` 表示 1.2%） |
| `items[].ytd_change_rate` | number | 年初至今漲跌幅，百分數 |
| `items[].volume` | string | 成交量數字字符串 |
| `items[].turnover` | string | 成交額數字字符串 |
| `items[].market_cap` | string | 總市值數字字符串（僅正股返回；期貨接口通常省略） |
| `items[].assets_size` | string | 資產管理規模（AUM）數字字符串（僅 ETF 返回；期貨接口通常省略） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "code": "US.BTCmain",
        "name": "CME Bitcoin Futures",
        "price": 91250.0,
        "change_rate": 1.85,
        "ytd_change_rate": 38.4,
        "volume": "15420",
        "turnover": "7035375000"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如 `symbol` 格式非 `MARKET.CODE` 或 `page_size` 超出範圍 |
| -5 | backend_biz_error / internal_error | 服務端業務錯誤或內部調用異常 |
| -7 | invalid_symbol | `symbol` 格式合法但標的不存在 |
| -8 | unsupported | `symbol` 使用了不支持的市場前綴 |
| -9 | permission_denied | 訪問策略拒絕 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | quota_unavailable | 限頻服務暫不可用 |
