---
title: 訂閱與反訂閱
sidebar_position: 3
---

# 訂閱與反訂閱

客戶端完成 WebSocket 連接和登錄鑑權後，可以通過訂閱消息聲明需要接收的行情類型。訂閱成功後，服務端會在行情變化時按消息類型推送數據；不再需要某類數據時，應及時發送反訂閱消息釋放訂閱配額。

## 請求格式

訂閱和反訂閱請求都是 JSON 對象，通過已鑑權的 WebSocket 連接發送。

```json
{
  "id": "req-001",
  "action": "subscribe",
  "quote": ["US.AAPL", "HK.00700", "KR.005930"],
  "order_book": ["US.AAPL"],
  "ticker": ["US.AAPL"],
  "kline": [
    {
      "symbol": "US.AAPL",
      "period": "1m",
      "adjust": "none"
    }
  ]
}
```

## 字段說明

| 字段 | 類型 | 必填 | 說明 |
| --- | --- | --- | --- |
| `id` | string | 建議填寫 | 客戶端請求 ID。成功應答（`ret_code=0`）會在 `data.id` 回傳該字段；業務失敗應答（`ret_code!=0`）不攜帶 `id`。 |
| `action` | string | 是 | 操作類型：`subscribe`（訂閱）、`unsubscribe`（反訂閱）或 `remove_session`（註銷當前連接會話並清空其全部訂閱；註銷後需重連並重新鑑權才可再次訂閱）。 |
| `quote` | string[] | 否 | 訂閱或反訂閱基礎報價，每項為標的代碼，單次最多 400 項。 |
| `order_book` | string[] | 否 | 訂閱或反訂閱買賣盤，每項為標的代碼，單次最多 400 項。 |
| `ticker` | string[] | 否 | 訂閱或反訂閱逐筆成交，每項為標的代碼，單次最多 400 項。 |
| `kline` | object[] | 否 | 訂閱或反訂閱當前 K 線，每項由 `symbol`、`period`、`adjust` 組成，單次最多 400 項。 |

一次 `subscribe` 或 `unsubscribe` 請求可以同時包含多個行情類型；未出現或為空的字段表示本次請求不操作該類型。每次請求中，上述四個列表各自最多可傳 400 項。

## 操作類型

### subscribe

訂閱指定標的和行情類型。訂閱成功後，後續推送消息會通過同一條 WebSocket 連接返回。

```json
{
  "id": "sub-realtime-001",
  "action": "subscribe",
  "quote": ["US.NVDA", "US.AAPL"],
  "order_book": ["US.NVDA"],
  "ticker": ["US.NVDA"],
  "kline": [
    {
      "symbol": "US.NVDA",
      "period": "1m",
      "adjust": "none"
    },
    {
      "symbol": "US.NVDA",
      "period": "1D",
      "adjust": "forward_exclude_dividend"
    }
  ]
}
```

### unsubscribe

反訂閱指定標的和行情類型。反訂閱成功後，服務端不再為當前連接推送對應數據。切換標的、切換 K 線週期或僅關閉部分類型時，請使用 `unsubscribe` 精確傳入需退訂的已知標的和維度（傳入無法識別的標的代碼會整批返回 `ret_code=-3` `invalid_parameter`）：

```json
{
  "id": "unsub-kline-001",
  "action": "unsubscribe",
  "kline": [
    {
      "symbol": "US.NVDA",
      "period": "1m",
      "adjust": "none"
    }
  ]
}
```

### remove_session

註銷當前 WebSocket 會話並一次性清空其關聯的全部訂閱項。注意：`remove_session` 會使當前連接的 `session_id` 失效，之後在同一連接上繼續發送 `subscribe` 會返回 `ret_code=-3`（`error.code="invalid_session"`）；僅在準備關閉或銷毀當前連接會話時使用，保持連接繼續使用時請發送 `unsubscribe`：

```json
{
  "id": "clear-session-001",
  "action": "remove_session"
}
```

## 標的代碼與市場限制

訂閱請求使用統一標的代碼格式：`{market}.{code}`。常見示例：

