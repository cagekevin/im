---
title: 期權鏈
sidebar_position: 3
---

# 期權鏈

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/option-chain`

獲取指定標的和到期日範圍內的期權鏈合約列表，每條記錄對應單個 CALL 或 PUT 合約。支持 HK / US / JP 正股及指數（不支持 `US..SPX` 與 `US..NDX`），單次查詢最多返回 20 個到期日（按由近及遠排序）。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 期權標的代碼（支持 HK / US / JP 正股及指數），格式 `MARKET.CODE`，不超過 32 字節，如 `HK.00700` / `US.AAPL` / `HK.800000` |
| `start` | string | 查詢 | 否 | 起始到期日（含），格式 `yyyy-MM-dd`，如 `2026-11-23`；不傳則不限下界 |
| `end` | string | 查詢 | 否 | 結束到期日（含），格式 `yyyy-MM-dd`，如 `2026-12-28`；不傳則不限上界 |
| `index_option_type` | integer | 查詢 | 否 | 指數期權類型，僅指數標的需要（正股不傳）：港股 `1`~`5`、美股 `1000`~`1024`（不含 SPX/NDX）、日股 `2001`~`2003`，完整枚舉見[命名詞典](../naming-dictionary#index-option-type) |
| `filter_standard` | string | 查詢 | 否 | 按標準或非標準期權過濾，默認 `ALL`：`ALL`（全部）、`STANDARD`（僅標準期權）、`NON_STANDARD`（僅非標準期權，含 FLEX 等調整後合約） |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/option-chain?start=2026-11-23&end=2026-12-28" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `option_chain` | object[] | 期權合約列表，單次最多返回 20 個到期日；無匹配合約時為空數組 |
| `option_chain[].code` | string | 期權合約代碼，如 `HK.TCH261127C185000` |
| `option_chain[].stock_id` | integer | 期權合約數值 ID |
| `option_chain[].name` | string | 期權合約英文名稱 |
| `option_chain[].sc_name` | string | 期權合約簡體中文名稱 |
| `option_chain[].tc_name` | string | 期權合約繁體中文名稱 |
| `option_chain[].lot_size` | integer | 每手合約對應標的股數 |
| `option_chain[].stock_type` | string | 證券類型，期權合約固定為 `DRVT` |
| `option_chain[].option_type` | string | 期權方向：`CALL`（看漲）或 `PUT`（看跌） |
| `option_chain[].stock_owner` | string | 標的股代碼，如 `HK.00700` |
| `option_chain[].strike_time` | string | 行權日，格式 `yyyy-MM-dd`（標的市場時區） |
| `option_chain[].strike_price` | number | 行權價（實際價格） |
| `option_chain[].index_option_type` | string | 指數期權類型：`NORMAL`（標準指數期權）、`SMALL`（小型指數期權）或 `N/A`（非指數期權或未指定） |
| `option_chain[].expiration_cycle` | string | 到期週期：`MONTH` / `WEEK` / `END_OF_MONTH` / `QUARTERLY` / `WEEKMON` / `WEEKTUE` / `WEEKWED` / `WEEKTHU` / `WEEKFRI` / `N/A` |
| `option_chain[].option_standard_type` | string | 期權規格類型：`STANDARD`（標準期權）、`NON_STANDARD`（非標準期權，含 FLEX 等調整後合約）或 `N/A`（未知） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "option_chain": [
      {
        "code": "HK.TCH261127C185000",
        "stock_id": 81197346,
        "name": "TCH 261127 185.00 C",
        "sc_name": "腾讯 261127 185.00 购",
        "tc_name": "騰訊 261127 185.00 購",
        "lot_size": 100,
        "stock_type": "DRVT",
        "option_type": "CALL",
        "stock_owner": "HK.00700",
        "strike_time": "2026-11-27",
        "strike_price": 185,
        "index_option_type": "N/A",
        "expiration_cycle": "MONTH",
        "option_standard_type": "STANDARD"
      },
      {
        "code": "HK.TCH261127P185000",
        "stock_id": 81195611,
        "name": "TCH 261127 185.00 P",
        "sc_name": "腾讯 261127 185.00 沽",
        "tc_name": "騰訊 261127 185.00 沽",
        "lot_size": 100,
        "stock_type": "DRVT",
        "option_type": "PUT",
        "stock_owner": "HK.00700",
        "strike_time": "2026-11-27",
        "strike_price": 185,
        "index_option_type": "N/A",
        "expiration_cycle": "MONTH",
        "option_standard_type": "STANDARD"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式不合法、`start` / `end` 日期格式錯誤或 `index_option_type` / `filter_standard` 取值不在允許範圍內 |
| -7 | invalid_symbol | `symbol` 在證券庫中不存在 |
| -8 | unsupported | 僅支持 HK / US / JP 市場，其他市場返回該錯誤 |
| -11 | rate_limited | 觸發接口限頻，可按 `Retry-After` 響應頭等待後再次請求 |

## 說明

- 若日期區間內包含超過 20 個到期日，按到期日由近及遠返回前 20 個到期日的合約，可通過 `start` 與 `end` 分段查詢。
- 僅查詢可用到期日列表，請使用期權到期日接口。
