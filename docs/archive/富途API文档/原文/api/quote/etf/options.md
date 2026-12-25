---
title: ETF 篩選選項
sidebar_position: 2
---

# ETF 篩選選項

<Badge type="info" text="GET" /> `/api/v1.0/quote/etf-screen/options`

獲取指定市場 ETF 篩選器的可選枚舉項，按篩選字段分組返回發行商、主題板塊、國家/地區、行業及指數 ETF 板塊等選項，供 `POST /api/v1.0/quote/etf-screen` 的篩選條件使用。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `market` | string | 查詢 | 是 | ETF 市場代碼，支持 `US`、`HK`、`JP`、`AU`、`SG`、`CA`、`MY`、`CN` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/etf-screen/options?market=US" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 按篩選字段分組的選項列表 |
| `items[].field_id` | integer | 對應篩選字段 ID，如 `17`=發行商、`22`=主題板塊、`37`=投資國家/地區、`38`=投資行業、`63`=指數 ETF 板塊（部分市場還會返回 `73` 等字段） |
| `items[].options` | object[] | 該字段的可選項列表；部分市場下可能為空數組 |
| `items[].options[].key` | string | 選項 ID（文本或整數編碼），用於傳入 ETF 篩選的 `choices` 條件 |
| `items[].options[].name` | string | 選項名稱；未配置名稱的板塊或編碼類字段會省略 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "field_id": 63,
        "options": [
          {
            "key": "10191325"
          },
          {
            "key": "10191326"
          }
        ]
      },
      {
        "field_id": 17,
        "options": [
          {
            "key": "0C00004HZR",
            "name": "AdvisorShares"
          },
          {
            "key": "0C00001QFE",
            "name": "Impax Asset Management"
          }
        ]
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `market` 缺失或不在允許範圍內 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- `field_id` 為 `17`（發行商）、`37`（國家/地區）、`38`（行業）時返回 `name`；`22`、`63`、`73` 等編碼類字段僅返回 `key` 並省略 `name`。
- `CN` 等部分市場當前可能返回空 `options` 數組。