| 市場 | 示例 | 說明 |
| --- | --- | --- |
| 港股 | `HK.00700` | 港股代碼通常保留前導 0。 |
| 美股 | `US.AAPL`、`US..SPX` | 美股股票或指數代碼（指數如 `US..SPX`）。 |
| 上證 / 深證 | `SH.600519`、`SZ.000001` | 滬深市場按交易所前綴區分。 |
| 北交所 | `BJ.830799` | 北交所市場。 |
| 新加坡 / 日本 | `SG.D05`、`JP.9984` | 新加坡與日本市場。 |
| 馬來西亞 / 韓國 | `BMS.1155`、`KR.005930` | 馬來西亞正股使用 `BMS` 前綴；韓股通常保留前導 0。 |
| 外匯 | `FX.EURUSD` | 外匯貨幣對（不支持 `order_book` 訂閱）。 |
| 加密貨幣 | `CC.BTC` | 僅支持綜合行情代碼。 |

能力與權限約束：

- **不支持訂閱的品類**：美股期貨期權、指定交易所的加密貨幣交易對（`CC` 僅支持綜合代碼如 `CC.BTC`）以及非標準事件合約。事件合約（`KS`）還需具備對應合約類別的權限。
- **美股實時行情權限**：美股常規報價、逐筆與 K 線推送需具備美股實時行情權限（`LV1` 及以上，含 Nasdaq Basic、UTP 及深度檔位）；僅延時或無權限（`NONE`）不支持訂閱。
- **港股檔位**：港股正股買賣盤需要 `LV2`（10 檔）或 `SF`（40 檔）權限，且二者均會同時推送衍生經紀隊列 `BROKER_QUEUE`；`LV1` 不提供買賣盤。港股期貨和港股期權的逐筆成交需要 `LV2` 及以上權限。
- **各市場買賣盤推送檔位**：美股正股 `LV1`/`LV2`（UTP）推 1 檔，`LV3`（TotalView / Arca）單所各最多 60 檔，夜盤時段固定 1 檔；美股期權 `LV1` 1 檔；美股期貨需所屬交易所（CME、CBOT、COMEX 或 NYMEX）`LV2` 權限（最多 10 檔）；港股期權與期貨 `LV1` 1 檔、`LV2` 10 檔；A 股正股 `LV1` 5 檔；日本股票需 `LV2`（10 檔）或 `LV3`（40 檔）；新加坡股票 `LV1` 3 檔、`LV2` 5 檔；馬來西亞正股（`BMS`）`LV1` 3 檔、`LV2` 5 檔、`LV3` 10 檔；韓國正股（`KR`）`LV1` 1 檔、`LV2` 5 檔；加密貨幣（`CC`）與事件合約（`KS`）最多 40 檔。
- **不支持買賣盤（`order_book`）推送的品類**：A 股指數、澳大利亞股票（`AU`）、新加坡期貨、日本期貨和期權、馬來西亞期貨（`BMD` / 馬來西亞期貨合約）、外匯（`FX`）及全球指數（`GI`）。
- **增量流覆蓋範圍**：加拿大股票（`CA`）、全球指數（`GI`）、新加坡期貨、日本期貨與日本期權當前通過訂閱准入並佔用配額，但尚未接入增量推送流（僅可能返回首幀靜態快照）。

## K 線參數

`kline` 列表中的每一項表示一個 K 線訂閱維度：同一標的的不同週期、不同復權方式是不同訂閱。

```json
{
  "symbol": "US.AAPL",
  "period": "1m",
  "adjust": "none"
}
```

| 字段 | 類型 | 必填 | 說明 |
| --- | --- | --- | --- |
| `symbol` | string | 是 | 標的代碼，例如 `US.AAPL`。 |
| `period` | string | 是 | K 線週期。 |
| `adjust` | string | 否 | 復權方式。未填寫或傳空字符串時按 `none` 處理。 |

### 支持的週期

| 週期 | 說明 |
| --- | --- |
| `1m` / `3m` / `5m` / `10m` / `15m` / `30m` / `60m` / `120m` / `180m` / `240m` | 分鐘 K 線 |
| `1D` / `1W` / `1M` / `1Q` / `1Y` | 日 / 周 / 月 / 季 / 年 K 線（請求時亦兼容小寫別名 `1d`、`1w`、`1mo`、`1q`、`1y`） |

