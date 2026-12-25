---
title: "期貨相關性"
sidebar_position: 10
---

# 期貨相關性

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/future/correlation`

獲取主期貨與最多 4 個相關期貨的相關係數時間序列。相關係數取值範圍為 `[-1, 1]`，按時間倒序分頁返回。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 期貨代碼，格式 `MARKET.CODE`，如 `US.CLmain`（傳具體月份合約時按所屬品種主連查詢） |
| `related_codes` | string | 查詢 | 是 | 相關期貨代碼列表，英文逗號分隔，最多 4 個，如 `US.GCmain,US.ESmain` |
| `cycle` | string | 查詢 | 否 | 相關性統計窗口，默認 `THREE_MONTH`。可選 `THREE_MONTH`（三個月）、`SIX_MONTH`（六個月）、`ONE_YEAR`（一年）、`THREE_YEAR`（三年） |
| `range` | string | 查詢 | 否 | 返回時間範圍，默認 `ONE_YEAR`。可選 `ONE_DAY`（近一天）、`THREE_MONTH`（三個月）、`SIX_MONTH`（六個月）、`ONE_YEAR`（一年）、`THREE_YEAR`（三年） |
| `page_size` | integer | 查詢 | 否 | 每條相關序列本次新增返回的點數，範圍 1~200，默認 30 |
| `page_flag` | string | 查詢 | 否 | 分頁起始下標遊標。首頁不傳，後續頁傳入上一頁響應 `pagination.page_flag` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.CLmain/future/correlation?related_codes=US.GCmain,US.ESmain&cycle=THREE_MONTH&range=ONE_YEAR&page_size=30" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `total` | integer | 從當前起始偏移起算的總點數；超出時間範圍或無數據時為 0 |
| `items` | object[] | 按相關期貨分組的相關係數序列列表；無數據時為空數組 |
| `items[].code` | string | 主期貨代碼（已歸一化為主連合約，如 `US.CLmain`） |
| `items[].related_code` | string | 相關期貨代碼 |
| `items[].points` | object[] | 相關係數時間序列，按時間倒序排列 |
| `items[].points[].timestamp` | integer | 時點時間戳，Unix 秒（東八區 00:00:00 對齊） |
| `items[].points[].correlation` | string | 皮爾遜相關係數，取值範圍 `[-1, 1]`，十進制數字字符串（最多 9 位小數）；佔位或無數據點時省略 |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `completed` | boolean | 是否已覆蓋請求時間範圍內全部點 |
| `page_flag` | string | 下一頁起始下標遊標；`completed` 為 `true` 時為空字符串 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "total": 1438,
    "items": [
      {
        "code": "US.CLmain",
        "related_code": "US.GCmain",
        "points": [
          {
            "timestamp": 1795363200,
            "correlation": "-0.329047308"
          },
          {
            "timestamp": 1795104000,
            "correlation": "-0.330118856"
          }
        ]
      }
    ]
  },
  "pagination": {
    "completed": false,
    "page_flag": "30"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失，或 `symbol` / `related_codes` 格式不合法、`related_codes` 超過 4 個、`cycle` / `range` 不在枚舉內、`page_size` 超出 1~200 |
| -5 | backend_biz_error / internal_error | 數據查詢失敗或 `page_flag` 非法導致處理異常 |
| -7 | invalid_symbol | `symbol` 或 `related_codes` 中的標的代碼不存在 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 傳入 `page_flag` 向後翻頁時，各序列 `points` 頭部會包含前 N 個僅含 `timestamp`（省略 `correlation`）的佔位點，隨後附帶本次請求的新點。
- 若 `symbol` 為非期貨標的，`items` 返回空數組；若 `related_codes` 中包含非期貨標的，對應分組的 `points` 為空數組。
