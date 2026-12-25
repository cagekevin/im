---
title: 市場狀態
sidebar_position: 6
---

# 市場狀態

<Badge type="tip" text="POST" /> `/api/v1.0/quote/market-state`

批量獲取股票所屬市場的當前交易狀態、交易日、已交易/總交易秒數及交易時段安排，單次最多傳入 400 個標的代碼。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `code_list` | string[] | 請求體 | 是 | 標的代碼列表，格式 `MARKET.CODE`（如 `["HK.00700", "US.AAPL"]`），數量範圍 1~400 |
| `is_contain_ba` | boolean | 請求體 | 否 | 美股是否包含盤前盤後時段，默認 `false`；為 `true` 時，盤前或盤後開始後 `trade_section` 切換到下一交易日時段 |
| `is_contain_overnight` | boolean | 請求體 | 否 | 美股是否包含夜盤時段，默認 `false`；為 `true` 時，夜盤開始後 `trade_section` 切換到下一交易日時段 |
| `is_need_crypto_multi_broker` | boolean | 請求體 | 否 | 數字貨幣（`CC.` 前綴）是否查詢多券商市場狀態，默認 `false`（查詢綜合行情狀態）；為 `true` 時請求多券商市場信息並填充對應條目的 `broker_id` / `broker_ids`（每個請求標的仍返回 1 條記錄，不會展開為多條） |

## 請求示例

```bash
curl -s -X POST "https://webapi.futunn.com/api/v1.0/quote/market-state" \
  -H "Authorization: Bearer <AccessToken>" \
  -H "Content-Type: application/json" \
  -d '{"code_list":["HK.00700"]}'
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `market_state_list` | object[] | 各標對應的市場狀態列表（按請求順序返回） |
| `market_state_list[].code` | string | 請求的標的代碼 |
| `market_state_list[].stock_name` | string | 標的英文名稱；未收錄或不支持的市場前綴返回空串 `""` |
| `market_state_list[].sc_name` | string | 標的簡體中文名稱；未收錄或不支持的市場前綴返回空串 `""` |
| `market_state_list[].tc_name` | string | 標的繁體中文名稱；未收錄或不支持的市場前綴返回空串 `""` |
| `market_state_list[].market_state` | string | 所屬市場交易狀態枚舉（如 `MORNING`、`REST`、`AFTERNOON`、`CLOSED`、`PRE_MARKET_BEGIN`、`AFTER_HOURS_END`、`OVERNIGHT`、`NONE`），完整取值見[命名詞典](../naming-dictionary#market-state) |
| `market_state_list[].time_date` | integer | 當前交易日，格式 `yyyyMMdd`（市場當地日曆）；狀態為 `NONE` 或未返回時省略 |
| `market_state_list[].traded_seconds` | integer | 當前交易日已交易秒數（單位：秒）；未返回時省略 |
| `market_state_list[].total_seconds` | integer | 當前交易日總交易秒數（單位：秒）；未返回時省略 |
| `market_state_list[].trade_section` | object[] | 交易時段列表；無時段數據或狀態為 `NONE` 時省略 |
| `market_state_list[].trade_section[].begin_timestamp` | integer | 時段開始時間，Unix 秒級時間戳 |
| `market_state_list[].trade_section[].end_timestamp` | integer | 時段結束時間，Unix 秒級時間戳 |
| `market_state_list[].trade_section[].trade_section_type` | integer | 交易時段類型數值（如 `5` 美股盤前、`6` 美股盤後、`11` 美股夜盤、`12` 美股常規、`20` 默認盤中），完整取值見[命名詞典](../naming-dictionary#trade-section-type) |
| `market_state_list[].broker_id` | integer | 數字貨幣券商 ID（如 `1001`）；非數字貨幣或值為 0 時省略 |
| `market_state_list[].broker_ids` | integer[] | 數字貨幣券商 ID 列表（如 `[1001]`）；為空或非數字貨幣時省略 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "market_state_list": [
      {
        "code": "HK.00700",
        "market_state": "REST",
        "sc_name": "腾讯控股",
        "stock_name": "TENCENT",
        "tc_name": "騰訊控股",
        "time_date": 20261123,
        "total_seconds": 19800,
        "trade_section": [
          {
            "begin_timestamp": 1795397400,
            "end_timestamp": 1795406400,
            "trade_section_type": 20
          },
          {
            "begin_timestamp": 1795410000,
            "end_timestamp": 1795420800,
            "trade_section_type": 20
          }
        ],
        "traded_seconds": 9000
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `code_list` 缺失、為空、超過 400 條，或存在不含 `.` 分隔符的非法代碼 |
| -5 | backend_biz_error / internal_error | 服務端異常或請求超時 |
| -11 | rate_limited | 請求超過限頻策略 |

## 說明

- 僅返回市場級別交易狀態，不反映個股停牌等單標的狀態（個股停牌請使用[股票基本信息](./stock-basicinfo)）。
- 對未知或不支持的市場前綴（符合 `MARKET.CODE` 格式），對應條目返回 `market_state: "NONE"` 並省略擴展字段，不影響同批其他有效標的。
