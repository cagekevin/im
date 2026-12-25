---
title: 期權隱含波動率微笑
sidebar_position: 15
---

# 期權隱含波動率微笑

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/option-iv-smile`

獲取指定期權標的在指定到期日（或最近可用到期日）下各行權價的隱含波動率微笑曲線（Volatility Smile），返回 Call IV、Put IV 與雙邊均值 IV（百分數）。支持 `US`、`HK`、`JP` 市場，不傳 `expire_time` 時自動選取最近一個未過期到期日，指數標的需傳 `index_option_type`。需登錄且具備對應市場實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 期權標的代碼，格式 `MARKET.CODE`，如 `US.TSLA`、`US.AAPL`、`HK.00700`，最長 64 字節 |
| `expire_time` | string | 查詢 | 否 | 指定到期日，格式 `yyyy-MM-dd`（10 字節）；不傳則自動選取最近一個可用到期日 |
| `index_option_type` | integer | 查詢 | 否 | 指數期權類型編號，僅指數標的需要，普通正股不傳；最小為 `0` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.AAPL/option-iv-smile" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 按行權價排列的隱含波動率微笑曲線點列表；無匹配到期日或無數據時為空數組 |
| `items[].strike_price` | string | 行權價（十進制數字字符串） |
| `items[].strike_date` | string | 到期日，格式 `YYYY-MM-DD`（按標的市場時區） |
| `items[].call_iv` | number | 看漲期權隱含波動率，百分數（如 `291.365` 表示 `291.365%`） |
| `items[].put_iv` | number | 看跌期權隱含波動率，百分數（如 `432.498` 表示 `432.498%`） |
| `items[].avg_iv` | number | 雙邊平均隱含波動率，百分數（如 `361.931` 表示 `361.931%`） |

## 響應示例

以下摘錄正式環境返回，`items` 僅展示單條代表記錄。

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "strike_price": "345",
        "strike_date": "2026-11-20",
        "call_iv": 291.365,
        "put_iv": 432.498,
        "avg_iv": 361.931
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數格式或取值非法（例如 `expire_time` 非 `yyyy-MM-dd` 格式或 `index_option_type` 小於 `0`） |
| -7 | invalid_symbol | 傳入的 `symbol` 不存在 |
| -8 | unsupported | 標的不屬於 `US` / `HK` / `JP` 市場 |
| -9 | permission_denied | 未登錄或未開通對應市場實時行情權限 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數等待後再請求 |

## 說明

- `call_iv`、`put_iv`、`avg_iv` 均為百分數（例如 `35.2` 表示 `35.2%`），不傳 `expire_time` 時自動選取最近可用到期日。