- 美股盤前盤後使用上述分鐘週期加 `_ba` 後綴，例如 `1m_ba`、`5m_ba`。
- 美股夜盤使用上述分鐘週期加 `_ovn` 後綴，例如 `1m_ovn`、`5m_ovn`，僅限美股標的。
- 港股暗盤支持 `1m_dt`、`3m_dt`、`5m_dt`。

### 復權方式

| 值 | 說明 |
| --- | --- |
| `none` | 不復權。 |
| `forward_exclude_dividend` | 前復權（不包含現金分紅調整）。 |
| `forward` | 兼容別名，等效於 `forward_exclude_dividend`（推送消息中的 `data.adjust` 統一返回 `forward_exclude_dividend`）。 |

港股、美股、A 股、新加坡、日本、馬來西亞（`BMS`）、韓國和澳大利亞的適用股票支持前復權。期貨和期權須使用 `none`。推送不提供包含現金分紅調整的 K 線（`forward_include_dividend`）。

## 應答格式

成功時，頂層 `ret_code` 為 `0`，`data.id` 回傳請求 ID。批量訂閱還應檢查頂層可選數組 `skipped`：當部分標的不支持或無權限時，服務端按 `quote`、`order_book`、`ticker`、`kline` 各列表分別校驗並追加 `{code, reason}`（`unsupported` 或 `permission_denied`，同一代碼在部分類型被拒時仍可能在其他類型訂閱成功）；所有目標均被跳過時返回 `-8` 或 `-9` 錯誤。

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "id": "sub-realtime-001",
    "code": 0,
    "message": ""
  },
  "skipped": [
    {
      "code": "AU.BHP",
      "reason": "unsupported"
    }
  ]
}
```

失敗時根據 `ret_code` 和 `error.code` 處理，詳見[錯誤碼](./error-codes)。

## 行為說明

### 訂閱冪等性與多類型訂閱

客戶端可以把同一連接對同一訂閱項的重複訂閱視為冪等操作，多次訂閱同一項只佔用 1 個配額；但仍建議在本地維護訂閱清單，僅在變化時發送請求。同一個標的可以同時訂閱 `quote`、`order_book`、`ticker` 和多個 `kline` 維度，推送消息按 `type` 區分，不保證跨類型到達順序。

### 首次快照推送

連接新增 `quote` 或 `order_book` 訂閱項時，服務端會嘗試推送當前快照。新增任何類型的訂閱項時，服務端也會嘗試推送對應市場的 `MARKET_STATE` 快照。具備 `LV2` 或 `SF` 權限的港股買賣盤訂閱還可能同時收到 `BROKER_QUEUE` 消息。即使訂閱成功，也可能因當前無快照而不推送首幀；重複訂閱已生效的訂閱項不會再次觸發首幀推送。`TICKER` 和 `KLINE` 不補發歷史逐筆或歷史 K 線，需要歷史或首屏完整數據時請調用對應 REST 接口。

### 衍生推送類型

客戶端請求字段只需要關注可訂閱類型：`quote`、`order_book`、`ticker`、`kline`。以下推送類型由服務端根據已訂閱能力、市場和權限推送，不需要額外傳入訂閱字段：

| 推送類型 | 說明 |
| --- | --- |
| `BROKER_QUEUE` | 經紀隊列，在訂閱港股 `order_book` 且具備 `LV2` 或 `SF` 權限時由服務端推送。 |
| `MARKET_STATE` | 市場狀態，表示市場維度交易狀態，不綁定單一標的。 |

### 斷線重連與配額釋放

WebSocket 連接斷開後，原訂閱不會自動恢復。重連後需重新鑑權，並根據本地狀態重新發送訂閱請求，必要時調用 REST 實時行情接口補齊數據。

離開頁面、切換標的或不再需要某類數據且仍需複用當前連接時，應主動發送 `unsubscribe`；僅在準備銷毀整個連接會話時才發送 `remove_session` 或關閉連接。同一賬號在多個連接上的訂閱共同影響賬號級配額，具體佔用規則見[頻率與配額](./rate-limit)。
