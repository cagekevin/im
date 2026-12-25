---
title: "期貨 CFTC 持倉分析"
sidebar_position: 11
---

# 期貨 CFTC 持倉分析

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/future/position-analysis`

獲取美國期貨品種的 CFTC 持倉分析報告，按報告日倒序分頁返回。不同 `report_type` 返回對應的持倉明細字段，持倉量單位為張（合約數）。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 期貨代碼，格式 `MARKET.CODE`，如 `US.CLmain`、`US.GCmain` |
| `report_type` | string | 查詢 | 否 | CFTC 持倉報告類別，默認 `TOTAL`。可選值見下方說明 |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，範圍 1~100，默認 20 |
| `page_flag` | string | 查詢 | 否 | 分頁起始下標遊標。首頁不傳，後續頁傳入上一頁響應 `pagination.page_flag` |

**`report_type` 取值**

| 取值 | 說明 |
| --- | --- |
| `TOTAL` | 可報告頭寸合計（默認） |
| `PRODUCER` | 生產商或貿易商（商品期貨） |
| `SWAP` | 互換交易商（商品期貨） |
| `M_MONEY` | 管理基金（商品期貨） |
| `OTHER` | 其他可報告頭寸 |
| `NON_REPORT` | 不可報告頭寸 |
| `TOTAL_POSITION` | 總未平倉合約及周變化 |
| `DEALER` | 交易商或中介（金融期貨） |
| `ASSET_MGR` | 資管機構（金融期貨） |
| `LEV_MONEY` | 槓桿基金（金融期貨） |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.CLmain/future/position-analysis?report_type=TOTAL&page_size=5" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `total` | integer | 符合條件的總記錄數 |
| `items` | object[] | CFTC 持倉報告列表，按報告日倒序排列；無數據時為空數組 |
| `items[].report_time` | integer | 報告日期，Unix 秒（東八區 00:00:00 對齊） |
| `items[].variety` | string | 期貨品種名稱（僅部分品種或報告返回，缺失時省略） |
| `items[].long` | integer | 多頭持倉量（張）；`report_type=TOTAL_POSITION` 時省略 |
| `items[].short` | integer | 空頭持倉量（張）；`report_type=TOTAL_POSITION` 時省略 |
| `items[].spread` | integer | 套利持倉量（張）；僅 `SWAP`、`M_MONEY`、`OTHER`、`DEALER`、`ASSET_MGR`、`LEV_MONEY` 返回，其餘省略 |
| `items[].net` | integer | 多空淨持倉量（張，多頭減空頭）；`report_type=TOTAL_POSITION` 時省略 |
| `items[].net_change_weekly` | integer | 淨持倉較上週變化量（張）；`report_type=TOTAL_POSITION` 時省略 |
| `items[].open_interest` | integer | 未平倉總合約量（張）；僅 `report_type=TOTAL_POSITION` 時返回 |
| `items[].open_interest_change_weekly` | integer | 未平倉合約量較上週變化量（張）；僅 `report_type=TOTAL_POSITION` 時返回 |
| `items[].open_interest_change_rate_weekly` | string | 未平倉合約量周變化率百分數，十進制數字字符串（如 `"-2.4868146"` 表示 -2.49%）；僅 `report_type=TOTAL_POSITION` 時返回 |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `completed` | boolean | 是否已到末頁 |
| `page_flag` | string | 下一頁起始下標遊標；`completed` 為 `true` 時為空字符串 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "total": 460,
    "items": [
      {
        "report_time": 1794844800,
        "long": 1789793,
        "short": 1810179,
        "net": -20386,
        "net_change_weekly": 6645
      },
      {
        "report_time": 1794240000,
        "long": 1837172,
        "short": 1864203,
        "net": -27031,
        "net_change_weekly": 3957
      }
    ]
  },
  "pagination": {
    "completed": false,
    "page_flag": "5"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數格式、`report_type` 枚舉值不合法，或 `page_size` 超出 1~100 |
| -5 | backend_biz_error / internal_error | 數據查詢失敗或 `page_flag` 非法導致處理異常 |
| -7 | invalid_symbol | `symbol` 對應的標的不存在 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 商品期貨（能源、金屬、農產品等）適用 `PRODUCER`、`SWAP`、`M_MONEY` 等分解類別，金融期貨（股指、外匯、利率等）適用 `DEALER`、`ASSET_MGR`、`LEV_MONEY` 等分類；查詢不匹配的分類或非 CFTC 覆蓋品種（如港股期貨、非期貨標的）時返回 `total=0` 及空列表 `items: []`。
- `open_interest_change_rate_weekly` 為百分數口徑（如 `"-2.4868146"` 即 `-2.4868146%`）。
