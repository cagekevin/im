---
title: 組合期權詢價
sidebar_position: 9
---

# 組合期權詢價

<Badge type="info" text="POST" /> `/api/v1.0/quote/combo-option-quote`

根據調用方提供的組合腿（合約代碼、買賣方向與數量）批量查詢最多 20 組期權組合的實時報價。支持美股與港股期權合約，需要登錄且具備對應市場實時權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `combo_list` | object[] | 請求體 | 是 | 組合列表，每次 1~20 組；同組腿須屬於同一市場，美股備兌可附帶 1 條標的正股腿，港股不支持正股腿 |
| `combo_list[].legs` | object[] | 請求體 | 是 | 組合腿列表，每組至少包含 1 條期權合約腿 |
| `combo_list[].legs[].code` | string | 請求體 | 是 | 腿代碼，格式 `MARKET.CODE`，不超過 64 字節，如 `US.AAPL261127C280000` 或 `US.AAPL` |
| `combo_list[].legs[].side` | string | 請求體 | 是 | 買賣方向：`BUY`（買）或 `SELL`（賣），須由調用方顯式指定 |
| `combo_list[].legs[].quantity` | integer | 請求體 | 是 | 數量，正整數（最小 1）；期權為張數，正股為股數 |

## 請求示例

```bash
curl -s -X POST "https://webapi.futunn.com/api/v1.0/quote/combo-option-quote" \
  -H "Authorization: Bearer <AccessToken>" \
  -H "Content-Type: application/json" \
  -d '{"combo_list":[{"legs":[{"code":"US.AAPL261127C280000","side":"BUY","quantity":1}]}]}'
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `quote_list` | object[] | 各有效組合的詢價結果列表 |
| `quote_list[].rsp_code` | integer | 單組詢價結果碼，`0` 表示成功，非 `0` 表示該組詢價失敗 |
| `quote_list[].legs` | object[] | 回顯的請求腿列表 |
| `quote_list[].legs[].code` | string | 腿代碼 |
| `quote_list[].legs[].side` | string | 買賣方向，統一歸一化為大寫 `BUY` 或 `SELL` |
| `quote_list[].legs[].quantity` | integer | 數量，正整數 |
| `quote_list[].price` | number | 組合市價（實際價格）；不可用時省略 |
| `quote_list[].bid_price` | number | 買一價（實際價格，跨方向組合可能為負數）；無買盤報價時省略 |
| `quote_list[].ask_price` | number | 賣一價（實際價格）；無賣盤報價時省略 |
| `quote_list[].bid_volume` | number | 買一量；不可用時省略 |
| `quote_list[].ask_volume` | number | 賣一量；不可用時省略 |
| `quote_list[].volume` | integer | 組合成交量；不可用時省略 |
| `quote_list[].turnover` | number | 組合成交額（實際金額，按標的幣種計價）；不可用時省略 |
| `quote_list[].last_close_price` | number | 昨收價（實際價格）；不可用時省略 |

### 跳過標的（頂層 skipped）

混合批量請求中，無實時權限或屬於不支持市場的組合會整組剔除，並將其腿代碼記錄在頂層 `skipped` 數組中；全部組合均有效時不返回該字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `skipped[].code` | string | 被剔除組合中的腿代碼 |
| `skipped[].reason` | string | 剔除原因：`permission_denied`（無實時行情權限）或 `unsupported`（不支持的市場或品類） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "quote_list": [
      {
        "rsp_code": 0,
        "legs": [
          {
            "code": "US.AAPL261127C280000",
            "side": "BUY",
            "quantity": 1
          }
        ],
        "price": 66.15,
        "bid_price": 62.6,
        "ask_price": 65.1,
        "bid_volume": 8,
        "ask_volume": 49,
        "volume": 52,
        "turnover": 350071,
        "last_close_price": 69.7162
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 請求體不合法、`combo_list` 數量不在 1~20、腿字段缺失、同組市場不一致、含多條正股腿或缺少期權腿 |
| -7 | invalid_symbol | 腿代碼在證券庫中不存在 |
| -8 | unsupported | 港股包含正股腿，或全部組合均屬於不支持的市場（僅支持 US 與 HK）或不支持品類 |
| -9 | permission_denied | 未登錄，或請求內全部有效組合均無對應市場實時期權行情權限 |
| -11 | rate_limited | 觸發接口限頻，可按 `Retry-After` 響應頭等待後再次請求 |

## 說明

- 本接口不返回 Greeks、IV、盈虧平衡點及 OHLC 字段；如需計算盈虧平衡點與盈利概率，請調用組合期權盈虧分析接口。
- 買賣方向 `side` 須由調用方顯式指定，接口不會根據策略類型自動推斷。
