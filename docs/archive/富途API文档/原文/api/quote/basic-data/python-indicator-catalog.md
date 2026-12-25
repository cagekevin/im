---
title: "用戶 Python 指標目錄"
sidebar_position: 27
---

# 用戶 Python 指標目錄

<Badge type="info" text="GET" /> `/api/v1.0/quote/python-indicators/catalog`

分頁列出當前登錄用戶全部可見的 Python 指標目錄，不含腳本和參數。身份從登錄態讀取，不支持 `uid` 參數。獲取到 `guid` 或 `short_name` 後，再調用[查詢用戶 Python 指標](./python-indicator-recall)獲取腳本與參數。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `start_guid` | string | 查詢 | 否 | 分頁遊標；首頁省略或傳空串，後續原樣回傳上一頁響應的 `next_start_guid` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/python-indicators/catalog" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 本頁目錄項，按 `guid` 升序，不含腳本和參數；本頁為空時仍需看 `next_start_guid` 判斷是否結束 |
| `items[].guid` | string | 指標唯一 ID |
| `items[].short_name` | string | 指標縮寫，解析失敗時為空串 |
| `items[].remarks` | integer | 指標說明多語言文案 ID，用戶自編指標通常為 0 |
| `items[].short_name_ok` | boolean | 縮寫是否解析成功；為 `false` 時只能按 `guid` 召回 |
| `next_start_guid` | string | 下一頁分頁遊標，僅在還有下一頁時返回；省略表示目錄結束 |

## 響應示例

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "items": [
      {
        "guid": "a1",
        "short_name": "MA",
        "remarks": 0,
        "short_name_ok": true
      },
      {
        "guid": "b2",
        "short_name": "",
        "remarks": 0,
        "short_name_ok": false
      }
    ],
    "next_start_guid": "c3"
  }
}
```

## 錯誤碼

失敗響應（`code != 0`）會在頂層附加 `trace_id`（`code=0` 時省略）。

| code | 說明 |
| --- | --- |
| -3 | 請求參數不合法 |
| -5 | 未登錄、用戶歸屬地不在支持範圍（支持 `CN`/`HKG`/`US`/`SG`/`AU`/`JP`）或內部查詢失敗 |
| -9 | 當前訪問策略拒絕 |
| -11 | 請求過於頻繁，按 `Retry-After` 秒數退避 |
| -13 | 限頻服務暫不可用 |

## 說明

- 僅以響應中是否出現 `next_start_guid` 判斷翻頁結束：若本頁 `items` 為空但仍返回 `next_start_guid`，需繼續以該遊標請求下一頁。
- 遊標按服務端 `guid >= start_guid` 定位下一頁起點，請原樣回傳 `next_start_guid`，不要自行用本頁最後一條 `guid` 替代。
- `short_name_ok` 為 `false` 的條目無法通過縮寫匹配，調用[查詢用戶 Python 指標](./python-indicator-recall)時請按 `guid` 查詢。
- 響應包含 `Cache-Control: private, no-store` 頭。
