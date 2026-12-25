---
title: 股票基本信息
sidebar_position: 1
---

# 股票基本信息

<Badge type="tip" text="POST" /> `/api/v1.0/quote/stock-basicinfo`

批量獲取股票、ETF、指數、板塊、窩輪、期權、期貨、外匯及數字貨幣等標的的靜態基礎資料與停牌狀態，單次最多傳入 400 個標的代碼。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `code_list` | string[] | 請求體 | 是 | 標的代碼列表，格式 `MARKET.CODE`（數字貨幣綜合如 `CC.BTC`，指定交易所如 `CC.HSK.BTCUSD`），數量範圍 1~400 |

## 請求示例

```bash
curl -s -X POST "https://webapi.futunn.com/api/v1.0/quote/stock-basicinfo" \
  -H "Authorization: Bearer <AccessToken>" \
  -H "Content-Type: application/json" \
  -d '{"code_list":["HK.00700","HK.TCH261127C215000"]}'
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `basic_list` | object[] | 標的靜態基本信息列表 |
| `basic_list[].code` | string | 帶市場前綴的標的代碼，如 `HK.00700` |
| `basic_list[].name` | string | 標的英文名稱 |
| `basic_list[].sc_name` | string | 標的簡體中文名稱 |
| `basic_list[].tc_name` | string | 標的繁體中文名稱 |
| `basic_list[].lot_size` | integer | 每手股數（單位：股/張；期權為合約股數，期貨為合約乘數；無手數定義的品類如板塊、數字貨幣時為 `0`） |
| `basic_list[].stock_type` | string | 證券類型，如 `STOCK`、`ETF`、`IDX`、`PLATE`、`WARRANT`、`DRVT`、`FUTURE`、`BOND`、`FOREX`、`CRYPTO`，完整取值見[命名詞典](../naming-dictionary#stock-type) |
| `basic_list[].exchange` | string | 交易交易所代碼，如 `SEHK`、`US`、`SSE`、`SZSE`、`HKFE`、`NYMEX`、`CRYPTO` |
| `basic_list[].listing_date` | integer | 上市時間，Unix 毫秒時間戳；無上市時間（如指數、板塊、期權、期貨、數字貨幣）時為 `0` |
| `basic_list[].stock_id` | integer | 證券數值標識 |
| `basic_list[].suspension` | boolean | 是否停牌（僅表示 `state == "SUSPENDED"`；完整生命週期狀態見 `state`） |
| `basic_list[].state` | string | 證券生命週期狀態，如 `NORMAL`、`SUSPENDED`、`DELISTED`、`EXPIRED`，完整取值見[命名詞典](../naming-dictionary#state) |
| `basic_list[].contract_size` | integer | 期權合約股數（單位：股/張）；僅期權（`DRVT`）具有業務含義，非期權品類在無擴展資料時為 `null`（如正股），有擴展資料時為 `0`（如 ETF、指數、期貨） |
| `basic_list[].main_contract` | boolean | 是否為期貨主連合約；非期貨標的為 `false` |
| `basic_list[].stock_child_type` | string | 窩輪子類型，取值 `N/A`、`CALL`、`PUT`、`BULL`、`BEAR`、`INLINE`；非窩輪或未知時為 `N/A`，詳見[命名詞典](../naming-dictionary#stock-child-type) |
| `basic_list[].stock_owner` | string | 衍生品（窩輪、期權及部分期貨）對應的正股或標的代碼，如 `HK.00700`；非衍生品或無對應標的時為空串 `""` |

### 跳過標的（頂層 skipped）

當批量請求中部分代碼無法解析為已知證券時，無效項會從查詢中剔除並寫入頂層 `skipped` 數組；全部有效時省略該字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `code` | string | 被剔除的標的代碼 |
| `reason` | string | 剔除原因，此處為 `invalid_symbol`（標的不存在） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "basic_list": [
      {
        "code": "HK.00700",
        "contract_size": null,
        "exchange": "SEHK",
        "listing_date": 1087315200000,
        "lot_size": 100,
        "main_contract": false,
        "name": "TENCENT",
        "sc_name": "腾讯控股",
        "state": "NORMAL",
        "stock_child_type": "N/A",
        "stock_id": 54047868453564,
        "stock_owner": "",
        "stock_type": "STOCK",
        "suspension": false,
        "tc_name": "騰訊控股"
      },
      {
        "code": "HK.TCH261127C215000",
        "contract_size": 100,
        "exchange": "SEHK",
        "listing_date": 0,
        "lot_size": 100,
        "main_contract": false,
        "name": "TCH 261127 215.00 C",
        "sc_name": "腾讯 261127 215.00 购",
        "state": "NORMAL",
        "stock_child_type": "N/A",
        "stock_id": 81085110,
        "stock_owner": "HK.00700",
        "stock_type": "DRVT",
        "suspension": false,
        "tc_name": "騰訊 261127 215.00 購"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `code_list` 缺失、為空、超過 400 條或列表項類型非字符串 |
| -5 | backend_biz_error / internal_error | 服務端異常或請求超時 |
| -7 | invalid_symbol | `code_list` 中全部標的均無法解析為已知證券 |
| -8 | unsupported | `code_list` 中全部代碼均為未註冊的市場前綴 |
| -11 | rate_limited | 請求超過限頻策略 |
