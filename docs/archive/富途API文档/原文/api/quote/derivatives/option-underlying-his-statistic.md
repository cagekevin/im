---
title: 單標的期權每日成交量/持倉量歷史
sidebar_position: 29
---

# 單標的期權每日成交量/持倉量歷史

<Badge type="info" text="GET" /> `/api/v1.0/quote/{code}/option-underlying-his-statistic`

查詢單個正股或指數標的在指定日期範圍內的期權每日成交量、持倉量及標的價格歷史序列，港股恒指/國指需傳 `index_option_type`。持倉量為 T-1 延遲披露，最新交易日持倉量可能返回 `"0"`。需登錄且具備對應市場實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `code` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `US.AAPL`、`HK.00700`、`HK.800000`，最長 64 字節 |
| `begin_time` | string | 查詢 | 是 | 開始日期，格式 `yyyy-MM-dd`，時區隨標的市場 |
| `end_time` | string | 查詢 | 是 | 結束日期，格式 `yyyy-MM-dd`，時區隨標的市場（需不早於 `begin_time`） |
| `index_option_type` | integer | 查詢 | 否 | 港股恒指/國指等指數期權類型編號，普通正股不傳；最小為 `0` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.AAPL/option-underlying-his-statistic?begin_time=2026-08-18&end_time=2026-09-18" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `statistics` | object[] | 按交易日降序排列的歷史統計列表；無數據或不支持該市場統計時為空數組 |
| `statistics[].time` | string | 交易日，格式 `YYYY-MM-DD`（按標的市場時區） |
| `statistics[].timestamp` | integer | 交易日時間戳，Unix 微秒 |
| `statistics[].call_volume` | string | 看漲期權（Call）成交量（張，十進制數字字符串） |
| `statistics[].put_volume` | string | 看跌期權（Put）成交量（張，十進制數字字符串） |
| `statistics[].call_open_interest` | string | 看漲期權（Call）持倉量（張，T-1 延遲披露，最新交易日可能為 `"0"`，十進制數字字符串） |
| `statistics[].put_open_interest` | string | 看跌期權（Put）持倉量（張，T-1 延遲披露，最新交易日可能為 `"0"`，十進制數字字符串） |
| `statistics[].underlying_price` | string | 當日標的價格（十進制數字字符串） |

## 響應示例

以下摘錄正式環境返回，`statistics` 僅展示單條代表記錄。

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "statistics": [
      {
        "time": "2026-09-18",
        "timestamp": 1789704000000000,
        "call_volume": "939497",
        "put_volume": "583410",
        "call_open_interest": "3133800",
        "put_open_interest": "2444233",
        "underlying_price": "335.874804389"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或格式非法（例如 `begin_time` / `end_time` 非 `yyyy-MM-dd` 格式或 `index_option_type` 小於 `0`） |
| -5 | backend_biz_error | 業務校驗失敗（例如 `begin_time` 晚於 `end_time`） |
| -7 | invalid_symbol | 傳入的 `code` 不存在 |
| -8 | unsupported | 不支持的市場前綴 |
| -9 | permission_denied | 未登錄或未開通對應市場實時行情權限 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數等待後再請求 |

## 說明

- 持倉量（`call_open_interest`、`put_open_interest`）為 T-1 延遲披露，最新交易日尚未公佈時可能返回 `"0"`。
- 若傳入合法但無期權統計支持的市場代碼（如 A 股），接口返回成功且 `statistics` 為空數組 `[]`。
