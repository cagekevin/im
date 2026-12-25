---
title: 產業鏈與板塊成分股
sidebar_position: 23
---

# 產業鏈與板塊成分股

<Badge type="info" text="GET" /> `/api/v1.0/quote/industrial-plate/stock`

獲取產業鏈或產業板塊的成分股列表，支持按代碼、漲跌幅、成交額、成交量或市值排序與遊標分頁，並支持按多市場過濾。需登錄且具備目標市場的實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `chain_id` | integer | 查詢 | 否 | 產業鏈 ID（正整數）；與 `plate_id` 至少傳一個，同時傳入時按 `plate_id` 拉取 |
| `plate_id` | integer | 查詢 | 否 | 產業板塊數值 ID（正整數）；與 `chain_id` 至少傳一個 |
| `market` | string[] | 查詢 | 否 | 成分股市場過濾，同名多值傳入（如 `market=HK&market=US`），最多 9 項，可選 `HK`、`US`、`SH`、`SZ`、`SG`、`JP`、`AU`、`CA`、`MY`；不傳時查詢當前已具備實時權限的市場，指定市場均需實時行情權限 |
| `sort_field` | string | 查詢 | 否 | 排序字段：`MARKET_VAL`（市值，默認）、`CODE`（代碼）、`CHANGE_RATE`（漲跌幅）、`TURNOVER`（成交額）、`VOLUME`（成交量） |
| `sort_dir` | string | 查詢 | 否 | 排序方向：`DESCENDING`（降序，默認）、`ASCENDING`（升序） |
| `page_flag` | string | 查詢 | 否 | 翻頁遊標，首頁不傳或傳空串；下一頁回傳上一頁 `pagination.page_flag`，直至 `pagination.completed` 為 `true`，最長 64 字節 |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，範圍 1~200，默認 50 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/industrial-plate/stock?plate_id=10010158&page_size=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 成分股列表；無數據時為空數組 |
| `items[].code` | string | 標的代碼，如 `US.AAPL` |
| `items[].name` | string | 標的名稱 |
| `items[].cur_price` | string | 最新價（數字字符串） |
| `items[].change_ratio` | string | 漲跌幅（百分數，數字字符串，如 `-1.904` 表示 `-1.904%`） |
| `items[].turnover` | string | 成交額（數字字符串，上市貨幣，元） |
| `items[].volume` | string | 成交量（數字字符串，單位：股） |
| `items[].prosperity_band` | string | 個股景氣檔位：`BOOMING`、`EXPANDING`、`STABLE`、`SUBDUED` 或 `UNSPECIFIED`（未評級） |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `total` | integer | 符合查詢條件的成分股總數 |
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
        "change_ratio": "-1.904",
        "code": "US.AAPL",
        "cur_price": "342.56",
        "name": "苹果",
        "prosperity_band": "UNSPECIFIED",
        "turnover": "27860681030",
        "volume": "80692545"
      },
      {
        "change_ratio": "-2.765",
        "code": "US.MSFT",
        "cur_price": "484.52",
        "name": "微软",
        "prosperity_band": "UNSPECIFIED",
        "turnover": "23061728221",
        "volume": "47200018"
      }
    ]
  },
  "pagination": {
    "completed": false,
    "page_flag": "2",
    "total": 54
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `chain_id` 與 `plate_id` 均未傳，或參數取值不在允許範圍內 |
| -5 | backend_biz_error / internal_error | 數據查詢或服務異常 |
| -9 | permission_denied | 未登錄或缺少目標市場的實時行情權限 |
| -11 | rate_limited | 請求頻率超出限制 |
