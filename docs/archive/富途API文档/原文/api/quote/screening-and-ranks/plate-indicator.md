---
title: 板塊與指數成分股指標
sidebar_position: 6
---

# 板塊與指數成分股指標

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/plate-indicator`

按 K 線時間升序查詢板塊或指數的成分股歷史指標，包括成分股總數、漲跌家數、52 周新高/新低家數以及價格高於 MA200 的家數。需登錄且具備目標市場的實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 板塊或指數代碼，格式 `MARKET.CODE`，如 `US..SPX`，最長 32 字節；具體覆蓋以服務端為準 |
| `ktype` | integer | 查詢 | 否 | K 線週期，默認 `2`（日 K）：`1` 1分、`2` 日、`3` 周、`4` 月、`5` 年、`6` 5分、`7` 15分、`8` 30分、`9` 60分、`10` 3分、`11` 季、`14` 120分、`15` 240分、`26` 10分、`29` 180分 |
| `begin_time` | integer | 查詢 | 是 | 開始 Unix 微秒時間戳（含），範圍 `1~9007199254000000`，向上取整到整秒 |
| `end_time` | integer | 查詢 | 是 | 結束 Unix 微秒時間戳（含），範圍 `1~9007199254000000`，向下取整到整秒；取整後區間為空時返回 `-3` |
| `page_flag` | string | 查詢 | 否 | 分頁遊標（整秒 Unix 微秒字符串），首頁不傳；下一頁原樣傳回上一頁響應的 `page_flag`，保持查詢條件不變，最長 16 字節 |
| `page_size` | integer | 查詢 | 否 | 每頁最多返回的 K 點數量，範圍 1~1000，默認 100 |
| `fields` | string[] | 查詢 | 否 | 所需指標，同名多值傳入（如 `fields=rise_count&fields=fall_count`），最多 6 項，可選 `total_stock`、`rise_count`、`fall_count`、`new_high_52w`、`new_low_52w`、`stock_ma200`；不傳時查詢全部六項 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US..SPX/plate-indicator?begin_time=1793332800000000&end_time=1793854800000000&ktype=2&page_size=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。本接口採用 `code` / `message` 響應格式，`code=0` 表示成功。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `code` | string | 請求的板塊或指數代碼 |
| `items` | object[] | 指標列表，按 K 線時間升序排列；無數據時為空數組 |
| `items[].time` | integer | K 線時間，Unix 微秒時間戳 |
| `items[].time_zone` | integer | 相對 UTC 的小時偏移，如 `-4`、`-5` |
| `items[].total_stock` | string | 成分股總數（數字字符串）；不支持或缺失時省略，真實零值返回 `"0"` |
| `items[].rise_count` | string | 上漲成分股數（數字字符串）；不支持或缺失時省略，真實零值返回 `"0"` |
| `items[].fall_count` | string | 下跌成分股數（數字字符串）；不支持或缺失時省略，真實零值返回 `"0"` |
| `items[].new_high_52w` | string | 達到 52 周新高的成分股數（數字字符串）；不支持或缺失時省略，真實零值返回 `"0"` |
| `items[].new_low_52w` | string | 達到 52 周新低的成分股數（數字字符串）；不支持或缺失時省略，真實零值返回 `"0"` |
| `items[].stock_ma200` | string | 價格高於 MA200 的成分股數（數字字符串）；不支持或缺失時省略，真實零值返回 `"0"` |
| `completed` | boolean | 是否已返回全部分頁數據；為 `true` 時停止翻頁 |
| `page_flag` | string | 下一頁遊標（微秒精度遊標字符串）；`completed` 為 `true` 時為空串，否則原樣傳回 |

## 響應示例

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "code": "US..SPX",
    "completed": false,
    "items": [
      {
        "fall_count": "275",
        "new_high_52w": "0",
        "new_low_52w": "0",
        "rise_count": "228",
        "stock_ma200": "308",
        "time": 1793332800000000,
        "time_zone": -4,
        "total_stock": "503"
      },
      {
        "fall_count": "155",
        "new_high_52w": "0",
        "new_low_52w": "0",
        "rise_count": "347",
        "stock_ma200": "331",
        "time": 1793595600000000,
        "time_zone": -5,
        "total_stock": "503"
      }
    ],
    "page_flag": "1793682000000000"
  }
}
```

## 錯誤碼

| code | 說明 |
| --- | --- |
| -3 | 參數缺失、格式錯誤、`page_flag` 不在請求時間區間或非整秒遊標、或取整後時間區間為空 |
| -5 | 數據查詢或服務異常 |
| -7 | `symbol` 未匹配到已知板塊或指數 |
| -8 | 不支持的市場前綴、標的或 K 線週期 |
| -9 | 未登錄或缺少對應市場的實時行情權限 |
| -11 | 請求頻率超出限制 |

## 說明

- 查詢區間按閉區間處理，由於服務端秒級精度，實際生效區間為 `[ceil(begin_time / 1e6), floor(end_time / 1e6)]`。
- 失敗響應返回 `{code, message, trace_id}`，不含 `data`。
