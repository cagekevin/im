---
title: 高管背景
sidebar_position: 3
---

# 高管背景

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/company/executive-background`

獲取指定高管的詳細背景簡介（優先返回英文，缺英文時回退數據商原文）。查詢前須先通過[公司高管](./company-executives)獲取準確的 `leader_name`，匹配不到或無背景數據時返回 `-10 no_data`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，如 `HK.00700`、`US.AAPL` |
| `leader_name` | string | 查詢 | 是 | 高管姓名，須嚴格相等於公司高管接口返回的 `leader_name` 字段（HK/A 股多為中文如 `马化腾`，US 等含稱謂前綴如 `Mr. John Ternus`）；請勿傳入 `display_leader_name`，最長 100 字節 |

## 請求示例

```bash
curl -s -G "https://webapi.futunn.com/api/v1.0/quote/US.AAPL/company/executive-background" \
  --data-urlencode "leader_name=Mr. John Ternus" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `brief_background` | string | 高管背景簡介長文本（優先英文，缺英文時回退數據商原文） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "brief_background": "On April 17, 2026, the Board appointed John Ternus, Apple's Senior Vice President of Hardware Engineering, as Chief Executive Officer and a member of the Board, in each case effective September 1, 2026. Mr. Ternus, 50, joined Apple's Product Design team in 2001, has been a vice president of Hardware Engineering since 2013 and assumed his current position in 2021."
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 缺少必填參數 `leader_name`、`leader_name` 超過 100 字節或 `symbol` 格式非法 |
| -7 | invalid_symbol | 標的代碼不存在或未在證券庫中匹配到 |
| -8 | unsupported | 不支持的市場前綴 |
| -10 | no_data | `leader_name` 未匹配到高管或無背景資料 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 支持市場：HK / US / SH / SZ / BJ / SG / JP / CA / AU / KR / MY（`BMS.*`）。
- 支持品類：正股等公司類標的。
- 單次僅查詢一名高管，且 `leader_name` 必須與公司高管接口返回的 `leader_name` 完全一致。
