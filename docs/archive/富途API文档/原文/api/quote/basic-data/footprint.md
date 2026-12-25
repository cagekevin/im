---
title: "K 線足跡圖"
sidebar_position: 20
---

# K 線足跡圖

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/footprint`

按時間倒序（從新到舊）查詢常規交易時段內每根展示 K 線的成交量價格分佈，返回 POC、VAH、VAL 與各價格層估算漲跌成交量。需登錄且具備對應市場實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `HK.00700`、`US.AAPL`（最長 160 字節） |
| `begin_time` | integer | 查詢 | 是 | 起始 K 點的 Unix 秒時間戳（整數，範圍 `1` 到 `253402300799`），須為所選週期的實際 K 線時間 |
| `end_time` | integer | 查詢 | 是 | 結束 K 點的 Unix 秒時間戳（整數，範圍 `1` 到 `253402300799`），不得早於 `begin_time`，不接受 `-1`；須為所選週期的實際 K 線秒時間或上一頁的 `next_end_time` |
| `ktype` | integer | 查詢 | 否 | K 線週期，默認 `2`；取值同[當前 K 線](../realtime/cur-kline)：`1`=1分、`2`=日、`3`=周、`4`=月、`5`=年、`6`=5分、`7`=15分、`8`=30分、`9`=60分、`10`=3分、`11`=季、`14`=120分、`15`=240分、`26`=10分、`29`=180分 |
| `autype` | integer | 查詢 | 否 | 復權方式，默認 `3`：`0`=不復權、`3`=前復權（含股息）；其餘取值不支持 |
| `ticks_per_row` | integer | 查詢 | 否 | 每層最小價差（tick）數，範圍 1~1000，默認 `10`；總價格層數超過 20,000 時需增大此值或減小 `num` |
| `va_percent` | integer | 查詢 | 否 | 價值區域佔總成交量的目標百分比，範圍 1~100，默認 `70`（表示 `70%`） |
| `num` | integer | 查詢 | 否 | 本頁最多返回的展示 K 線數量，範圍 1~1000，默認 `10` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.AAPL/footprint?begin_time=1793332800&end_time=1793854800&ktype=2&autype=3&num=1&ticks_per_row=1000" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

成功時 `code=0`、`message="success"`，結果位於 `data`；失敗時返回負數 `code`、`message` 與 `trace_id`。以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `code` | string | 標的代碼 |
| `compute_status` | integer | 足跡圖狀態（獨立於成交量價格分佈位掩碼）：`0`=無異常標誌、`1`=不支持或無可用數據 |
| `calc_kline_type` | object | 實際參與計算的細 K 線週期；無可計算數據時可能為 `null` |
| `calc_kline_type.base_type` | integer | 基礎週期單位：`1`=秒、`2`=分、`3`=日、`4`=周、`5`=月、`6`=季、`7`=年 |
| `calc_kline_type.custom_number` | integer | 基礎週期數量 |
| `items` | object[] | 按 K 點時間降序排列的價格分佈列表；無數據時為空數組 |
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
| `has_more` | boolean | 是否還有更早的展示 K 線數據 |
| `next_end_time` | integer | 下一頁請求的 `end_time`，Unix 秒時間戳；末頁（`has_more=false`）時為 `0`，翻頁時請原樣回傳，不要自行減 `1` |

## 響應示例

以下示例返回單根日 K 線及其兩個價格層（`has_more=true` 時將 `next_end_time=1793768400` 傳給下一頁的 `end_time`）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "calc_kline_type": {
      "base_type": 2,
      "custom_number": 15
    },
    "code": "US.AAPL",
    "compute_status": 0,
    "has_more": true,
    "items": [
      {
        "effective_begin_time": 1793854800,
        "effective_end_time": 1793854800,
        "poc_price": 345,
        "rows": [
          {
            "down_volume": "32192244.649822183",
            "high_price": 350,
            "low_price": 340,
            "up_volume": "13142423.596479956"
          },
          {
            "down_volume": "7687682.287511809",
            "high_price": 360,
            "low_price": 350,
            "up_volume": "4805852.106765043"
          }
        ],
        "vah_price": 350,
        "val_price": 340
      }
    ],
    "next_end_time": 1793768400
  }
}
```

## 錯誤碼

| code | 說明 |
| --- | --- |
| -3 | 參數缺失或不合法，例如 `symbol` 格式錯誤、`begin_time` 或 `end_time` 超出範圍、`begin_time > end_time`、`ktype`/`autype`/`ticks_per_row`/`va_percent`/`num` 非法，或總價格層過多 |
| -5 | 數據服務調用異常或超時 |
| -7 | `symbol` 不存在 |
| -8 | 不支持的市場前綴、標的品類或 K 線週期組合 |
| -9 | 未登錄、缺少對應市場實時行情權限，或訪問策略拒絕 |
| -11 | 請求頻率超出限制；若返回 `Retry-After`，按其秒數退避 |
| -13 | 限頻服務暫不可用 |

## 說明

- 本接口僅查詢常規交易時段與完整快照，分層固定採用每層 tick 數（`ticks_per_row`）。漲跌成交量由細週期 K 線按高低價區間均勻分攤並按 `close >= open` 估算，並非逐筆主動買賣量。
- `begin_time` 與 `end_time` 必須為所選週期的實際 K 線 Unix 秒時間戳（若使用[當前 K 線](../realtime/cur-kline)的 `time_key` 毫秒值，需先除以 `1000`）。分頁時保持其他參數不變，當 `data.has_more=true` 時將 `data.next_end_time` 原樣傳回 `end_time`，`has_more=false` 時結束（此時 `next_end_time=0`）。
- 不支持期權、事件合約、指數、板塊和外匯；債券、窩輪和數字貨幣不支持 `ktype=1`（1 分鐘 K 線）。
