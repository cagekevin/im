---
title: 復權因子
sidebar_position: 3
---

# 復權因子

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/corporate-actions/rehab`

獲取指定標的的除權除息歷史事件明細與復權因子（前復權和後復權因子 A、B 的單事件值與累積值，以及拆合股、送轉、配股、增發、分紅與分拆明細）。無除權除息事件的標的返回空 `rehabs` 數組。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，例如 `HK.00700`、`US.AAPL` |
| `divi_mode` | string | 查詢 | 否 | 分紅處理模式：`compat` 兼容舊模式（日本排除、其他市場包含，不建議使用）、`exclude_divi` 排除現金分紅、`include_divi` 包含現金分紅（默認）；詳見[命名詞典 > divi_mode](/zh-hk/api/quote/naming-dictionary#divi-mode) |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/corporate-actions/rehab" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `rehabs` | object[] | 除權除息事件列表，無除權事件時為空數組 |
| `rehabs[].ex_div_date` | string | 除權除息日，格式 `yyyy-MM-dd`（市場當地日曆日期），例如 `2005-04-19` |
| `rehabs[].action_types` | string[] | 本條事件包含的公司行動類型，同一日期多項行動會疊加 |
| `rehabs[].desc_sc` | string | 事件簡體中文描述，無描述時為 null |
| `rehabs[].desc_tc` | string | 事件繁體中文描述，無描述時為 null |
| `rehabs[].desc_en` | string | 事件英文描述，無描述時為 null |
| `rehabs[].forward_adj_factorA` | number | 前復權因子 A（乘法因子，單事件值） |
| `rehabs[].forward_adj_factorB` | number | 前復權因子 B（加法因子，單事件值） |
| `rehabs[].backward_adj_factorA` | number | 後復權因子 A（乘法因子，單事件值） |
| `rehabs[].backward_adj_factorB` | number | 後復權因子 B（加法因子，單事件值） |
| `rehabs[].cum_forward_adj_factorA` | number | 前復權因子 A 累積值（自歷史首條事件起的運行乘積，可直接用於前復權計算） |
| `rehabs[].cum_forward_adj_factorB` | number | 前復權因子 B 累積值 |
| `rehabs[].cum_backward_adj_factorA` | number | 後復權因子 A 累積值 |
| `rehabs[].cum_backward_adj_factorB` | number | 後復權因子 B 累積值 |
| `rehabs[].split_base` | integer | 拆股前基數（不放大）；非拆股事件時為 null |
| `rehabs[].split_ert` | integer | 拆股後份數（不放大）；非拆股事件時為 null |
| `rehabs[].join_base` | integer | 合股前基數（港股歷史記錄原始值可能按 10^5 放大，標準化比例參考 `split_ratio`）；非合股事件時為 null |
| `rehabs[].join_ert` | integer | 合股後份數（港股歷史記錄原始值可能按 10^5 放大，標準化比例參考 `split_ratio`）；非合股事件時為 null |
| `rehabs[].split_ratio` | number | 拆/合股比例（優先取 `split_base/split_ert`，無則取 `join_base/join_ert`；如 1 拆 5 為 0.2，無拆合股時為 0） |
| `rehabs[].bonus_base` | integer | 送股前基數；非送股事件時為 null |
| `rehabs[].bonus_ert` | integer | 送股後份數；非送股事件時為 null |
| `rehabs[].per_share_div_ratio` | number | 送股比例（`bonus_base/bonus_ert`；無送股時為 0） |
| `rehabs[].transfer_base` | integer | 轉增前基數；非轉增事件時為 null |
| `rehabs[].transfer_ert` | integer | 轉增後份數；非轉增事件時為 null |
| `rehabs[].per_share_trans_ratio` | number | 轉增比例（`transfer_base/transfer_ert`；無轉增時為 0） |
| `rehabs[].allot_base` | integer | 配股前基數；非配股事件時為 null |
| `rehabs[].allot_ert` | integer | 配股後份數；非配股事件時為 null |
| `rehabs[].allotment_ratio` | number | 配股比例（`allot_base/allot_ert`；無配股時為 0） |
| `rehabs[].allotment_price` | number | 配股價格（按報告幣種）；非配股或無數據時省略 |
| `rehabs[].add_base` | integer | 增發前基數；非增發事件時為 null |
| `rehabs[].add_ert` | integer | 增發後份數；非增發事件時為 null |
| `rehabs[].stk_spo_ratio` | number | 增發比例（`add_base/add_ert`；無增發時為 0） |
| `rehabs[].stk_spo_price` | number | 增發價格（按報告幣種）；非增發或無數據時省略 |
| `rehabs[].spin_off_base` | integer | 分拆前基數；非分拆事件時為 null |
| `rehabs[].spin_off_ert` | integer | 分拆後份數；非分拆事件時為 null |
| `rehabs[].spin_off_ratio` | number | 分拆比例（`spin_off_base/spin_off_ert`；無分拆時為 0） |
| `rehabs[].per_cash_div` | number | 每股現金分紅（按報告幣種） |
| `rehabs[].special_dividend` | number | 每股特別股息（按報告幣種） |

**action_types 取值**

| 取值 | 含義 |
| --- | --- |
| `SPLIT` | 拆股 |
| `JOIN` | 合股 |
| `BONUS_STK` | 送股 |
| `INTOSHARES` | 轉增 |
| `ALLOT` | 配股 |
| `ADD` | 增發 |
| `DIVIDEND` | 現金分紅 |
| `SPECIALDIVIDEND` | 特別股息 |
| `SPINOFF` | 分拆 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "rehabs": [
      {
        "action_types": [
          "DIVIDEND"
        ],
        "add_base": null,
        "add_ert": null,
        "allot_base": null,
        "allot_ert": null,
        "allotment_ratio": 0,
        "backward_adj_factorA": 1,
        "backward_adj_factorB": 0.07,
        "bonus_base": null,
        "bonus_ert": null,
        "cum_backward_adj_factorA": 1,
        "cum_backward_adj_factorB": 0.07,
        "cum_forward_adj_factorA": 0.184354929,
        "cum_forward_adj_factorB": -23.623994208,
        "desc_en": null,
        "desc_sc": "1股派股息0.07HKD",
        "desc_tc": "1股派股息0.07HKD",
        "ex_div_date": "2005-04-19",
        "forward_adj_factorA": 1,
        "forward_adj_factorB": -0.07,
        "join_base": null,
        "join_ert": null,
        "per_cash_div": 0.07,
        "per_share_div_ratio": 0,
        "per_share_trans_ratio": 0,
        "special_dividend": 0,
        "spin_off_base": null,
        "spin_off_ert": null,
        "spin_off_ratio": 0,
        "split_base": null,
        "split_ert": null,
        "split_ratio": 0,
        "stk_spo_ratio": 0,
        "transfer_base": null,
        "transfer_ert": null
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數格式不合法或 `divi_mode` 取值不在允許範圍內 |
| -7 | invalid_symbol | 標的代碼無法解析為有效證券 |
| -9 | permission_denied | 當前訪問策略拒絕 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | quota_unavailable | 限頻服務暫不可用 |

## 說明

- 返回標的上市以來的全部除權除息事件，不分頁也無時間範圍參數；無除權事件的標的一般返回空數組。
- 本地復權可直接使用累積因子按「復權價格 = `A` × 原價 + `B`」計算。
