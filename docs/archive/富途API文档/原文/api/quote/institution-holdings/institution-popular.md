---
title: 熱門機構預覽
sidebar_position: 6
---

# 熱門機構預覽

<Badge type="info" text="GET" /> `/api/v1.0/quote/institution/popular`

獲取指定市場的熱門機構列表，以及每家機構最多 2 只代表性重倉股和最多 2 只近期增減持標的預覽。支持 `HK`、`US`、`SG`、`JP`、`AU`、`CA`、`MY`、`KR` 市場，默認查詢美股（`US`）。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `market` | string | 查詢 | 否 | 市場代碼，默認 `US`；可選 `HK`、`US`、`SG`、`JP`、`AU`、`CA`、`MY`、`KR` |
| `count` | integer | 查詢 | 否 | 返回熱門機構數量，默認 6，範圍 1~20 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/institution/popular?market=US&count=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 熱門機構列表；無數據時為空數組 |
| `items[].institution_id` | integer | 機構 ID |
| `items[].institution_name` | string | 機構名稱，如 `Berkshire Hathaway Inc.`；缺失時可能為 `null` |
| `items[].picture_url` | string | 機構頭像圖片鏈接；無頭像時省略 |
| `items[].top_holdings` | object[] | 代表性重倉股預覽，最多 2 只；無數據時為空數組 |
| `items[].top_holdings[].code` | string | 標的代碼，格式 `MARKET.CODE`，如 `US.AAPL` |
| `items[].top_holdings[].holding_value` | string | 持倉市值（上市貨幣，元，十進制數字字符串） |
| `items[].top_holdings[].portfolio_pct` | number | 佔機構投資組合市值比例，百分數 |
| `items[].recent_changes` | object[] | 近期代表性增減持標的預覽，最多 2 只；無數據時為空數組 |
| `items[].recent_changes[].code` | string | 標的代碼，格式 `MARKET.CODE`，如 `US.DAL` |
| `items[].recent_changes[].holding_value` | string | 持倉市值（上市貨幣，元，十進制數字字符串） |
| `items[].recent_changes[].portfolio_pct` | number | 佔機構投資組合市值比例，百分數 |
| `items[].recent_changes[].share_change` | string | 變動股數（十進制整數字符串） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "institution_id": 255251,
        "institution_name": "Berkshire Hathaway Inc.",
        "picture_url": "https://static.futunn.com/upload/00crypto/exchange0517/%E5%B7%B4%E8%8F%B2%E7%89%B9%E6%8C%81%E4%BB%93-582e11473649995efcafa2eb7ee1d76e.png?_=1630571930220",
        "recent_changes": [
          {
            "code": "US.BSP",
            "holding_value": "849310337.75",
            "portfolio_pct": 0.2472,
            "share_change": "20689655"
          },
          {
            "code": "US.DAL",
            "holding_value": "5156644500",
            "portfolio_pct": 1.5014,
            "share_change": "7130000"
          }
        ],
        "top_holdings": [
          {
            "code": "US.AAPL",
            "holding_value": "78075524308.48",
            "portfolio_pct": 22.7323
          },
          {
            "code": "US.AXP",
            "holding_value": "45740948190",
            "portfolio_pct": 13.3178
          }
        ]
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `market` 不在允許範圍，或 `count` 超出 1~20 |
| -5 | backend_biz_error / internal_error | 後端服務或處理異常 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 獲取市場全量機構列表請使用 [指定市場的機構持倉列表](./institution-list)，獲取單機構完整持倉概況請使用 [按機構 ID 獲取機構持倉概況](./institution-profile)。
