---
title: "成交量價格分佈"
sidebar_position: 19
---

# 成交量價格分佈

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/volume-profile`

按價格區間查詢指定標的和時間範圍的成交量價格分佈（Volume Profile），返回最大成交量價位（POC）、價值區域邊界（VAH、VAL）及各價格層的漲跌成交量。需登錄且具備對應市場實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `HK.00700`、`US.AAPL`（最長 160 字節） |
| `begin_time` | integer | 查詢 | 是 | 區間起始時間，Unix 秒整數（範圍 `1` 到 `253402300799`）；按所選 K 線週期圓整，實際覆蓋範圍以 `effective_begin_time` 為準 |
| `end_time` | integer | 查詢 | 是 | 區間結束時間，Unix 秒整數（範圍 `1` 到 `253402300799`），不得早於 `begin_time`，不接受 `-1`；按所選 K 線週期圓整，實際覆蓋範圍以 `effective_end_time` 為準 |
| `ktype` | integer | 查詢 | 否 | K 線週期（同時作為 VP 週期與展示週期），默認 `2`；取值同[當前 K 線](../realtime/cur-kline)：`1`=1分、`2`=日、`3`=周、`4`=月、`5`=年、`6`=5分、`7`=15分、`8`=30分、`9`=60分、`10`=3分、`11`=季、`14`=120分、`15`=240分、`26`=10分、`29`=180分 |
| `autype` | integer | 查詢 | 否 | 復權方式，默認 `1`：`0`=不復權、`1`=前復權（不含股息）、`2`=後復權（不含股息）、`3`=前復權（含股息）、`4`=後復權（含股息） |
| `layout_mode` | string | 查詢 | 否 | 分層模式，默認 `ROWS`：`ROWS` 按期望價格層數分層，`TICKS_PER_ROW` 按每層最小價差數量分層 |
| `layout_count` | integer | 查詢 | 否 | 期望層數或每層 tick 數（取決於 `layout_mode`），範圍 1~1000，默認 `100` |
| `va_percent` | integer | 查詢 | 否 | 價值區域佔總成交量的目標百分比，範圍 1~100，默認 `70`（表示 `70%`） |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.AAPL/volume-profile?begin_time=1793332800&end_time=1793854800&ktype=2&autype=3&layout_count=20" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

成功時 `code=0`、`message="success"`，結果位於 `data`；失敗時返回負數 `code`、`message` 與 `trace_id`。以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `code` | string | 標的代碼 |
| `response_type` | string | 響應類型，取值 `FULL`、`UPDATE`、`UNKNOWN`；本接口固定請求全量快照（通常為 `FULL`） |
| `compute_status` | integer | 計算狀態位掩碼：`1`=無法計算（含無數據）、`2`=完整、`4`=僅覆蓋最新部分、`8`=價格層合併（可與 `2` 或 `4` 組合，如 `10 = 2 \| 8`） |
| `calc_kline_type` | object | 實際參與計算的細 K 線週期；無法計算（`compute_status=1`）時為 `null` |
| `calc_kline_type.base_type` | integer | 基礎週期單位：`1`=秒、`2`=分、`3`=日、`4`=周、`5`=月、`6`=季、`7`=年 |
| `calc_kline_type.custom_number` | integer | 基礎週期數量 |
| `items` | object[] | 按區間起點升序排列的成交量分佈列表；無數據時為空數組 |
| `items[].effective_begin_time` | integer | 實際覆蓋的起始 K 點時間，Unix 秒時間戳 |
| `items[].effective_end_time` | integer | 實際覆蓋的結束 K 點時間，Unix 秒時間戳 |
| `items[].poc_price` | number | 最大成交量價格層（POC）的中點價格 |
| `items[].vah_price` | number | 價值區域最高層的價格上邊界（VAH） |
| `items[].val_price` | number | 價值區域最低層的價格下邊界（VAL） |
| `items[].rows` | object[] | 各價格層的估算漲跌成交量列表；無數據時為空數組 |
| `items[].rows[].low_price` | number | 該價格層的價格下邊界 |
| `items[].rows[].high_price` | number | 該價格層的價格上邊界 |
| `items[].rows[].up_volume` | string | 上漲 K 線（`close >= open`）分攤的估算成交量，原始數量十進制字符串（未縮放） |
| `items[].rows[].down_volume` | string | 下跌 K 線（`close < open`）分攤的估算成交量，原始數量十進制字符串（未縮放） |

## 響應示例

以下示例返回截取前兩層價格區間的分佈結果：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "calc_kline_type": {
      "base_type": 2,
      "custom_number": 1
    },
    "code": "US.AAPL",
    "compute_status": 2,
    "items": [
      {
        "effective_begin_time": 1793332800,
        "effective_end_time": 1793854800,
        "poc_price": 343.858003933,
        "rows": [
          {
            "down_volume": "313339.9092150731",
            "high_price": 326.585003933,
            "low_price": 325.083003933,
            "up_volume": "937546.0066791779"
          },
          {
            "down_volume": "1211348.3792388844",
            "high_price": 328.087003933,
            "low_price": 326.585003933,
            "up_volume": "2250629.526155853"
          }
        ],
        "vah_price": 353.621003933,
        "val_price": 338.601003933
      }
    ],
    "response_type": "FULL"
  }
}
```

## 錯誤碼

| code | 說明 |
| --- | --- |
| -3 | 參數缺失或不合法，例如 `symbol` 格式錯誤、`begin_time` 或 `end_time` 超出範圍、`begin_time > end_time`、`ktype`/`autype`/`layout_mode`/`layout_count`/`va_percent` 非法，或價格分層過多 |
| -5 | 數據服務調用異常或超時 |
| -7 | `symbol` 不存在 |
| -8 | 不支持的市場前綴、標的品類或 K 線週期組合 |
| -9 | 未登錄、缺少對應市場實時行情權限，或訪問策略拒絕 |
| -11 | 請求頻率超出限制；若返回 `Retry-After`，按其秒數退避 |
| -13 | 限頻服務暫不可用 |

## 說明

- 本接口僅計算常規交易時段，並將每根細週期 K 線的成交量均勻分攤到其高低價區間；`close >= open` 計入 `up_volume`，否則計入 `down_volume`，屬於 K 線估算結果而非逐筆主動買賣量。
- 細週期 K 線默認最多參與計算 10,000 根；超出時僅計算最新部分並設置 `compute_status` 位掩碼 `4`。`ROWS` 模式以 `layout_count` 為目標層數，實際層數可能略微不同；當價格層過多時可能觸發自動合併（`compute_status` 包含位 `8`，如 `10 = 2 | 8`）或返回 `-3`。
- 對於無成交量品類（如指數 `HK.800000`、外匯 `FX.USDCNH`）或所選區間無數據時，接口可能返回 `code=0`、`compute_status=1`、`calc_kline_type=null`、`items=[]`。
