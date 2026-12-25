---
title: 期權行權概率
sidebar_position: 6
---

# 期權行權概率

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/option-exercise-probability`

獲取單個期權合約到期日處於價內（行權）的歷史概率時間序列。僅支持期權合約代碼（HK / US / JP 正股期權及 HK / US 指數期權）。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 期權合約代碼（不能傳正股代碼），格式 `MARKET.CODE`，不超過 64 字節，如 `HK.TCH261127C215000` |
| `limit` | integer | 查詢 | 否 | 最大返回條數上限（按時間從新到舊截取），範圍 `1~1000`；不傳則返回合約全部歷史，數據稀疏時實際條數可能少於 `limit` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.TCH261127C215000/option-exercise-probability?limit=5" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `item_list` | object[] | 行權概率歷史時間序列 |
| `item_list[].timestamp` | integer | 數據時間，Unix 毫秒時間戳 |
| `item_list[].security_price` | number | 對應時間點的標的證券價格（實際價格） |
| `item_list[].strike_probability` | number | 行權概率（百分數，0~100，如 `83.466` 表示 `83.466%`）；部分數據點缺失計算值時省略該字段 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "item_list": [
      {
        "timestamp": 1795408182000,
        "security_price": 337.8,
        "strike_probability": 83.466
      },
      {
        "timestamp": 1795104000000,
        "security_price": 344,
        "strike_probability": 86.18
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式不合法、傳入正股而非期權合約，或 `limit` 超出 `1~1000` |
| -7 | invalid_symbol | `symbol` 在證券庫中不存在 |
| -8 | unsupported | 不支持的市場前綴 |
| -9 | permission_denied | 當前賬號無該合約的行權概率查詢權限 |
| -10 | no_data | 該合約暫無可用行權概率數據（數據不足或合約價格不可用） |
| -11 | rate_limited | 觸發接口限頻，可按 `Retry-After` 響應頭等待後再次請求 |

## 說明

- `symbol` 必須傳入期權合約代碼，傳入正股或指數標的代碼將返回 `-3 invalid_parameter`。
- 不支持按日期區間篩選，僅支持通過 `limit` 截取最新記錄。
