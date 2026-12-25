---
title: 板塊漲跌分佈
sidebar_position: 18
---

# 板塊漲跌分佈

<Badge type="info" text="GET" /> `/api/v1.0/quote/heatmap/rise-fall-distribution`

獲取指定板塊或全市場的個股漲跌區間分佈。傳入 `plate_code` 按指定板塊統計；僅傳 `market` 時按該市場的全市場板塊統計。需登錄且具備目標市場的實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `market` | string | 查詢 | 否 | 市場代碼：`HK`、`US`、`SH`、`SZ`、`SG`、`JP`、`AU`、`CA`、`MY`；與 `plate_code` 至少傳一個，同時傳入時優先使用 `plate_code` |
| `plate_code` | string | 查詢 | 否 | 板塊代碼，如 `HK.BK1001`、`US.BKXINDUSTRY`，最長 64 字節；與 `market` 至少傳一個 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/heatmap/rise-fall-distribution?market=HK" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `plate` | string | 實際統計所用板塊代碼，如 `HK.LIST1910` |
| `ranges` | object[] | 漲跌分佈區間列表 |
| `ranges[].type` | string | 區間類型，取值見下方說明 |
| `ranges[].left_border` | number | 區間左邊界（百分數，如 `-7` 表示 `-7%`） |
| `ranges[].right_border` | number | 區間右邊界（百分數，如 `-5` 表示 `-5%`） |
| `ranges[].stock_count` | integer | 落入該區間的股票數量 |

**`type` 取值**

| 取值 | 說明 |
| --- | --- |
| `RISE_LIMIT` | 漲停 |
| `POSITIVE_INFINITY` | 正無窮區間（高於最大正向閾值） |
| `NORMAL_RANGE` | 普通漲跌幅區間 |
| `NEGATIVE_INFINITY` | 負無窮區間（低於最小負向閾值） |
| `FALL_LIMIT` | 跌停 |
| `UNKNOWN` | 未知類型 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "plate": "HK.LIST1910",
    "ranges": [
      {
        "type": "NEGATIVE_INFINITY",
        "left_border": 0,
        "right_border": -7,
        "stock_count": 111
      },
      {
        "type": "NORMAL_RANGE",
        "left_border": -7,
        "right_border": -5,
        "stock_count": 105
      },
      {
        "type": "NORMAL_RANGE",
        "left_border": -5,
        "right_border": -3,
        "stock_count": 213
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `market` 與 `plate_code` 均未傳、`market` 不在允許範圍內或 `plate_code` 格式不合法 |
| -5 | backend_biz_error / internal_error | 數據查詢或處理異常 |
| -7 | invalid_symbol | `plate_code` 未匹配到已知板塊 |
| -8 | unsupported | `plate_code` 所屬市場不支持 |
| -9 | permission_denied | 未登錄或缺少對應市場的實時行情權限 |
| -10 | no_data | 目標板塊或市場暫無漲跌分佈數據 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- `SH` 與 `SZ` 共用 A 股全市場板塊統計；`MY` 對應馬來西亞股票全市場板塊。
- 板塊熱力圖排行請使用 [板塊熱力圖](./heatmap)。
