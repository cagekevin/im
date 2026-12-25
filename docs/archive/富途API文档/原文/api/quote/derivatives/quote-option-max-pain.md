---
title: 期權最大痛點
sidebar_position: 16
---

# 期權最大痛點

<Badge type="info" text="GET" /> `/api/v1.0/quote/{code}/option-max-pain`

獲取指定標的各到期日期權鏈的最大痛點（Max Pain）行權價及按行權價分佈的 Call/Put 痛點價值數據。支持 HK / US / JP 市場，實時行情接口，需要登錄且具備對應市場實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `code` | string | 路徑 | 是 | 期權標的代碼（支持 HK / US / JP 正股及指數），格式 `MARKET.CODE`，不超過 64 字節，如 `US.AAPL` / `HK.00700` / `HK.800000` |
| `expire_time` | string | 查詢 | 否 | 到期日過濾，格式 `yyyy-MM-dd`，支持英文逗號分隔多選（如 `2026-11-20,2026-11-23`），不超過 256 字節；不傳則返回全部可用到期日 |
| `index_option_type` | integer | 查詢 | 否 | 指數期權類型，僅指數標的需要（正股不傳）：港股 `1`~`5`、美股 `1000`~`1024`（不含 SPX/NDX）、日股 `2001`~`2003`，完整枚舉見[命名詞典](../naming-dictionary#index-option-type) |
| `filter_standard` | string | 查詢 | 否 | 按標準或非標準期權過濾，默認 `ALL`：`ALL`（全部）、`STANDARD`（僅標準期權）、`NON_STANDARD`（僅非標準期權） |
| `only_max_pain` | boolean | 查詢 | 否 | 是否僅返回每條期權鏈的 Max Pain 行權價（`items` 返回空數組），默認 `false` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.AAPL/option-max-pain?expire_time=2026-11-20,2026-11-23" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `update_time` | integer | 更新時間戳，Unix 毫秒；無匹配到期日時省略該字段 |
| `chains` | object[] | 各到期日鏈的 Max Pain 結果列表；無匹配到期日時為空數組 |
| `chains[].strike_date` | string | 到期日，格式 `YYYY-MM-DD`（標的市場時區） |
| `chains[].left_day` | integer | 距到期天數（負數表示已過期） |
| `chains[].max_pain_strike` | string | 該到期日鏈的最大痛點行權價（數字字符串，實際價格，總痛點價值最小的行權價） |
| `chains[].items` | object[] | 按行權價升序排列的 Call/Put 痛點價值列表；`only_max_pain=true` 時為空數組 |
| `chains[].items[].strike_price` | string | 行權價（數字字符串，實際價格） |
| `chains[].items[].call_pain` | string | 該行權價下 Call 期權痛點價值（數字字符串，按標的幣種計價） |
| `chains[].items[].put_pain` | string | 該行權價下 Put 期權痛點價值（數字字符串，按標的幣種計價） |
| `chains[].items[].total_pain` | string | 該行權價下總痛點價值（`call_pain + put_pain`，數字字符串） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "update_time": 1795269725000,
    "chains": [
      {
        "strike_date": "2026-11-20",
        "left_day": -2,
        "max_pain_strike": "340",
        "items": [
          {
            "strike_price": "100",
            "call_pain": "0",
            "put_pain": "8568022000",
            "total_pain": "8568022000"
          },
          {
            "strike_price": "105",
            "call_pain": "5000",
            "put_pain": "8343033000",
            "total_pain": "8343038000"
          }
        ]
      },
      {
        "strike_date": "2026-11-23",
        "left_day": 1,
        "max_pain_strike": "355",
        "items": [
          {
            "strike_price": "270",
            "call_pain": "0",
            "put_pain": "180160750",
            "total_pain": "180160750"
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
| -3 | invalid_parameter | `code` 格式不合法、`expire_time` 日期格式錯誤或 `index_option_type` / `filter_standard` / `only_max_pain` 取值不在允許範圍內 |
| -7 | invalid_symbol | `code` 在證券庫中不存在 |
| -8 | unsupported | 僅支持 HK / US / JP 市場，其他市場或不支持的品類返回該錯誤 |
| -9 | permission_denied | 未登錄或無對應市場實時行情權限 |
| -11 | rate_limited | 觸發接口限頻，可按 `Retry-After` 響應頭等待後再次請求 |
