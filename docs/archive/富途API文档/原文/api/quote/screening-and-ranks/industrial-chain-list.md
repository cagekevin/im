---
title: 產業鏈列表
sidebar_position: 21
---

# 產業鏈列表

<Badge type="info" text="GET" /> `/api/v1.0/quote/industrial-chain/list`

獲取指定市場的產業鏈列表，支持關鍵字搜索與遊標分頁，返回產業鏈基本資料、市值、成分股數量、代表性相關標的、鏈景氣度、AI 一句話解讀及領漲股。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `market` | string | 查詢 | 是 | 市場代碼：`HK`、`US`、`SH`、`SZ`、`SG`、`JP`、`AU`、`CA`、`MY`；`SH` 與 `SZ` 均映射為 A 股產業鏈 |
| `keyword` | string | 查詢 | 否 | 搜索關鍵字，最長 64 字節；不傳時按默認順序返回 |
| `page_flag` | string | 查詢 | 否 | 翻頁遊標，首頁不傳或傳空串；下一頁回傳上一頁 `pagination.page_flag`，直至 `pagination.completed` 為 `true`，最長 64 字節 |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，範圍 1~50，默認 20 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/industrial-chain/list?market=HK&keyword=%E4%BA%BA%E5%BD%A2%E6%9C%BA%E5%99%A8%E4%BA%BA" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 產業鏈列表；無數據時為空數組 |
| `items[].chain_id` | integer | 產業鏈 ID |
| `items[].chain_type` | string | 產業鏈結構類型：`CHAIN`（鏈式）、`PARALLEL`（並列）、`UP_MID_DOWN`（上中下游）、`UNKNOWN`（未知） |
| `items[].name` | string | 產業鏈名稱 |
| `items[].detail` | string | 產業鏈簡介；無簡介時為空串 |
| `items[].market_cap` | number | 相關總市值（上市貨幣，元） |
| `items[].stocks_num` | integer | 成分股數量 |
| `items[].related_securities` | string[] | 相關代表性標的代碼列表 |
| `items[].prosperity_score` | number | 鏈景氣分，範圍 0~100，精度 0.01；未評級時為 0 |
| `items[].prosperity_band` | string | 鏈景氣檔位，取值見下方說明 |
| `items[].ai_interpretation` | string | 鏈 AI 一句話解讀；無數據時省略 |
| `items[].top_stocks` | object[] | 領漲股 Top 3；無數據時為空數組 |
| `items[].top_stocks[].code` | string | 標的代碼 |
| `items[].top_stocks[].name` | string | 標的名稱 |
| `items[].top_stocks[].change_ratio` | number | 漲跌幅（百分數，如 `1.25` 表示 `1.25%`） |

**`prosperity_band` 取值**

| 取值 | 說明 |
| --- | --- |
| `BOOMING` | 高景氣（景氣分不低於 85） |
| `EXPANDING` | 擴張（70~85） |
| `STABLE` | 平穩（55~70） |
| `SUBDUED` | 低迷（低於 55） |
| `UNSPECIFIED` | 未評級 |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `total` | integer | 符合查詢條件的產業鏈總數 |
| `completed` | boolean | 是否已到末頁；為 `true` 時停止翻頁 |
| `page_flag` | string | 下一頁遊標；`completed` 為 `false` 時回傳給下一次請求，末頁為空串 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "chain_id": 9610089,
        "chain_type": "UP_MID_DOWN",
        "detail": "",
        "market_cap": 21114456358538.17,
        "name": "人形机器人",
        "prosperity_band": "UNSPECIFIED",
        "prosperity_score": 0,
        "related_securities": [
          "HK.00700",
          "HK.01810"
        ],
        "stocks_num": 212,
        "top_stocks": []
      }
    ]
  },
  "pagination": {
    "completed": true,
    "page_flag": "",
    "total": 1
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `market` 缺失或參數取值不在允許範圍內 |
| -5 | backend_biz_error / internal_error | 數據查詢或服務異常 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 查詢單條產業鏈的節點樹請使用 [產業鏈詳情](./industrial-chain-detail)；按板塊反查產業鏈請使用 [關聯產業鏈](./industrial-chain-by-plate)。
