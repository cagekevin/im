---
title: 末日期權標的篩選
sidebar_position: 28
---

# 末日期權標的篩選

<Badge type="info" text="GET" /> `/api/v1.0/quote/option-zero-dte-screener`

篩選具有當日或最近末日期權（0DTE）的美股標的，僅支持 `US_SECURITY` 與 `US_INDEX`，`page_size` 默認 50、最大 500。返回標的價量、IV/HV、期權成交與持倉量、最後交易時間、行權日微秒時間戳及 `chain_info`（用於傳給 [指定標的+行權日的末日期權合約列表](./option-zero-dte-contract)）；需登錄且具備美股期權實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `option_market` | string | 查詢 | 是 | 期權市場，僅支持 `US_SECURITY`（美股股票）與 `US_INDEX`（美股指數） |
| `sort_type` | string | 查詢 | 否 | 排序字段，默認 `VOLUME`；可選 `VOLUME`、`IV`、`CHANGE_RATE`、`OPEN_INTEREST`、`MARKET_CAP` |
| `is_asc` | boolean | 查詢 | 否 | 是否升序排列，默認 `false`（降序） |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 50，範圍 1~500 |
| `page_flag` | string | 查詢 | 否 | 翻頁遊標；首頁不傳或傳空串，下一頁回傳上一頁響應中的 `pagination.page_flag`，最長 64 字節 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/option-zero-dte-screener?option_market=US_SECURITY&page_size=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 末日期權標的列表；無數據時為空數組 |
| `items[].code` | string | 標的代碼，如 `US.SPY`、`US..SPX` |
| `items[].name` | string | 標的名稱 |
| `items[].price` | string | 標的最新價（十進制數字字符串） |
| `items[].change_rate` | number | 標的漲跌幅，百分數；無數據時省略 |
| `items[].market_cap` | number | 市值（按標的幣種計價，部分指數返回 `0`） |
| `items[].iv` | number | 隱含波動率（IV），百分數；無數據時省略 |
| `items[].iv_rank` | number | IV Rank，百分數；無數據時省略 |
| `items[].iv_percentile` | number | IV Percentile，百分數；無數據時省略 |
| `items[].hv` | number | 歷史波動率（HV），百分數；無數據時省略 |
| `items[].volume` | string | 期權總成交量（張，十進制數字字符串） |
| `items[].open_interest` | string | 期權總持倉量（張，十進制數字字符串） |
| `items[].last_trading_time` | integer | 最後交易時間戳，Unix 微秒 |
| `items[].strike_date_timestamp` | integer | 行權日時間戳，Unix 微秒；傳給末日期權合約查詢接口前須整除 `1000000` 轉為整數秒 |
| `items[].chain_info` | object | 期權鏈標識對象，傳給末日期權合約查詢接口時應原樣保留，請勿修改內部字段；無數據時為 `null` |
| `items[].chain_info.strike_date` | string | 到期日時間戳，Unix 秒級整數字符串（如 `"1795410000"`） |
| `items[].chain_info.product_code` | string | 期權鏈品種代碼，如 `SPY`、`SPXW` |
| `items[].chain_info.hp_multiplier` | string | 合約乘數（放大 `10^9` 倍的整數字符串，如 `"100000000000"` 表示 `100`） |
| `items[].chain_info.hp_contract_share_size` | string | 每張合約股數（放大 `10^9` 倍的整數字符串，如 `"100000000000"` 表示 `100`） |
| `items[].chain_info.expiration_type` | integer | 到期週期類型數值（`0`=月、`1`=周、`2`=月末、`3`=季、`11~15`=週一至週五到期） |
| `items[].chain_info.underlying_stock_id` | string | 標的證券數值 ID 字符串，如 `"202805"` |
| `update_timestamp` | integer | 列表更新時間戳，Unix 微秒 |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `completed` | boolean | 是否已到末頁；僅在為 `true` 時停止翻頁 |
| `page_flag` | string | 下一頁遊標；`completed` 為 `false` 時回傳為下一次請求的 `page_flag`，末頁為空串 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "chain_info": {
          "strike_date": "1795410000",
          "product_code": "SPY",
          "hp_multiplier": "100000000000",
          "hp_contract_share_size": "100000000000",
          "expiration_type": 1,
          "underlying_stock_id": "202805"
        },
        "change_rate": -3.64,
        "code": "US.SPY",
        "hv": 25.364,
        "iv": 35.313,
        "iv_percentile": 100,
        "iv_rank": 100,
        "last_trading_time": 1795468500000000,
        "market_cap": 727003849656.812,
        "name": "SPDR S&P 500 ETF",
        "open_interest": "19375951",
        "price": "689.81",
        "strike_date_timestamp": 1795410000000000,
        "volume": "18584258"
      }
    ],
    "update_timestamp": 1795411507000000
  },
  "pagination": {
    "page_flag": "2",
    "completed": false
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如 `option_market` 或 `page_size` 超出範圍 |
| -9 | permission_denied | 未登錄或未開通美股期權實時行情權限 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數等待後再請求 |

## 說明

聯動查詢合約列表時，請將本接口返回的 `strike_date_timestamp` 整除 `1000000` 轉為整數秒作為請求體的 `strike_date_timestamp`，並將 `chain_info` 對象原樣傳回，不要序列化成字符串或修改內部字段。
