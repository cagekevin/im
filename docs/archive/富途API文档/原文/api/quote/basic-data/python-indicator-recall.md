---
title: "查詢用戶 Python 指標"
sidebar_position: 28
---

# 查詢用戶 Python 指標

<Badge type="info" text="GET" /> `/api/v1.0/quote/python-indicators/recall`

按 `guid` 或指標縮寫查詢當前登錄用戶可見的 Python 指標腳本及參數。身份從登錄態讀取，不支持 `uid` 參數。可先調用[用戶 Python 指標目錄](./python-indicator-catalog)獲取可用的 `guid` 與 `short_name`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `guids` | string[] | 查詢 | 否 | 指標 GUID；查詢多個值時重複傳入同名查詢參數，去重前最多 20 個 |
| `short_names` | string[] | 查詢 | 否 | 指標縮寫，按腳本解析出的名稱精確匹配；查詢多個值時重複傳入同名查詢參數，去重前最多 20 個 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/python-indicators/recall?short_names=MA&short_names=EMA" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 命中的指標列表，先按請求 `guid` 順序，再按縮寫順序；同一縮寫多條按 `guid` 升序 |
| `items[].guid` | string | 指標唯一 ID |
| `items[].short_name` | string | 指標縮寫，解析失敗時為空串 |
| `items[].remarks` | integer | 指標說明多語言文案 ID，用戶自編指標通常為 0 |
| `items[].script` | string | Python 指標腳本 |
| `items[].param` | object | 指標參數，包含 `guid`、`input`、`output_line`、`ref_line`、`drawing_param`；無參數行或參數不可用時省略 |
| `items[].short_name_ok` | boolean | 縮寫是否解析成功 |
| `items[].param_ok` | boolean | 無參數行或解析成功時為 true；有參數行但內容為空或無法解析時為 false |
| `misses` | object[] | 未命中的請求鍵列表，`guid` 與 `short_name` 恰好填寫一個 |
| `misses[].guid` | string | 按 `guid` 查詢且無可見指標時填寫 |
| `misses[].short_name` | string | 按縮寫查詢且無可見指標時填寫 |

## 響應示例

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "items": [],
    "misses": [
      {
        "short_name": "MA"
      },
      {
        "short_name": "EMA"
      }
    ]
  }
}
```

## 錯誤碼

失敗響應（`code != 0`）會在頂層附加 `trace_id`（`code=0` 時省略）。

| code | 說明 |
| --- | --- |
| -3 | 請求參數不合法，例如 `guids` 與 `short_names` 均未提供有效值或任一列表超過 20 項 |
| -5 | 未登錄、用戶歸屬地不在支持範圍（支持 `CN`/`HKG`/`US`/`SG`/`AU`/`JP`）、去重後可見指標超過 100 條或內部查詢失敗 |
| -9 | 當前訪問策略拒絕 |
| -11 | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | 限頻服務暫不可用 |

## 說明

- `guids` 與 `short_names` 合計至少提供一個非空白值；空白字符串會被忽略。
- 兩組參數各自去重，同一字符串分別出現在兩個列表中時按兩個查詢鍵處理。
- 響應包含 `Cache-Control: private, no-store` 頭。
