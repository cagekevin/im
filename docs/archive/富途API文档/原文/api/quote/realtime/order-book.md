---
title: 買賣盤
sidebar_position: 3
---

# 買賣盤

<Badge type="info" text="POST" /> `/api/v1.0/quote/order-book`

查詢單個標的實時買賣多檔盤口快照（按價格聚合後的買賣掛單明細）。所需權限範圍：`quote:read`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `code` | string | 請求體 | 是 | 標的代碼，格式 `{market}.{code}`；數字貨幣綜合報價傳 `CC.{code}`（如 `CC.BTCUSD`），指定交易所傳 `CC.{EX}.{code}`（如 `CC.HSK.BTCUSD`）。每次僅支持單個標的 |
| `num` | integer | 請求體 | 否 | 返回買賣盤檔數上限，範圍 `1` 到 `60`。不傳時返回當前權限允許的最大檔數；超過權限上限時按權限上限截斷 |

## 請求示例

```bash
curl -s -X POST "https://webapi.futunn.com/api/v1.0/quote/order-book" \
  -H "Authorization: Bearer <AccessToken>" \
  -H "Content-Type: application/json" \
  -d '{"code":"HK.00700","num":10}'
```

## 響應字段

`data` 為數組（包含單個與請求 `code` 對應的盤口對象）；下表字段路徑均相對 `data`。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `[].code` | string | 標的代碼，格式 `{market}.{code}` |
| `[].name` | string | 標的英文名稱 |
| `[].sc_name` | string | 標的簡體中文名稱（無簡體名稱時可能與 `name` 相同） |
| `[].tc_name` | string | 標的繁體中文名稱（無繁體名稱時可能與 `name` 相同） |
| `[].books` | object[] | 盤口賬本列表；多數市場返回 1 個賬本，美股 LV3 權限同時持有多個交易所賬本時可能返回多個賬本（如 `NASDAQ` 與 `ARCA`） |
| `[].books[].exchange` | string | 盤口所屬交易所或數據源標識（如 `SEHK`、`HKFE`、`SSE`、`SZSE`、`SGX`、`JPX`、`US`、`UTP`、`NASDAQ`、`ARCA`、`CME`、`CBOT`、`COMEX`、`NYMEX`、`KR`、`BMS`、`CRYPTO`；部分市場無獨立標識時為 `""`） |
| `[].books[].bid_flag` | integer | 買盤有效標識；`0` 表示無買盤數據，非 `0`（通常為 `1`）表示買盤有效 |
| `[].books[].ask_flag` | integer | 賣盤有效標識；`0` 表示無賣盤數據，非 `0`（通常為 `1`）表示賣盤有效 |
| `[].books[].order_volume_precision` | integer | 掛單數量縮放精度指數 `n`；`bid_list` 與 `ask_list` 中的 `volume` 實際數量等於 `volume / 10^n`（股票等常規品種為 `0`，數字貨幣如 `CC.BTCUSD` 可能為 `9`） |
| `[].books[].exchange_data_time_ms` | integer | 交易所盤口數據時間戳（Unix 毫秒）；部分市場未返回時間時為 `0`，返回兜底空盤口時可能省略 |
| `[].books[].server_send_to_client_time_ms` | integer | 服務端發送盤口時間戳（Unix 毫秒）；返回兜底空盤口時可能省略 |
| `[].books[].difference` | number | 預留點差字段，當前支持市場通常返回 `0` 或省略。買賣雙方有掛單時，請按 `ask_list[0].price - bid_list[0].price` 計算買賣一檔價差 |
| `[].books[].bid_list` | object[] | 買盤掛單檔位列表，按價格從高到低排序；無買盤時為 `[]` |
| `[].books[].bid_list[].price` | number | 買入掛單價格（計價貨幣與標的交易市場一致） |
| `[].books[].bid_list[].volume` | integer | 該價格檔位買入掛單總數量，實際數量為 `volume / 10^order_volume_precision`（通常為股/份/張，數字貨幣按精度換算） |
| `[].books[].bid_list[].order_count` | integer | 該價格檔位買入委託筆數；不提供委託筆數或隊列數據的市場/權限下為 `0` |
| `[].books[].ask_list` | object[] | 賣盤掛單檔位列表，按價格從低到高排序；無賣盤時為 `[]` |
| `[].books[].ask_list[].price` | number | 賣出掛單價格（計價貨幣與標的交易市場一致） |
| `[].books[].ask_list[].volume` | integer | 該價格檔位賣出掛單總數量，實際數量為 `volume / 10^order_volume_precision`（通常為股/份/張，數字貨幣按精度換算） |
| `[].books[].ask_list[].order_count` | integer | 該價格檔位賣出委託筆數；不提供委託筆數或隊列數據的市場/權限下為 `0` |

## 響應示例

