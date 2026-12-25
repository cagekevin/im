---
title: 板塊成分股
sidebar_position: 5
---

# 板塊成分股

<Badge type="info" text="GET" /> `/api/v1.0/quote/plate-stock`

獲取指定板塊內的成分股靜態資料列表，支持多字段排序、ETF 槓桿篩選及遊標分頁。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `plate_code` | string | 查詢 | 是 | 板塊代碼，格式 `MARKET.CODE`，如 `HK.LIST1065`，最長 32 字節 |
| `sort_field` | string | 查詢 | 否 | 排序字段，默認 `NONE`（不排序）；完整枚舉見[命名詞典](../naming-dictionary#sort-field) |
| `ascend` | boolean | 查詢 | 否 | 是否升序排序，`true` 為升序（默認），`false` 為降序 |
| `price_type` | string | 查詢 | 否 | 價格類排序字段的取值口徑：`NORMAL`（常規時段，默認）、`BEFORE`（盤前）、`AFTER`（盤後）、`OVERNIGHT`（夜盤） |
| `leverage_direction` | integer | 查詢 | 否 | ETF 槓桿方向篩選（僅對 ETF 板塊有效）：`0` 全部（默認）、`1` 做多、`2` 做空 |
| `leverage_multiple` | integer | 查詢 | 否 | ETF 槓桿倍數篩選（僅對 ETF 板塊有效），數值放大 `10^3` 倍，如 `2000` 表示 2 倍、`1500` 表示 1.5 倍、`0` 表示全部（默認），須為非負整數 |
| `next_key` | string | 查詢 | 否 | 翻頁遊標，首頁留空；下一頁回傳上一頁 `pagination.next_key`，直至 `pagination.has_more` 為 `false`，最長 1000 字節 |
| `limit` | integer | 查詢 | 否 | 每頁返回條數，默認 200，最大 1000 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/plate-stock?plate_code=HK.LIST1065&limit=5" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `stock_list` | object[] | 板塊成分股列表；合法板塊無成分股時為空數組 |
| `stock_list[].code` | string | 股票代碼（含市場前綴），如 `HK.01519` |
| `stock_list[].lot_size` | integer | 每手股數（期權為合約股數，期貨為合約乘數） |
| `stock_list[].stock_name` | string | 英文名稱 |
| `stock_list[].sc_name` | string | 簡體中文名稱 |
| `stock_list[].tc_name` | string | 繁體中文名稱 |
| `stock_list[].stock_type` | string | 證券類型，如 `STOCK`、`ETF`、`WARRANT`、`FUTURE`、`DRVT` |
| `stock_list[].list_time` | integer | 上市時間，Unix 毫秒時間戳；缺失時為 0 |
| `stock_list[].stock_id` | integer | 證券數值標識 ID |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `total` | integer | 板塊內符合條件的成分股總數 |
| `has_more` | boolean | 是否還有下一頁 |
| `next_key` | string | 下一頁遊標，原樣回傳給 `next_key` 參數；末頁為 `"-1"` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "stock_list": [
      {
        "code": "HK.01519",
        "list_time": 1698336000000,
        "lot_size": 200,
        "sc_name": "极兔速递-W",
        "stock_id": 84374632531439,
        "stock_name": "J&T EXPRESS-W",
        "stock_type": "STOCK",
        "tc_name": "極兔速遞-W"
      },
      {
        "code": "HK.00544",
        "list_time": 973785600000,
        "lot_size": 5000,
        "sc_name": "大同集团",
        "stock_id": 48404281426464,
        "stock_name": "DAIDO GROUP",
        "stock_type": "STOCK",
        "tc_name": "大同集團"
      }
    ]
  },
  "pagination": {
    "has_more": true,
    "next_key": "5",
    "total": 19
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `plate_code` 缺失或格式錯誤，或排序、篩選、分頁參數超出允許範圍 |
| -5 | backend_biz_error / internal_error | 數據查詢或服務異常 |
| -7 | invalid_symbol | `plate_code` 未匹配到有效板塊 |
| -8 | unsupported | `plate_code` 所屬市場前綴不支持 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- `leverage_direction` 與 `leverage_multiple` 僅對 ETF 板塊生效，非 ETF 板塊傳入時會被忽略。
- `price_type` 僅影響價格類排序字段的取值口徑。
- 獲取板塊列表請使用 [板塊列表](./plate-list)。
