---
title: 板塊熱力圖
sidebar_position: 17
---

# 板塊熱力圖

<Badge type="info" text="GET" /> `/api/v1.0/quote/heatmap`

獲取指定市場行業、概念或主題板塊的熱力圖數據，支持按漲跌幅、市值、成交額或熱度排序分頁。需登錄且具備所請求市場的實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `market` | string | 查詢 | 是 | 市場代碼：`HK`、`US`、`SH`、`SZ`、`SG`、`JP`、`AU`、`CA`、`MY`、`KR`；`SH` 與 `SZ` 共用 A 股板塊集合 |
| `plate_type` | string | 查詢 | 否 | 板塊類型：`INDUSTRY`（行業，默認）、`CONCEPT`（概念）、`THEME`（主題／特色板塊） |
| `sort_field` | string | 查詢 | 否 | 排序字段：`CHANGE_RATE`（漲跌幅，默認）、`MARKET_VAL`（市值）、`TURNOVER`（成交額）、`HOT`（熱度） |
| `sort_dir` | string | 查詢 | 否 | 排序方向：`DESCENDING`（降序，默認）、`ASCENDING`（升序） |
| `page_flag` | string | 查詢 | 否 | 翻頁遊標，首頁不傳或傳空串；下一頁回傳上一頁 `pagination.page_flag`，直至 `pagination.completed` 為 `true`，最長 64 字節 |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，範圍 1~200，默認 30 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/heatmap?market=HK&page_size=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 板塊熱力圖列表；無數據時為空數組 |
| `items[].plate` | string | 板塊代碼，如 `HK.LIST1053` |
| `items[].plate_name` | string | 板塊名稱 |
| `items[].cur_price` | string | 板塊最新價（數字字符串） |
| `items[].change_rate` | number | 漲跌幅（百分數，如 `4.39` 表示 `4.39%`） |
| `items[].turnover` | string | 成交額（數字字符串，上市貨幣，元） |
| `items[].volume` | string | 成交量（數字字符串，單位：股） |
| `items[].market_val` | number | 總市值（上市貨幣，元） |
| `items[].pe_avg` | number | 平均市盈率 |
| `items[].rise_count` | integer | 上漲成分股家數 |
| `items[].fall_count` | integer | 下跌成分股家數 |
| `items[].equal_count` | integer | 平盤成分股家數 |
| `items[].leader_stock` | string | 領漲股代碼，如 `HK.02028`；無數據時省略 |
| `items[].description` | string | 板塊描述；無描述時省略 |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `total` | integer | 符合查詢條件的板塊總數 |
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
        "plate": "HK.LIST1053",
        "plate_name": "电脑及周边器材",
        "cur_price": "3304.689567234",
        "change_rate": 4.386659175346236,
        "turnover": "1788874554",
        "volume": "135909338",
        "market_val": 513439013705.062,
        "pe_avg": 16.906,
        "rise_count": 9,
        "fall_count": 6,
        "equal_count": 11,
        "leader_stock": "HK.02028"
      },
      {
        "plate": "HK.LIST1049",
        "plate_name": "珠宝钟表",
        "cur_price": "1585.502117989",
        "change_rate": 4.2567942740246485,
        "turnover": "179324712",
        "volume": "5698225",
        "market_val": 55882606164.904,
        "pe_avg": 12.28,
        "rise_count": 6,
        "fall_count": 6,
        "equal_count": 3,
        "leader_stock": "HK.00986"
      }
    ]
  },
  "pagination": {
    "completed": false,
    "page_flag": "30",
    "total": 113
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `market` 缺失或參數取值不在允許範圍內 |
| -5 | backend_biz_error / internal_error | 數據查詢或服務異常 |
| -9 | permission_denied | 未登錄或缺少所請求市場的實時行情權限 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 漲跌區間分佈統計請使用 [板塊漲跌分佈](./heatmap-rise-fall-distribution)。
