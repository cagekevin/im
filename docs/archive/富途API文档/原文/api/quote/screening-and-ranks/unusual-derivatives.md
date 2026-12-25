---
title: 衍生品異動摘要
sidebar_position: 33
---

# 衍生品異動摘要

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/unusual/derivatives`

獲取單隻標的近 N 個自然日的港股牛熊證街貨比例與分佈，以及期權大單、波動率、量價、情緒與組合信號異動摘要。僅支持 `HK`、`US`、`SH`、`SZ`、`SG`、`JP` 市場，需登錄並具備對應市場實時行情權限；窗口內無異動時 `data.code` 為 `1`、`data.content` 為空字符串。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，僅支持 `HK`、`US`、`SH`、`SZ`、`SG`、`JP`，例：`HK.00700`、`US.TSLA`，最多 64 字節 |
| `analysis_dimensions` | string[] | 查詢 | 否 | 分析維度子集，最多 7 項，不傳表示全量；傳入多值時重複同名參數（如 `?analysis_dimensions=option_unusual&analysis_dimensions=option_volatility`），詳見下方取值 |
| `language_id` | integer | 查詢 | 否 | 返回結果語種，默認 `0`；取值：`0`（簡體中文）、`1`（繁體中文）、`2`（英文）、`4`（泰語）、`5`（日語） |
| `time_range` | integer | 查詢 | 否 | 回溯自然日天數，默認 `7`，最大 `365`；不傳或小於等於 `0` 時按 `7` 處理 |

**`analysis_dimensions` 取值**

| 取值 | 說明 |
| --- | --- |
| `warrant_ratio` | 港股牛熊證街貨比例異動 |
| `warrant_price_distribution` | 港股牛熊證街貨價格分佈異動 |
| `option_unusual` | 期權大單異動 |
| `option_volatility` | 期權波動率異動 |
| `option_volume_price` | 期權量價異動 |
| `option_sentiment` | 期權情緒異動 |
| `option_comprehensive` | 期權組合信號異動 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.TSLA/unusual/derivatives?time_range=7&language_id=0&analysis_dimensions=option_volatility" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `code` | integer | 業務狀態碼：`0` 表示窗口內有異動，`1` 表示窗口內無異動 |
| `message` | string | 狀態或提示文案；有異動時通常為 `"success"`，無異動時為提示文本；缺失時為 `null` |
| `time_range` | string | 展示用時間區間說明，如 `"近7个自然日"`（接口原樣返回簡體中文）；缺失時為 `null` |
| `content` | string | 異動摘要正文（按 `language_id` 返回對應語種文本）；無異動時為空字符串 `""`，缺失時為 `null` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "code": 0,
    "content": "[timestamp: 1795150800]\nIV等级与IV百分位数分别达到100和100%，隐含波动率处于近一年高位，期权时间价值显著提升，适宜卖出博弈波动率均值回归。",
    "message": "success",
    "time_range": "近7个自然日"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式非法、`time_range` 非整數或大於 `365`、`language_id` 不在允許枚舉內，或 `analysis_dimensions` 包含非法取值、逗號拼接或超過 7 項 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | 標的代碼不存在 |
| -8 | unsupported | 不支持的市場（僅支持 `HK`、`US`、`SH`、`SZ`、`SG`、`JP`） |
| -9 | permission_denied | 未登錄或缺少對應市場實時行情權限 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 數組參數 `analysis_dimensions` 需通過重複同名查詢參數傳入（如 `?analysis_dimensions=option_unusual&analysis_dimensions=option_volatility`），逗號分隔會被視為單個非法取值並返回 `-3`。
- 窗口內無異動時 `ret_code` 仍為 `0`，通過 `data.code == 1` 與 `data.content == ""` 區分。
