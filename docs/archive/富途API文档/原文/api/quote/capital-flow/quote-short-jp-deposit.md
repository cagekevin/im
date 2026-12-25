---
title: 日股日證金借貸數據
sidebar_position: 18
---

# 日股日證金借貸數據

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/short/jp-deposit`

獲取日股日證金（Japan Securities Finance）每日借貸交易與融資融券持倉數據，僅支持 JP 市場。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 日股代碼（僅支持 `JP.*`），如 `JP.7203`、`JP.6301` |
| `count` | integer | 查詢 | 否 | 返回記錄條數，默認 `30`，範圍 `1~90` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/JP.7203/short/jp-deposit?count=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 每日日證金借貸記錄列表 |
| `items[].report_type` | string | 報告類型：`QUICK_REPORT`（速報）或 `CONFIRM_REPORT`（確報） |
| `items[].timestamp` | integer | 數據時間，Unix 毫秒時間戳 |
| `items[].date` | string | 數據日期（東京時區），格式 `YYYY-MM-DD` |
| `items[].close_price` | number | 收盤價（日元） |
| `items[].short_ratio` | number | 融券持倉佔總股本比例（百分數，如 `0.0047906` 表示 `0.0047906%`） |
| `items[].margin_buy_ratio` | number | 融資持倉佔總股本比例（百分數，如 `0.0021055` 表示 `0.0021055%`） |
| `items[].cover_days` | number | 回補天數 |
| `items[].lend_rate` | number | 逆日步 / 借貸費率 |
| `items[].financing_short_ratio` | number | 日證金融資融券倍率（融資餘額股數與融券餘額股數之比） |
| `items[].short_position` | object | 日證金融券賣空持倉明細 |
| `items[].short_position.open_position` | string | 新增賣空開倉（股），十進制整數字符串 |
| `items[].short_position.flat_position` | string | 賣空平倉償還（股），十進制整數字符串 |
| `items[].short_position.share_position` | string | 賣空持倉餘額（股），十進制整數字符串 |
| `items[].short_position.daily_change` | string | 較前日餘額變動（股），十進制整數字符串 |
| `items[].margin_buy_position` | object | 日證金融資買入持倉明細 |
| `items[].margin_buy_position.open_position` | string | 新增融資開倉（股），十進制整數字符串 |
| `items[].margin_buy_position.flat_position` | string | 融資平倉償還（股），十進制整數字符串 |
| `items[].margin_buy_position.share_position` | string | 融資持倉餘額（股），十進制整數字符串 |
| `items[].margin_buy_position.daily_change` | string | 較前日餘額變動（股），十進制整數字符串 |

**`report_type` 取值**

| 取值 | 說明 |
| --- | --- |
| `QUICK_REPORT` | 速報 |
| `CONFIRM_REPORT` | 確報 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "report_type": "QUICK_REPORT",
        "timestamp": 1795100400000,
        "date": "2026-11-20",
        "close_price": 3312,
        "short_ratio": 0.0047906,
        "margin_buy_ratio": 0.0021055,
        "cover_days": 20.4,
        "lend_rate": 0,
        "financing_short_ratio": 0.44,
        "short_position": {
          "open_position": "0",
          "flat_position": "70700",
          "share_position": "699200",
          "daily_change": "-70700"
        },
        "margin_buy_position": {
          "open_position": "43300",
          "flat_position": "101200",
          "share_position": "307300",
          "daily_change": "-57900"
        }
      },
      {
        "report_type": "CONFIRM_REPORT",
        "timestamp": 1795014000000,
        "date": "2026-11-19",
        "close_price": 3378,
        "short_ratio": 0.005275,
        "margin_buy_ratio": 0.0025022,
        "cover_days": 26,
        "lend_rate": 0,
        "financing_short_ratio": 0.474,
        "short_position": {
          "open_position": "0",
          "flat_position": "32200",
          "share_position": "769900",
          "daily_change": "-32200"
        },
        "margin_buy_position": {
          "open_position": "2500",
          "flat_position": "4500",
          "share_position": "365200",
          "daily_change": "-2000"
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
| -10 | no_data | 合法標的但當前無日證金借貸數據 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 支持 JP 市場的正股、ETF 及 REIT；傳入非 `JP.*` 市場代碼返回 `-8 unsupported`。
- `short_position` 與 `margin_buy_position` 內的股數均為十進制整數字符串。
- 周度信用交易持倉數據請使用[日股信用交易持倉](./quote-short-jp-credit)。
