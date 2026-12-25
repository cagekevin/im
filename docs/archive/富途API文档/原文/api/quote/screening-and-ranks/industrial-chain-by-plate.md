---
title: 關聯產業鏈
sidebar_position: 19
---

# 關聯產業鏈

<Badge type="info" text="GET" /> `/api/v1.0/quote/industrial-chain/by-plate`

按產業板塊代碼或板塊數值 ID 反查關聯產業鏈，返回產業鏈基本信息、市值、成分股數、鏈景氣度、AI 一句話解讀及領漲股 Top 3。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `plate_code` | string | 查詢 | 否 | 板塊代碼（如 `HK.LIST1284`）或數字 ID 字符串，最長 64 字節；與 `plate_id` 至少傳一個，同時傳入時優先使用 `plate_code` |
| `plate_id` | integer | 查詢 | 否 | 產業板塊數值 ID（正整數）；與 `plate_code` 至少傳一個 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/industrial-chain/by-plate?plate_id=10010158" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 關聯產業鏈列表；無關聯時為空數組 |
| `items[].chain_id` | integer | 產業鏈 ID |
| `items[].chain_type` | string | 產業鏈結構類型：`CHAIN`（鏈式）、`PARALLEL`（並列）、`UP_MID_DOWN`（上中下游）、`UNKNOWN`（未知） |
| `items[].name` | string | 產業鏈名稱 |
| `items[].market_cap` | number | 相關總市值（上市貨幣，元） |
| `items[].stocks_num` | integer | 成分股數量 |
| `items[].prosperity_score` | number | 鏈景氣分，範圍 0~100，精度 0.01；未評級時為 0 |
| `items[].prosperity_band` | string | 鏈景氣檔位：`BOOMING`、`EXPANDING`、`STABLE`、`SUBDUED` 或 `UNSPECIFIED`（未評級） |
| `items[].ai_interpretation` | string | 鏈 AI 一句話解讀；無數據時省略 |
| `items[].top_stocks` | object[] | 領漲股 Top 3；無數據時為空數組 |
| `items[].top_stocks[].code` | string | 標的代碼 |
| `items[].top_stocks[].name` | string | 標的名稱 |
| `items[].top_stocks[].change_ratio` | number | 漲跌幅（百分數，如 `1.25` 表示 `1.25%`） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "chain_id": 9610020,
        "chain_type": "UP_MID_DOWN",
        "market_cap": 41249066482754.65,
        "name": "AI",
        "prosperity_band": "UNSPECIFIED",
        "prosperity_score": 0,
        "stocks_num": 333,
        "top_stocks": []
      },
      {
        "chain_id": 9610025,
        "chain_type": "UP_MID_DOWN",
        "market_cap": 34544633679013.19,
        "name": "VR/AR",
        "prosperity_band": "UNSPECIFIED",
        "prosperity_score": 0,
        "stocks_num": 197,
        "top_stocks": []
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `plate_code` 與 `plate_id` 均未傳，或參數格式不合法 |
| -5 | backend_biz_error / internal_error | 數據查詢或服務異常 |
| -7 | invalid_symbol | 傳入帶市場前綴的 `plate_code` 但未匹配到已知板塊 |
| -8 | unsupported | `plate_code` 市場前綴不支持 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 查詢產業鏈目錄請使用 [產業鏈列表](./industrial-chain-list)；查看板塊簡介請使用 [產業板塊簡介](./industrial-plate-info)。
