---
title: K 線形態選股
sidebar_position: 30
---

# K 線形態選股

<Badge type="info" text="GET" /> `/api/v1.0/quote/kline-shape/stocks`

按指定 K 線形態、K 線週期與市場篩選當前符合該形態的股票列表，支持多字段排序與遊標分頁。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `shape_type` | integer | 查詢 | 是 | 形態類型 ID，詳見下方 `shape_type` 取值 |
| `market` | string | 查詢 | 否 | 市場過濾，默認 `US`，詳見下方 `market` 取值 |
| `ktype` | integer | 查詢 | 否 | K 線週期，默認 `2`（日 K），可選 `2`（日 K）、`9`（60 分鐘 K） |
| `sort_field` | string | 查詢 | 否 | 排序字段，默認 `SELECTED_TIME`，詳見下方 `sort_field` 取值 |
| `sort_dir` | string | 查詢 | 否 | 排序方向，默認 `DESCENDING`（降序），可選 `DESCENDING`（降序）、`ASCENDING`（升序） |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 `20`，範圍 1~100 |
| `page_flag` | string | 查詢 | 否 | 分頁遊標，首頁不傳或傳空串，下一頁回傳頂層 `pagination.page_flag`；最長 20 字符 |

**`shape_type` 取值**

| 取值 | 枚舉名稱 | 方向 | 取值 | 枚舉名稱 | 方向 |
| --- | --- | --- | --- | --- | --- |
| `1` | `DOUBLE_BOTTOMS` | 看漲（W 型底） | `1001` | `DOUBLE_PEAKS` | 看跌（M 型頂） |
| `2` | `TRIPLE_BOTTOMS` | 看漲（三重底） | `1002` | `TRIPLE_PEAKS` | 看跌（三重頂） |
| `3` | `HEAD_SHOULDERS_BOTTOM` | 看漲（頭肩底） | `1003` | `HEAD_SHOULDERS_PEAK` | 看跌（頭肩頂） |
| `4` | `CUP_BOTTOM` | 看漲（圓弧底） | `1004` | `CUP_PEAK` | 看跌（圓弧頂） |
| `5` | `TRUMPET_BOTTOM` | 看漲（喇叭底） | `1005` | `TRUMPET_PEAK` | 看跌（喇叭頂） |
| `6` | `FLAG_UP` | 看漲（看漲旗形） | `1006` | `FLAG_DOWN` | 看跌（看跌旗形） |
| `7` | `SYMMETRY_TRIANGLE_UP` | 看漲（看漲對稱三角形） | `1007` | `SYMMETRY_TRIANGLE_DOWN` | 看跌（看跌對稱三角形） |
| `8` | `SUSTAINABLE_RHOMBUS_UP` | 看漲（看漲持續菱形） | `1008` | `SUSTAINABLE_RHOMBUS_DOWN` | 看跌（看跌持續菱形） |
| `9` | `WEDGE_UP` | 看漲（看漲持續楔形） | `1009` | `WEDGE_DOWN` | 看跌（看跌持續楔形） |
| `10` | `SUSTAINABLE_TRIANGLE_UP` | 看漲（看漲持續三角形） | `1010` | `SUSTAINABLE_TRIANGLE_DOWN` | 看跌（看跌持續三角形） |

**`market` 取值**

| 取值 | 說明 | 取值 | 說明 |
| --- | --- | --- | --- |
| `ALL` | 全部支持市場 | `SG` | 新加坡 |
| `US` | 美股（默認） | `AU` | 澳大利亞 |
| `HK` | 港股 | `CA` | 加拿大 |
| `CN` | A 股 | `MY` | 馬來西亞 |
| `JP` | 日股 | `KR` | 韓國 |
| `CRYPTO` | 加密貨幣 | — | — |

**`sort_field` 取值**

| 取值 | 說明 |
| --- | --- |
| `SELECTED_TIME` | 按形態入選時間排序（默認） |
| `CODE` | 按標的代碼排序 |
| `PRICE` | 按最新價排序 |
| `CHANGE_RATE` | 按漲跌幅排序 |
| `SELECTED_CHANGE_RATE` | 按入選以來漲跌幅排序 |
| `MARKET_CAP` | 按總市值排序 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/kline-shape/stocks?shape_type=1&market=US&ktype=2&page_size=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 符合指定形態的標的列表；無匹配結果時為空數組 |
| `items[].code` | string | 標的代碼，格式 `MARKET.CODE`，如 `US.INQQ` |
| `items[].name` | string | 標的名稱 |
| `items[].price` | number | 最新價 |
| `items[].pre_close` | number | 昨收價 |
| `items[].selected_time` | integer | 形態入選時間，Unix 毫秒時間戳 |
| `items[].selected_price` | number | 入選時價格 |
| `items[].total_market_cap` | string | 總市值，以標的市場貨幣計價的十進制數字字符串；不適用或無數據時為 `"0"` |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `total` | integer | 符合該形態的標的總數 |
| `completed` | boolean | 是否已到末頁，`true` 表示無下一頁 |
| `page_flag` | string | 下一頁遊標；末頁時為空串 `""` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "code": "US.INQQ",
        "name": "INDIA INTERNET & ECOMMERCE ETF",
        "price": 14.0452,
        "pre_close": 13.8449,
        "selected_time": 1795150800000,
        "selected_price": 14.0452,
        "total_market_cap": "39609051.107"
      },
      {
        "code": "US.DGIN",
        "name": "VANECK DIGITAL INDIA ETF",
        "price": 37.3589,
        "pre_close": 36.8781,
        "selected_time": 1794459600000,
        "selected_price": 37.0407,
        "total_market_cap": "12141642.5"
      }
    ]
  },
  "pagination": {
    "total": 3,
    "completed": false,
    "page_flag": "2"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 必填參數 `shape_type` 缺失，或參數類型、範圍、枚舉值不合法 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |
