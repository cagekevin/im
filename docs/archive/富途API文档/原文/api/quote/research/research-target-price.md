---
title: 分析師目標價
sidebar_position: 58
---

# 分析師目標價

<Badge type="info" text="GET" /> `/api/v1.0/quote/{code}/research/target-price`

獲取單個標的的分析師目標價區間（最高、平均、最低）及預測覆蓋人數。當該標的無目標價覆蓋（如 ETF）時，`data` 返回空對象 `{}`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `code` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`，例如 `US.AAPL`、`HK.00700` |
| `need_plot` | boolean | 查詢 | 否 | 預留參數，默認 `false`；當前響應固定僅返回目標價彙總字段，不包含曲線明細 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.AAPL/research/target-price" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `highest` | number | 最高目標價（按報告幣種計價的實際價格）；標的無目標價數據時省略 |
| `average` | number | 平均目標價（按報告幣種計價的實際價格）；標的無目標價數據時省略 |
| `lowest` | number | 最低目標價（按報告幣種計價的實際價格）；標的無目標價數據時省略 |
| `analyst_count` | integer | 給出目標價預測的分析師人數；標的無目標價數據時省略 |
| `update_time` | integer | 更新時間，Unix 微秒時間戳；標的無目標價數據時省略 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "analyst_count": 24,
    "average": 355.4,
    "highest": 425,
    "lowest": 261,
    "update_time": 1795386633000000
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `code` 格式非法或 `need_plot` 非布爾值 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | 標的代碼不存在 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 獲取近 1~24 個月目標價歷史曲線，請調用 `/api/v1.0/quote/{code}/research/target-plot`。
