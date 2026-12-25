---
title: 宏觀指標圖表點
sidebar_position: 4
---

# 宏觀指標圖表點

<Badge type="info" text="GET" /> `/api/v1.0/quote/macro/indicator-chart`

獲取單個宏觀指標的歷史圖表時間序列，用於繪製走勢圖。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `indicator_id` | integer | 查詢 | 是 | 宏觀指標 ID（最小為 `1`），可從[宏觀指標列表](./macro-indicators)獲取 |
| `period` | integer | 查詢 | 否 | 圖表時間跨度代碼，默認 `1`（最小 `0`）；支持 `1`（近 1 年）、`2`（近 2 年）、`3`（近 3 年）、`5`（近 5 年）、`10`（近 10 年），其他取值將返回 `-5` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/macro/indicator-chart?indicator_id=1003000002&period=1" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 圖表數據點列表；無數據時返回 `[]` |
| `items[].data_time` | integer | 數據日期，Unix 微秒時間戳 |
| `items[].release_time` | integer | 公佈時間，Unix 微秒時間戳 |
| `items[].value` | string | 公佈值（十進制數字字符串）；缺失時為 `"0"`；百分比指標以小數表示（如 `"0.0374"` 表示 `3.74%`） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "data_time": 1788235200000000,
        "release_time": 1791981000000000,
        "value": "0.0374"
      },
      {
        "data_time": 1785556800000000,
        "release_time": 1789129800000000,
        "value": "0.034"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如 `indicator_id` 小於 `1` 或 `period` 小於 `0` |
| -5 | backend_biz_error | 數據服務返回異常，例如傳入不支持的 `period`（如 `0`、`4`） |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | quota_unavailable | 限頻服務暫不可用 |

## 說明

- 部分指標包含多組對比序列，各組序列按順序平鋪在 `items` 中且無額外分組字段；每組內部按 `data_time` 降序排列，出現 `data_time` 回升時表示下一組序列開始。
- `period` 實際僅支持 `1`、`2`、`3`、`5`、`10`，傳入其他非負整數雖可通過參數校驗，但會觸發 `-5` 錯誤。
