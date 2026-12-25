---
title: 分析師資料
sidebar_position: 42
---

# 分析師資料

<Badge type="info" text="GET" /> `/api/v1.0/quote/research/analyst-info`

按分析師 UID 批量查詢分析師基本資料與歷史績效指標（星級評分、推薦成功率、平均超額回報率）。無需實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `uids` | string | 查詢 | 是 | 分析師 UID，多個以英文逗號分隔 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/research/analyst-info?uids=660058eb1bf216c257059970135b4425b3e770d7,71f860c4a03293ce8bc182e3c74324027c745ace" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 分析師資料列表；未匹配到有效 UID 時為空數組 `[]` |
| `items[].analyst_uid` | string | 分析師唯一 UID |
| `items[].analyst_name` | string | 分析師姓名 |
| `items[].stars` | number | 分析師星級評分（0~5 星，已還原為實際星級）；無評分時為 `0` |
| `items[].success_rate` | number | 整體推薦成功率，以百分數表示（如 `56` 表示 56%）；無數據時為 `0` |
| `items[].excess_return` | number | 平均超額回報率，以百分數表示（如 `25.1` 表示 25.1%）；無數據時為 `0` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "analyst_name": "Stacy Rasgon",
        "analyst_uid": "660058eb1bf216c257059970135b4425b3e770d7",
        "excess_return": 25.1,
        "stars": 4.9,
        "success_rate": 56
      },
      {
        "analyst_name": "Ebrahim Poonawala",
        "analyst_uid": "71f860c4a03293ce8bc182e3c74324027c745ace",
        "excess_return": 15,
        "stars": 5,
        "success_rate": 68
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 必填參數 `uids` 缺失或為空 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 傳入多個 `uids` 時，未查到的 UID 會被忽略，僅返回匹配到的分析師記錄，且返回順序不保證與請求順序一致。
