---
title: 產業鏈節點分析
sidebar_position: 25
---

# 產業鏈節點分析

<Badge type="info" text="GET" /> `/api/v1.0/quote/industrial-chain/node-detail`

查詢產業鏈葉子或二級節點的景氣評級、四維定量評分與鏈內分位、定性分析、AI 解讀及最多 4 條相關股票預覽。一級中間節點沒有分析詳情。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `node_id` | integer | 查詢 | 是 | 葉子或二級節點 ID（正整數），來自產業鏈詳情 `nodes` |
| `chain_id` | integer | 查詢 | 否 | 節點所屬產業鏈 ID（正整數）；不傳時按 `node_id` 定位所屬鏈，響應中 `chain_id` 為 `null` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/industrial-chain/node-detail?chain_id=9620002&node_id=9700029" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `node_id` | integer | 請求的節點 ID |
| `chain_id` | integer | 請求的產業鏈 ID；未傳時為 null，不推斷所屬鏈 |
| `node_prosperity` | object | 節點景氣評級；無數據時為 null |
| `node_prosperity.band` | string | 景氣檔位：`BOOMING`、`EXPANDING`、`STABLE`、`SUBDUED` 或 `UNSPECIFIED`（未評級） |
| `node_prosperity.score` | number | 景氣分，範圍 0~100，精度 0.01；未評級或缺失時為 null，有效 0 分保留 |
| `quantitative` | object | 定量四維評分及各維鏈內分位；缺失對象時為 null |
| `quantitative.demand_score` | number | 需求強度分，範圍 0~100，精度 0.01；缺失時為 null |
| `quantitative.supply_score` | number | 供應能力分，範圍 0~100，精度 0.01；缺失時為 null |
| `quantitative.outlook_score` | number | 前瞻指數分，範圍 0~100，精度 0.01；缺失時為 null |
| `quantitative.concentration` | number | 市場集中度分，範圍 0~100，精度 0.01；缺失時為 null |
| `quantitative.demand_rank_pct` | number | 需求強度處於鏈內前 X%，如 `6.89` 表示前 `6.89%`；缺失時為 null |
| `quantitative.supply_rank_pct` | number | 供應能力處於鏈內前 X%（0~100）；缺失時為 null |
| `quantitative.outlook_rank_pct` | number | 前瞻指數處於鏈內前 X%（0~100）；缺失時為 null |
| `quantitative.concentration_rank_pct` | number | 市場集中度處於鏈內前 X%（0~100）；缺失時為 null |
| `products` | object[] | 相關股票預覽，通常最多 4 條；數據源未提供時為空數組，顯式返回 null 時為 null |
| `products[].code` | string | 標的代碼；未識別時為空串 |
| `products[].name` | string | 標的名稱；未識別時為空串 |
| `products[].change_ratio` | number | 漲跌幅（百分數，如 `21.67` 表示 `21.67%`）；缺失時為 null |
| `products[].prosperity_band` | string | 該股票在當前節點上下文中的景氣檔位；未知或缺失時為 `UNSPECIFIED` |
| `quadrant_analysis` | object | 當前節點的定性分析（不等同於鏈級 `qualitative_list`）；缺失時為 null |
| `quadrant_analysis.framework` | string | 分析框架：`SWOT`、`PEST` 或 `UNSPECIFIED` |
| `quadrant_analysis.quadrants` | object[] | 象限分析條目；數據源未提供時為空數組，顯式返回 null 時為 null |
| `quadrant_analysis.quadrants[].label` | string | SWOT 為 `STRENGTH`、`WEAKNESS`、`OPPORTUNITY`、`THREAT`；PEST 為 `POLITICAL`、`ECONOMIC`、`SOCIAL`、`TECHNOLOGICAL`；未知或缺失時為 `UNSPECIFIED` |
| `quadrant_analysis.quadrants[].content` | string | 象限分析正文，正文不作翻譯 |
| `quadrant_analysis.update_time` | integer | 定性分析更新時間，Unix 秒時間戳；缺失時為 null |
| `ai_interpretation` | string | AI 解讀正文，正文不作翻譯；缺失時為空串 |
| `last_updated` | integer | 評級、定量與定性分析最後更新時間，Unix 秒時間戳（非行情更新時間）；缺失時為 null |

## 響應示例

以下為成功響應節選。

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "chain_id": 9620002,
    "last_updated": 1793874783,
    "node_id": 9700029,
    "node_prosperity": {
      "band": "BOOMING",
      "score": null
    },
    "products": [
      {
        "change_ratio": 0,
        "code": "HK.00020",
        "name": "商汤-W",
        "prosperity_band": "BOOMING"
      },
      {
        "change_ratio": 0,
        "code": "US.SNTMF",
        "name": "SENSETIME GRP INC",
        "prosperity_band": "BOOMING"
      }
    ],
    "quantitative": {
      "concentration": 100,
      "concentration_rank_pct": 3.44,
      "demand_rank_pct": 6.89,
      "demand_score": 94.11,
      "outlook_rank_pct": 3.44,
      "outlook_score": 93.32,
      "supply_rank_pct": 17.24,
      "supply_score": 71.07
    }
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `node_id` 缺失或小於 1，或 `chain_id` 小於 1 |
| -5 | backend_biz_error / internal_error | 數據查詢或服務異常（如節點不存在或為一級中間節點） |
| -10 | no_data | 該節點暫無評級、定量、定性或預覽股票等有效分析數據 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 節點完整成分股請使用 [產業鏈與板塊成分股](./industrial-plate-stock)。
- 若響應僅含節點標識或空分析結構，接口會返回 `-10`（`no_data`）；有效的 `0` 分仍視為有效數據。
