---
title: 熱門搜索股票
sidebar_position: 14
---

# 熱門搜索股票

<Badge type="info" text="GET" /> `/api/v1.0/quote/search-hot-stocks`

獲取全市場實時熱門搜索標的排行列表，單次最多返回 50 條。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `market` | string | 查詢 | 否 | 市場過濾參數，支持 `HK`、`US`、`CN`、`SG`、`JP`、`AU`、`CA`、`MY`；默認 `US` |
| `count` | integer | 查詢 | 否 | 返回條數，默認 10，支持 1~50 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/search-hot-stocks?market=US&count=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 熱門搜索標的列表；無數據時為空數組 |
| `items[].code` | string | 帶市場前綴的標的代碼，如 `US.NVDA`、`HK.00700` |
| `items[].market` | string | 所屬市場前綴，如 `US`、`HK` |
| `items[].name` | string | 標的英文名稱 |
| `items[].sc_name` | string | 標的簡體中文名稱 |
| `items[].tc_name` | string | 標的繁體中文名稱 |
| `items[].sec_type` | string | 證券類型，如 `STOCK`、`ETF`、`IDX`、`PLATE`、`WARRANT`、`DRVT`、`FUTURE`，詳見[命名詞典](../naming-dictionary#stock-type) |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "code": "US.NVDA",
        "market": "US",
        "name": "NVIDIA",
        "sc_name": "英伟达",
        "sec_type": "STOCK",
        "tc_name": "英偉達"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數不合法，例如 `market` 不在支持列表中或 `count` 超出 1~50 |
| -5 | backend_biz_error / internal_error | 服務端異常或請求超時 |
| -11 | rate_limited | 請求超過限頻策略 |
