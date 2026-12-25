---
title: 期權到期日
sidebar_position: 2
---

# 期權到期日

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/option-expiration`

獲取指定標的的期權到期日、距到期日天數、到期週期和期權鏈規格。支持 HK / US / JP 正股及指數（不支持 `US..SPX` 與 `US..NDX`），指數標的需傳 `index_option_type`；標的無期權或無匹配到期日時返回空數組。

同一到期日可能有多條期權鏈。請保留各條記錄的合約規格，不要按 `strike_time` 去重。未提供的期權鏈字段會省略。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 期權標的代碼（支持 HK / US / JP 正股及指數），格式 `MARKET.CODE`，不超過 32 字節，如 `HK.00700` / `US.AAPL` / `HK.800000` |
| `index_option_type` | integer | 查詢 | 否 | 指數期權類型，僅指數標的需要（正股不傳）：港股 `1`~`5`、美股 `1000`~`1024`（不含 SPX/NDX）、日股 `2001`~`2003`，完整枚舉見[命名詞典](../naming-dictionary#index-option-type) |
| `filter_standard` | string | 查詢 | 否 | 按標準或非標準期權過濾，默認 `ALL`：`ALL`（全部）、`STANDARD`（僅標準期權）、`NON_STANDARD`（僅非標準期權，含 FLEX 等調整後合約） |
| `filter_expiration_cycles` | string | 查詢 | 否 | 按到期週期過濾，英文逗號分隔，不超過 128 字節，取值：`MONTH` / `WEEK` / `END_OF_MONTH` / `QUARTERLY` / `WEEKMON` / `WEEKTUE` / `WEEKWED` / `WEEKTHU` / `WEEKFRI`；不傳則不過濾 |
| `strike_date_gap` | integer | 查詢 | 否 | 到期日間隔提示，範圍 `0` 至 `2147483647`（含兩端），原樣透傳。本接口不指定組合策略，也不返回跨到期日組合；該參數不保證改變到期日列表 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/option-expiration?strike_date_gap=7" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `expiration_list` | object[] | 期權到期日列表；標的無期權或無匹配到期日時為空數組 |
| `expiration_list[].strike_time` | string | 行權日，格式 `yyyy-MM-dd`（標的市場時區） |
| `expiration_list[].option_expiry_date_distance` | integer | 距到期日自然日天數（負數表示已過期） |
| `expiration_list[].expiration_cycle` | string | 到期週期：`MONTH` / `WEEK` / `END_OF_MONTH` / `QUARTERLY` / `WEEKMON` / `WEEKTUE` / `WEEKWED` / `WEEKTHU` / `WEEKFRI` / `N/A` |
| `expiration_list[].symbol` | string | 期權鏈根代碼，如 `TCH`，不是路徑裡的正股代碼 `HK.00700`；未知時省略 |
| `expiration_list[].suffix` | string | 期權鏈後綴，月期權可能為空字符串 `""`；未提供時省略 |
| `expiration_list[].contract_multiplier` | string | 合約乘數（十進制數字字符串）；未提供時省略 |
| `expiration_list[].contract_share_size` | string | 每張合約對應的股數（十進制數字字符串）；未提供時省略 |
| `expiration_list[].option_standard_type` | string | 合約規格：`STANDARD`（標準）、`NON_STANDARD`（非標準）、`N/A`（未知），見[命名詞典](../naming-dictionary#option-standard-type) |
| `expiration_list[].exercise_type` | string | 行權方式：`AMERICAN`（美式）、`EUROPEAN`（歐式）、`BERMUDA`（百慕大式）、`N/A`（未知），見[命名詞典](../naming-dictionary#exercise-type) |
| `expiration_list[].settlement_mode` | string | 結算時段：`AM`（上午）、`PM`（下午）、`N/A`（未知），見[命名詞典](../naming-dictionary#settlement-mode) |

## 響應示例

示例中兩條期權鏈的到期日相同，但合約規格不同。

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "expiration_list": [
      {
        "strike_time": "2026-11-27",
        "option_expiry_date_distance": 4,
        "expiration_cycle": "MONTH",
        "symbol": "TCH",
        "contract_multiplier": "100",
        "contract_share_size": "100",
        "option_standard_type": "STANDARD",
        "exercise_type": "AMERICAN",
        "settlement_mode": "PM"
      },
      {
        "strike_time": "2026-11-27",
        "option_expiry_date_distance": 4,
        "expiration_cycle": "MONTH",
        "symbol": "TCH",
        "suffix": "1",
        "contract_multiplier": "100",
        "contract_share_size": "110",
        "option_standard_type": "NON_STANDARD",
        "exercise_type": "AMERICAN",
        "settlement_mode": "PM"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式不合法、`filter_expiration_cycles` 格式錯誤或 `index_option_type` / `filter_standard` 取值不在允許範圍內，或 `strike_date_gap` 不是 `0` 至 `2147483647` 範圍內的整數 |
| -7 | invalid_symbol | `symbol` 在證券庫中不存在 |
| -8 | unsupported | 僅支持 HK / US / JP 市場，其他市場返回該錯誤 |
| -11 | rate_limited | 觸發接口限頻，可按 `Retry-After` 響應頭等待後再次請求 |