成功響應（為便於閱讀，`ask_list` 與 `bid_list` 僅保留前 3 檔）：

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": [
    {
      "code": "HK.00700",
      "name": "TENCENT",
      "sc_name": "腾讯控股",
      "tc_name": "騰訊控股",
      "books": [
        {
          "exchange": "SEHK",
          "bid_flag": 1,
          "ask_flag": 1,
          "order_volume_precision": 0,
          "exchange_data_time_ms": 1795406398000,
          "server_send_to_client_time_ms": 1795408168462,
          "difference": 0,
          "ask_list": [
            {
              "price": 337.8,
              "volume": 36400,
              "order_count": 38
            },
            {
              "price": 338,
              "volume": 42200,
              "order_count": 53
            },
            {
              "price": 338.2,
              "volume": 47900,
              "order_count": 34
            }
          ],
          "bid_list": [
            {
              "price": 337.6,
              "volume": 16300,
              "order_count": 36
            },
            {
              "price": 337.4,
              "volume": 23200,
              "order_count": 41
            },
            {
              "price": 337.2,
              "volume": 19400,
              "order_count": 28
            }
          ]
        }
      ]
    }
  ]
}
```

錯誤響應：

```json
{
  "ret_code": -9,
  "ret_msg": "permission denied",
  "error": {
    "code": "permission_denied",
    "message": "order book is not available for this market permission"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| `-3` | `invalid_parameter` | 參數錯誤，如缺少 `code`、格式不合法，或 `num` 超出 `1` 到 `60` 範圍 |
| `-5` | `internal_error` | 服務內部錯誤 |
| `-7` | `invalid_symbol` | 標的代碼無效或不存在 |
| `-8` | `unsupported` | 不支持的市場前綴或標的類型（如未支持的市場前綴、美股期貨期權） |
| `-9` | `permission_denied` | 無對應市場買賣盤權限（如未登錄、僅具備延時行情權限，或對應市場/品種不提供買賣盤） |
| `-11` | `rate_limited` | 請求頻率超過當前接口限流閾值 |
| `-13` | `quota_unavailable` | 額度或限頻服務暫不可用，請稍後重試 |

## 說明

- 各市場與權限等級通過本接口返回的最大買賣盤檔數如下（請求中的 `num` 會在以下上限基礎上繼續截斷）：

| 市場 / 品種 | HTTP 最大返回檔數 | 說明 |
| --- | --- | --- |
| 港股正股 / ETF / 窩輪 / 牛熊證 / 界內證 | LV2 與全檔位（SF）：`10` 檔 | LV1 及以下無買賣盤權限（返回 `-9`）；全檔位（40 檔）僅支持實時推送 |
| 港股期權 / 期貨 | LV1：`1` 檔；LV2：`10` 檔 | 延時權限無買賣盤（返回 `-9`） |
| 美股正股 / ETF / REIT / 窩輪 | LV1：`1` 檔（`US`）；LV2：`60` 檔（`UTP`）；LV3：單賬本最高 `60` 檔（`NASDAQ` / `ARCA`） | LV3 若未單獨授權 `NASDAQ` 或 `ARCA` 將回退至 `UTP` 60 檔 |
| 美股期權 | LV1：`1` 檔 | 延時權限無買賣盤（返回 `-9`） |
| 美股期貨（`CME` / `CBOT` / `COMEX` / `NYMEX`） | LV2：`10` 檔 | 其餘權限無買賣盤（返回 `-9`）；美股期貨期權暫不支持（返回 `-8`） |
| A 股（`SH` / `SZ` / `BJ`）正股 / ETF / REIT / 債券 | LV1：`5` 檔 | A 股指數無買賣盤（返回 `-9`） |
| 新加坡（`SG`）正股 / ETF / REIT | LV1：`3` 檔；LV2：`5` 檔（`SGX`） | 新加坡期貨無買賣盤（返回 `-9`） |
| 韓國（`KR`）正股 | LV1：`1` 檔；LV2：`5` 檔 | 延時權限無買賣盤（返回 `-9`） |
| 馬來西亞（`BMS`）正股 | LV1：`3` 檔；LV2：`5` 檔；LV3：`10` 檔 | `BMD`（馬來西亞期貨）無買賣盤（返回 `-9`） |
| 日本（`JP`）正股 / ETF | LV2：`10` 檔（`JPX`）；LV3：`40` 檔（`JPX`） | 日本 LV1 股票及日本期貨/期權無買賣盤（返回 `-9`） |
| 加拿大（`CA`）正股 / ETF | LV1：`1` 檔 | 延時權限無買賣盤（返回 `-9`） |
| 事件合約（`KS`） | LV1：`1` 檔 | 需事件合約實時行情權限 |
| 數字貨幣（`CC`） | `1` 檔（`CRYPTO`） | 40 檔經紀商盤口僅支持實時推送 |
| 澳股（`AU`）、外匯（`FX`）、全球指數（`GI`） | 無買賣盤 | 調用時返回 `-9`（`permission_denied`） |

- 計算數字貨幣等高精度標的掛單量時，請使用 `volume / (10 ** order_volume_precision)` 換算為實際數量。
