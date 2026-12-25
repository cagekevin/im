---
title: 期權 Gamma 敞口
sidebar_position: 25
---

# 期權 Gamma 敞口

<Badge type="info" text="GET" /> `/api/v1.0/quote/{code}/option-gamma-exposure`

獲取指定標的期權的 Gamma 敞口（GEX）柱狀分佈與總 GEX 曲線分析，返回看漲牆、看跌牆、零 Gamma 翻轉點、按行權價 GEX 明細及總 GEX 曲線離散/插值點。支持 `HK`、`US`、`JP` 市場，指數標的需傳 `index_option_type`，普通正股不傳；需登錄且具備對應市場實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `code` | string | 路徑 | 是 | 期權標的代碼，支持港美日正股及指數，如 `US.AAPL`、`HK.00700`、`US..VIX`、`JP..N225`，最長 64 字節 |
| `expire_time` | string | 查詢 | 否 | 到期日過濾，格式 `yyyy-MM-dd`，支持逗號分隔多選（如 `2026-10-21,2026-10-23`）；不傳則聚合全部可用到期日，最長 256 字節 |
| `index_option_type` | integer | 查詢 | 否 | 指數期權類型編號，僅指數標的需要，普通正股不傳；港股 `1~5`、美股 `1000~1024`、日股 `2001~2003` |
| `filter_standard` | string | 查詢 | 否 | 期權規格過濾，默認 `ALL`（全部）；可選 `ALL`、`STANDARD`（僅標準期權）、`NON_STANDARD`（僅非標準期權） |
| `point_count` | integer | 查詢 | 否 | 總 GEX 曲線三次樣條插值點數，默認 0（不插值，`interpolated_points` 返回空數組），範圍 0~20000，繪製平滑曲線建議傳 500~5000 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.AAPL/option-gamma-exposure?point_count=500&filter_standard=ALL" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `call_wall_strike` | string | 看漲牆行權價（Call GEX 最大的行權價，十進制數字字符串）；無 GEX 數據時省略 |
| `put_wall_strike` | string | 看跌牆行權價（Put GEX 絕對值最大的行權價，十進制數字字符串）；無 GEX 數據時省略 |
| `underlying_price` | string | 計算 GEX 時使用的標的價格（十進制數字字符串）；無 GEX 數據時省略 |
| `update_time` | integer | 計算更新時間戳，Unix 毫秒；無數據時省略 |
| `zero_gamma_points` | number[] | 零 Gamma 翻轉點列表（總 GEX 曲線跨越 0 對應的標的價格）；無翻轉點或無數據時為空數組 |
| `items` | object[] | 按行權價升序排列的 GEX 柱狀圖數據列表；無數據時為空數組 |
| `items[].strike_price` | string | 行權價（十進制數字字符串） |
| `items[].call_gex` | string | 看漲期權 Gamma 敞口（Call GEX，十進制數字字符串） |
| `items[].put_gex` | string | 看跌期權 Gamma 敞口（Put GEX，做市商視角記為負值，十進制數字字符串） |
| `items[].net_gex` | string | 淨 Gamma 敞口（`call_gex + put_gex`，十進制數字字符串） |
| `profile_points` | object[] | 總 GEX 曲線原始離散點列表，按假設標的價格升序排列；無數據時為空數組 |
| `profile_points[].spot_price` | string | 假設標的價格（十進制數字字符串） |
| `profile_points[].aggregate_gex` | string | 該假設價格下所有期權的 GEX 總和（十進制數字字符串） |
| `interpolated_points` | object[] | 總 GEX 曲線三次樣條插值加密點列表；`point_count` 為 0 或無數據時為空數組 |
| `interpolated_points[].spot_price` | string | 插值假設標的價格（十進制數字字符串） |
| `interpolated_points[].aggregate_gex` | string | 該插值價格下的總 GEX（十進制數字字符串） |

## 響應示例

以下摘錄正式環境返回，各序列僅展示單條代表記錄。

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "call_wall_strike": "350",
    "put_wall_strike": "330",
    "underlying_price": "343.6",
    "update_time": 1795408146000,
    "zero_gamma_points": [
      324.064025878
    ],
    "items": [
      {
        "strike_price": "5",
        "call_gex": "0",
        "put_gex": "-82.205",
        "net_gex": "-82.205"
      }
    ],
    "profile_points": [
      {
        "spot_price": "5",
        "aggregate_gex": "-44268.686"
      }
    ],
    "interpolated_points": [
      {
        "spot_price": "5",
        "aggregate_gex": "-44268.686"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如 `expire_time` 含非法日期或 `point_count` 超出範圍 |
| -7 | invalid_symbol | 傳入的 `code` 不存在 |
| -8 | unsupported | 標的不屬於 `HK` / `US` / `JP` 市場 |
| -9 | permission_denied | 未登錄或未開通對應市場實時行情權限 |
| -11 | rate_limited | 請求過於頻繁，按 `Retry-After` 秒數等待後再請求 |
