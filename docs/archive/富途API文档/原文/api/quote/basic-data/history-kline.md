---
title: 歷史 K 線
sidebar_position: 5
---

# 歷史 K 線

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/history-kline`

查詢歷史 K 線：不傳 `start` 時按數量向更早時間翻頁，傳入 `start` 時按區間向更晚時間翻頁。支持股票、ETF、指數、期貨、期權、外匯及數字貨幣等品類；優先股、SPAC、可轉債及牛熊證等不支持品類返回空 `kline_list`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，例如 `US.FUTU`、`HK.00700`（最多 128 字節） |
| `start` | string | 查詢 | 否 | 起點（含）：市場當地日期 `YYYY-MM-DD`，或僅限秒級和分鐘 K 線的帶時區 RFC3339 整秒時間。省略時按 `num` 向更早時間查詢 |
| `end` | string | 查詢 | 否 | 終點：`YYYY-MM-DD` 或秒級和分鐘 K 線的帶時區 RFC3339 整秒時間。僅傳日期時，秒級和分鐘 K 線截止到該日 `00:00`，不含該日；日 K 及以上包含結束日。區間查詢每頁必傳，不傳 `start` 時可用非零 `next_time` 或有效 `page_token` 代替 `end` |
| `next_time` | integer | 查詢 | 否 | 原樣回傳上頁 `data.next_time`（Unix 毫秒，默認 `0` 表示不用）。未傳 `start` 時非零值優先於 `end`；傳入 `start` 時僅推進區間起點，不替代 `end`；區間遊標須為整秒，晚於 `start` 且不晚於 `end` |
| `ktype` | integer | 查詢 | 否 | K 線類型，默認 `2`（日 K）：分鐘及以上 `1`=1分、`2`=日、`3`=周、`4`=月、`5`=年、`6`=5分、`7`=15分、`8`=30分、`9`=60分、`10`=3分、`11`=季、`14`=120分、`15`=240分、`26`=10分、`29`=180分；秒級 `101`=1s、`105`=5s、`110`=10s、`115`=15s、`130`=30s、`145`=45s（期權僅支持 `110`/`115`/`130`），詳見[命名詞典](../naming-dictionary#ktype) |
| `autype` | integer | 查詢 | 否 | 復權類型：`0`=不復權、`1`=前復權（默認，含股息；日股為不含股息）、`2`=後復權（含股息；日股為不含股息），詳見[命名詞典](../naming-dictionary#autype) |
| `num` | integer | 查詢 | 否 | 返回的 K 線條數，默認 370，範圍 1–370（在未傳 `start` 時生效） |
| `extended_time` | integer | 查詢 | 否 | 盤前盤後與夜盤開關：`0`=默認不含、`1`=含盤前盤後（美股秒 K 與分 K）、`2`=含夜盤（美股秒 K 與分 K） |
| `pred_side` | integer | 查詢 | 否 | 僅事件合約使用：`0`=按 `symbol` 原樣查詢（默認）、`1`=解析到 YES 子合約、`2`=解析到 NO 子合約；已帶 `.YES`/`.NO` 後綴時仍以 `pred_side` 為準，其他品類忽略 |
| `page_token` | string | 查詢 | 否 | 上頁的 `pagination.next_page_token`（48 位小寫十六進制字符串，有效期 15 分鐘）；首頁省略或傳空串。區間續頁仍須保留原 `start` 和 `end` |

日期用 `YYYY-MM-DD`，按標的市場當地時區解析。僅秒級和分鐘 K 線還支持精確到整秒的 RFC3339 時間，必須帶 `Z` 或 `±HH:MM`，例如 `2026-11-09T09:30:00-05:00`；查詢字符串中的 `+` 需編碼為 `%2B`。傳入 `start` 時必須同時傳 `end`，兩端格式一致且 `start <= end`。日期、時間或邊界無效時返回 `-3 invalid_parameter`。

## 請求示例

按日期查詢 `US.QQQ` 在 2026-11-09 的 1 分鐘 K 線，傳 `ktype=1&start=2026-11-09&end=2026-11-10`。起止日期相同會返回空的分鐘 K 線列表；日 K（`ktype=2`）則包含結束日。

只查詢其中一段時間，可傳 `ktype=1&start=2026-11-09T09:30:00-05:00&end=2026-11-09T11:30:00-05:00`。若 `pagination.has_more=true`，保留該查詢串，追加 `page_token`（取 `pagination.next_page_token`）或 `next_time`（取 `data.next_time`）。

以下請求則省略 `start`，從結束日向更早時間查詢日 K：

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.00700/history-kline?end=2026-11-23&ktype=2&num=120" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `kline_list` | object[] | K 線列表（按時間升序排列；無數據或不支持品類時為空數組） |
| `kline_list[].time_key` | integer | K 線時間，Unix 毫秒時間戳 |
| `kline_list[].date` | integer | K 線日期 `YYYYMMDD`（分 K 為所屬交易日，日 K 及以上為當地日曆日期） |
| `kline_list[].time_zone` | integer | 該條 K 線所在市場相對 UTC 的小時偏移，例如港股/A 股/新加坡為 8，美東夏令時為 -4、標準時為 -5，日股/韓股為 9，澳東夏令時為 11 |
| `kline_list[].open` | number | 開盤價 |
| `kline_list[].close` | number | 收盤價 |
| `kline_list[].high` | number | 最高價 |
| `kline_list[].low` | number | 最低價 |
| `kline_list[].volume` | integer | 成交量（股）；若 `volume_precision` 大於 0，真實成交量需除以 `10^volume_precision` |
| `kline_list[].turnover` | number | 成交額 |
| `kline_list[].last_close` | number | 昨收價 |
| `kline_list[].pe_ratio` | number | 市盈率（PE），無數據時為 0 |
| `kline_list[].turnover_rate` | number | 換手率（小數比率，如 `0.00539` 表示 `0.539%`） |
| `kline_list[].change_rate` | number | 相對昨收價的漲跌幅（百分數，`-3.156` 表示 `-3.156%`） |
| `kline_list[].open_interest` | integer | 持倉量（僅期貨和期權返回，其他品類為 0 或省略） |
| `kline_list[].settle_price` | number | 結算價，僅對期貨和期權（日 K 及以上）有結算意義；其他品類返回非結算參考值，部分週期省略 |
| `kline_list[].implied_volatility` | number | 隱含波動率（百分數，僅期權返回，其他品類為 0 或省略） |
| `kline_list[].name` | string | 標的英文名稱 |
| `kline_list[].sc_name` | string | 標的簡體中文名稱 |
| `kline_list[].tc_name` | string | 標的繁體中文名稱 |
| `next_time` | integer | 下一頁遊標（Unix 毫秒），有下一頁時返回。按數量查詢時為本頁最早 K 線時間減 1 秒；按區間查詢時為服務端第一個尚未返回的數據點時間（Unix 秒轉毫秒），無需自行加減 |
| `volume_precision` | integer | 成交量精度 `n`；`kline_list[].volume` 已放大 `10^n` 倍，需自行除以 `10^n` 還原真實成交量（股票/ETF/期貨/期權一般為 0，加密資產等特殊品類可能大於 0） |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `has_more` | boolean | 是否還有下一頁。按數量查詢時指更早的數據；按區間查詢時指區間內還有未返回的後續數據。為 `false` 時停止翻頁 |
| `next_page_token` | string | 下一頁續頁令牌，僅在啓用歷史額度保護、當前頁非空且 `has_more=true` 時返回；15 分鐘內有效，單個令牌最多使用 5 次 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "kline_list": [
      {
        "change_rate": -3.1561461794019934,
        "close": 466.4,
        "date": 20260603,
        "high": 484,
        "implied_volatility": 0,
        "last_close": 481.6,
        "low": 461.6,
        "name": "TENCENT",
        "open": 484,
        "open_interest": 0,
        "pe_ratio": 17.083,
        "sc_name": "腾讯控股",
        "settle_price": 466.4,
        "tc_name": "騰訊控股",
        "time_key": 1780416000000,
        "time_zone": 8,
        "turnover": 22994821512,
        "turnover_rate": 0.00539,
        "volume": 49104320
      }
    ],
    "next_time": 1780415999000,
    "volume_precision": 0
  },
  "pagination": {
    "has_more": true
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 缺少必需的結束邊界，類型或枚舉無效，`start > end`、起止格式不一致、日期或時間無效，或 RFC3339 時間缺少時區、帶小數秒、用於非秒級和非分鐘 K 線 |
| -3 | invalid_page_token | 續頁令牌無效、過期、未登錄使用 `page_token`、查詢參數與令牌不一致或 `next_time` 不匹配 |
| -6 | internal_error | 響應轉換失敗，例如服務端指示還有下一頁但缺少有效的時間遊標 |
| -7 | invalid_symbol | 標的代碼格式合法但未找到對應證券 |
| -8 | unsupported | 市場前綴不在支持範圍內，或未啓用歷史續頁策略時已登錄用戶傳入 `page_token` |
| -9 | permission_denied | 當前訪問策略拒絕 |
| -11 | rate_limited | 請求過於頻繁（按 `Retry-After` 秒數退避），或單個 `page_token` 重放超過 5 次、無效遊標請求過於頻繁 |
| -11 | history_quota_busy | 同標的新請求正在預佔額度，1 秒後再次請求 |
| -12 | history_quota_exceeded | 新標的或新期權鏈的歷史額度已用盡 |
| -13 | quota_unavailable | 權限、額度或限頻服務暫不可用 |

## 說明

- **時區**：純日期按市場當地時區解析；RFC3339 時間按所帶時區解析。返回的 `time_zone` 為相對 UTC 的整數小時偏移，`time_key` 為 Unix 毫秒時間戳。
- 省略 `start`：從 `end` 向更早時間取 `num` 根（默認 370，範圍 1–370）。續頁時 `next_time` 指向更早一頁的結束邊界；傳入有效 `page_token` 時可省略 `end`。
- 傳入 `start`：服務端按區間模式（`data_range_type=1`，不是請求參數）從早到晚翻頁。續頁時保留原始 `start` 和 `end`，遊標僅推進查詢起點，終點不變。`num` 不限制區間頁大小，不要按固定條數判斷是否還有下一頁。
- 當 `pagination.has_more=true` 時，優先將 `pagination.next_page_token` 原樣傳給 `page_token`；未返回令牌時，將 `data.next_time` 原樣傳給 `next_time`。若同時傳入兩者，遊標必須與令牌一致。`pagination.has_more=false` 時停止；不要重用上一頁的遊標重複請求。
- **額度規則**：啓用歷史額度保護且已登錄時，首次返回非空數據佔用 1 個額度（默認保留 7 天，重複讀取不延期，失敗或空結果不扣減；普通池按標的去重，期權池按市場+標的+到期日獨立去重）。詳見[歷史 K 線額度查詢](./quota-history-kline)。
- **令牌**：有效期 15 分鐘，綁定當前用戶、標的及 `start`、`ktype`、`autype`、`num`、`extended_time`、`pred_side`。區間查詢還綁定 `end`，續頁須保持原值；按數量倒查不綁定 `end`，可省略。令牌僅豁免歷史 K 線首請求限頻。
