---
title: 日股信用交易持倉
sidebar_position: 17
---

# 日股信用交易持倉

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/short/jp-credit`

獲取日股信用交易（融資買入、融券賣空與買賣淨差額）的周度持倉明細，僅支持 JP 市場。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 日股代碼（僅支持 `JP.*`），如 `JP.7203`、`JP.6301` |
| `count` | integer | 查詢 | 否 | 返回記錄條數，默認 `30`，範圍 `1~90` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/JP.7203/short/jp-credit?count=1" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 周度信用交易持倉記錄列表 |
| `items[].timestamp` | integer | 數據時間，Unix 毫秒時間戳 |
| `items[].date` | string | 數據日期（東京時區），格式 `YYYY-MM-DD` |
| `items[].close_price` | number | 收盤價（日元） |
| `items[].last_close_price` | number | 上一交易日收盤價（日元） |
| `items[].financing_short_ratio` | number | 信用倍率（融資持倉股數與融券賣空持倉股數之比，如 `3.36` 表示 `3.36` 倍） |
| `items[].short_position_ratio` | number | 融券賣空持倉佔總股本比例（百分數，如 `0.0160342` 表示 `0.0160342%`） |
| `items[].margin_buy_position_ratio` | number | 融資買入持倉佔總股本比例（百分數，如 `0.0538136` 表示 `0.0538136%`） |
| `items[].short_position` | object | 融券賣空持倉明細 |
| `items[].short_position.total` | string | 賣空持倉合計（股），十進制整數字符串 |
| `items[].short_position.negotiable` | string | 一般信用賣空持倉（股），十進制整數字符串 |
| `items[].short_position.standardized` | string | 制度信用賣空持倉（股），十進制整數字符串 |
| `items[].short_position.weekly_change` | string | 較上週賣空持倉變動（股），十進制整數字符串 |
| `items[].margin_buy_position` | object | 融資買入持倉明細 |
| `items[].margin_buy_position.total` | string | 融資買持倉合計（股），十進制整數字符串 |
| `items[].margin_buy_position.negotiable` | string | 一般信用融資買持倉（股），十進制整數字符串 |
| `items[].margin_buy_position.standardized` | string | 制度信用融資買持倉（股），十進制整數字符串 |
| `items[].margin_buy_position.weekly_change` | string | 較上週融資買持倉變動（股），十進制整數字符串 |
| `items[].diff_position` | object | 融資買入減融券賣空淨差額明細 |
| `items[].diff_position.total` | string | 淨差額合計（股），十進制整數字符串 |
| `items[].diff_position.weekly_change` | string | 較上週淨差額變動（股），十進制整數字符串 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "timestamp": 1795014000000,
        "date": "2026-11-19",
        "close_price": 3378,
        "last_close_price": 3391,
        "financing_short_ratio": 3.36,
        "short_position_ratio": 0.0160342,
        "margin_buy_position_ratio": 0.0538136,
        "short_position": {
          "total": "2340200",
          "negotiable": "250400",
          "standardized": "2089800",
          "weekly_change": "-1700"
        },
        "margin_buy_position": {
          "total": "7854100",
          "negotiable": "4294900",
          "standardized": "3559200",
          "weekly_change": "-41600"
        },
        "diff_position": {
          "total": "5513900",
          "weekly_change": "-39900"
        }
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式非法或 `count` 超出 `1~90` 範圍 |
| -7 | invalid_symbol | 標的代碼不存在或未在證券庫中匹配到 |
| -8 | unsupported | 非 JP 市場或標的品類不支持 |
| -10 | no_data | 合法標的但當前無信用交易持倉數據 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 支持 JP 市場的正股、ETF 及 REIT；傳入非 `JP.*` 市場代碼返回 `-8 unsupported`。
- `short_position`、`margin_buy_position`、`diff_position` 內的股數均為十進制整數字符串。
- 日證金每日借貸與融資融券餘額數據請使用[日股日證金借貸數據](./quote-short-jp-deposit)。
