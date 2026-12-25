---
title: 查詢行情權限
sidebar_position: 17
---

# 查詢行情權限

<Badge type="info" text="GET" /> `/api/v1.0/quote/permissions`

查詢當前已認證用戶在各市場、各品類的實時行情權限、美股深檔盤口開通狀態，以及訂閱與歷史 K 線的總額度上限。無分頁。

## 請求參數

本接口無需請求參數。通過認證憑證識別當前用戶（須具備 `quote:read` 授權或 AppKey 簽名，詳見[快速開始](../../overview/getting-started)）。

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/permissions" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `uid` | integer | 當前認證用戶 UID |
| `updated_at` | integer | 權限快照更新時間，Unix 秒時間戳 |
| `from_cache` | boolean | 是否命中緩存 |
| `open_api_granted` | boolean | 是否具備 OpenAPI 授權；未授權或訂閱與歷史 K 線總額度均為 0 時為 `false` |
| `quotas` | object | 賬號靜態總額度上限 |
| `quotas.sub_limit` | integer | 訂閱總額度上限（非剩餘額度） |
| `quotas.history_kline_limit` | integer | 歷史 K 線總額度上限（非剩餘額度） |
| `us_lv2_books` | object | 美股深檔盤口開通狀態 |
| `us_lv2_books.nasdaq_totalview` | boolean | Nasdaq TotalView 深檔盤口是否開通 |
| `us_lv2_books.arca` | boolean | NYSE Arca 深檔盤口是否開通 |
| `markets` | object[] | 按市場分組的權限項列表（含等級為 `NONE` 的項），當前包含 `HK`、`US`、`CN`、`SG`、`JP`、`MY`、`CC`、`KS`、`KR`、`AU`、`CA`、`GI` |
| `markets[].market` | string | 權限市場代碼（不同於行情標的前綴，如 `CN` 涵蓋 `SH`/`SZ`/`BJ`，`MY` 對應 `BMS`） |
| `markets[].items` | object[] | 當前市場的細分權限項列表 |
| `markets[].items[].key` | string | 權限點位標識（共 31 項），完整取值見[命名詞典](../naming-dictionary#quote-permissions) |
| `markets[].items[].category` | string | 品類代碼：`stock`（證券）、`option`（期權）、`future`（期貨）、`index`（指數）、`otc`（場外證券）、`overnight`（夜盤）、`future_option`（期貨期權）、`crypto`（加密貨幣）、`event_contract`（事件合約） |
| `markets[].items[].exchange` | string | 交易所代碼（`CME`/`CBOT`/`NYMEX`/`COMEX`/`CBOE`/`OTC`/`SH`/`SZ`/`BJ`）；不適用時省略，不返回空串或 `null` |
| `markets[].items[].level` | string | 統一展示等級：`NONE`、`LV1`、`LV2`、`LV3`、`SF`；非盤口檔數，`NONE` 表示無可用實時行情授權 |

`cn_bj` 顯示北交所的單項權限。北交所（`BJ`）即時行情、買賣盤及訂閱要求 `cn_sh` 或 `cn_sz` 至少一項為 `LV1`。僅有 `cn_bj` 為 `LV1` 時無法使用這些服務。

## 響應示例

以下為脫敏示例，UID `10001` 為虛構值，僅展示兩個市場的部分權限項（實際返回全部 12 個市場分組）。

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "uid": 10001,
    "updated_at": 1795408052,
    "from_cache": true,
    "open_api_granted": true,
    "quotas": {
      "sub_limit": 2000,
      "history_kline_limit": 2000
    },
    "us_lv2_books": {
      "nasdaq_totalview": true,
      "arca": true
    },
    "markets": [
      {
        "market": "HK",
        "items": [
          {
            "key": "hk_stock",
            "category": "stock",
            "level": "SF"
          },
          {
            "key": "hk_option",
            "category": "option",
            "level": "LV2"
          }
        ]
      },
      {
        "market": "CN",
        "items": [
          {
            "key": "cn_sh",
            "category": "stock",
            "exchange": "SH",
            "level": "LV1"
          },
          {
            "key": "cn_sz",
            "category": "stock",
            "exchange": "SZ",
            "level": "LV1"
          },
          {
            "key": "cn_bj",
            "category": "stock",
            "exchange": "BJ",
            "level": "NONE"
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
| -3 | `missing_uid` | 缺少已認證用戶身份 |
| -9 | `permission_denied` | 當前訪問策略拒絕 |
| -11 | `rate_limited` | 請求頻率超出限制；若返回 `Retry-After`，按其秒數退避 |
| -13 | `quota_unavailable` | 權限或限頻依賴暫時不可用 |

## 說明

- `level` 取值（`NONE`、`LV1`、`LV2`、`LV3`、`SF`）是跨市場統一的展示等級，不能直接推導盤口檔數；延時權限也會映射為 `NONE`。
- 沒有 OpenAPI 授權或訂閱與歷史 K 線總額度均為 `0` 時，接口仍返回 `ret_code=0`，但 `open_api_granted=false`、總額度為 `0`、全部權限項為 `NONE`；依賴服務異常時會直接返回錯誤，不會僞裝成無權限。
- 完整市場、品類、交易所及權限點位列表見[命名詞典](../naming-dictionary#quote-permissions)；查看已用額度請調用[查詢歷史 K 線額度](./quota-history-kline)與[查詢訂閱額度](./quota-subscription)。
