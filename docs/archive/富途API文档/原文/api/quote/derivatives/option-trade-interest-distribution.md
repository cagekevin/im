---
title: 期權成交與持倉分佈
sidebar_position: 27
---

# 期權成交與持倉分佈

<Badge type="info" text="GET" /> `/api/v1.0/quote/{code}/option-trade-interest-distribution`

獲取指定標的期權按行權價分佈的成交量（`VOLUME`）或持倉量（`OPEN_INTEREST`），同時返回看漲/看跌及價內/價外匯總統計（`summary`）。支持 `HK`、`US`、`JP` 市場；指數標的需傳 `index_option_type`，普通正股不傳。需登錄且具備對應市場實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `code` | string | 路徑 | 是 | 期權標的代碼，支持港美日正股及指數，格式 `MARKET.CODE`，如 `US.AAPL`、`HK.00700`、`HK.800000`、`JP..N225`，最長 64 字節 |
| `data_type` | string | 查詢 | 否 | 統計類型，默認 `VOLUME`（成交量分佈）；可選 `VOLUME`、`OPEN_INTEREST`（持倉量分佈，T-1 延遲披露） |
| `expire_time` | string | 查詢 | 否 | 到期日過濾，格式 `yyyy-MM-dd`，支持逗號分隔多選（如 `2026-10-21,2026-10-23`）；不傳則聚合全部可用到期日，最長 256 字節 |
| `index_option_type` | integer | 查詢 | 否 | 指數期權類型編號，僅指數標的需要，普通正股不傳；港股 `1~5`、美股 `1000~1024`（不含 `1002`/`1004`）、日股 `2001~2003` |
| `filter_standard` | string | 查詢 | 否 | 期權規格過濾，默認 `ALL`（全部）；可選 `ALL`、`STANDARD`（僅標準期權）、`NON_STANDARD`（僅非標準期權） |
| `sort_type` | string | 查詢 | 否 | 排序字段，默認 `STRIKE_PRICE`；可選 `STRIKE_PRICE`（行權價）、`CALL_VOLUME`（Call 數值）、`PUT_VOLUME`（Put 數值）、`TOTAL_VOLUME`（合計數值） |
| `is_asc` | boolean | 查詢 | 否 | 是否升序排列，默認 `true`（按行權價從小到大升序） |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.AAPL/option-trade-interest-distribution?data_type=VOLUME" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `data_type` | string | 統計類型：`VOLUME`（成交量分佈）或 `OPEN_INTEREST`（持倉量分佈） |
| `summary` | object | 按看漲/看跌及價內/價外維度彙總的成交量或持倉量統計；無數據時各項均為 `"0"` |
| `summary.call_total` | string | 看漲期權（Call）全部行權價合計（張，十進制數字字符串） |
| `summary.call_in_the_money` | string | 看漲期權（Call）價內合約合計（張，十進制數字字符串） |
| `summary.call_out_of_the_money` | string | 看漲期權（Call）價外合約合計（張，十進制數字字符串） |
| `summary.put_total` | string | 看跌期權（Put）全部行權價合計（張，十進制數字字符串） |
| `summary.put_in_the_money` | string | 看跌期權（Put）價內合約合計（張，十進制數字字符串） |
| `summary.put_out_of_the_money` | string | 看跌期權（Put）價外合約合計（張，十進制數字字符串） |
| `summary.total` | string | 全部總計（`call_total + put_total`，張，十進制數字字符串） |
| `summary.in_the_money_total` | string | 價內總計（`call_in_the_money + put_in_the_money`，張，十進制數字字符串） |
| `summary.out_of_the_money_total` | string | 價外總計（`call_out_of_the_money + put_out_of_the_money`，張，十進制數字字符串） |
| `items` | object[] | 各行權價上的看漲/看跌分佈明細列表；無數據時為空數組 |
| `items[].strike_price` | string | 行權價（十進制數字字符串） |
| `items[].call_value` | string | 該行權價下看漲期權（Call）成交量或持倉量（張，十進制數字字符串） |
| `items[].call_in_the_money` | boolean | 該行權價下看漲期權是否為價內（`true` 為價內，`false` 為價外） |
| `items[].put_value` | string | 該行權價下看跌期權（Put）成交量或持倉量（張，十進制數字字符串） |
| `items[].put_in_the_money` | boolean | 該行權價下看跌期權是否為價內（`true` 為價內，`false` 為價外） |
| `items[].total_value` | string | 該行權價下 Call + Put 合計（張，十進制數字字符串） |

## 響應示例

以下摘錄正式環境返回，`items` 僅展示單條代表記錄。

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "data_type": "VOLUME",
    "summary": {
      "call_in_the_money": "42086",
      "call_out_of_the_money": "484475",
      "call_total": "526561",
      "in_the_money_total": "315868",
      "out_of_the_money_total": "1054338",
      "put_in_the_money": "273782",
      "put_out_of_the_money": "569863",
      "put_total": "843645",
      "total": "1370206"
    },
    "items": [
      {
        "strike_price": "5",
        "call_value": "5",
        "call_in_the_money": true,
        "put_value": "200",
        "put_in_the_money": false,
        "total_value": "205"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數格式或枚舉值非法（例如 `data_type`、`expire_time`、`filter_standard`、`sort_type` 或 `index_option_type` 不合法） |
| -7 | invalid_symbol | 傳入的 `code` 不存在 |
| -8 | unsupported | 標的不屬於 `HK` / `US` / `JP` 市場 |
| -9 | permission_denied | 未登錄或未開通對應市場實時行情權限 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數等待後再請求 |

## 說明

- `index_option_type` 常見取值：港股指數 `1`（HSI 恒指）/ `2`（HSCEI 國指）/ `3`（Mini-HSI 小型恒指）/ `4`（Mini-HSCEI 小型國指）/ `5`（HSTECH 恆科指）；美股支持 `1000~1024`（不含 `1002`、`1004`）；日股支持 `2001~2003`，完整枚舉見[命名詞典](../naming-dictionary#index-option-type)。
- 持倉量（`OPEN_INTEREST`）為 T-1 延遲披露數據；不傳 `expire_time` 時聚合全部可用到期日的數據。
