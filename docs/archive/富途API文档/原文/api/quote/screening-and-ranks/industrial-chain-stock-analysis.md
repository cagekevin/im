---
title: 個股產業鏈分析
sidebar_position: 26
---

# 個股產業鏈分析

<Badge type="info" text="GET" /> `/api/v1.0/quote/industrial-chain/stock-analysis`

查詢股票在指定產業鏈與節點上下文中的景氣評級、四維定量評分與鏈內分位、定性分析、AI 解讀及其他關聯產業鏈。若不傳 `node_id`，則自動選擇該股在該鏈景氣分最高的有效節點並在 `target_node_id` 中返回。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `code` | string | 查詢 | 是 | 股票代碼，格式 `MARKET.CODE`，如 `HK.00700`、`US.NVDA`，最長 160 字節 |
| `chain_id` | integer | 查詢 | 是 | 當前分析所屬產業鏈 ID（正整數），來自個股所屬產業鏈或產業鏈詳情 |
| `node_id` | integer | 查詢 | 否 | 節點 ID（正整數）；不傳時選擇該股在該鏈評分最高的有效節點 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/industrial-chain/stock-analysis?code=US.NVDA&chain_id=9620002" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `code` | string | 請求的股票代碼 |
| `chain_id` | integer | 當前分析所屬產業鏈 ID |
| `target_node_id` | integer | 實際分析節點 ID；缺失時回退為請求的 `node_id`，兩者均無時為 null |
| `node_name` | string | 當前分析節點名稱；缺失時為空串 |
| `chain_name` | string | 當前分析產業鏈名稱；缺失時為空串 |
| `stock_rating` | object | 股票在當前產業鏈與節點上下文中的景氣評級（非全局股票評級）；缺失時為 null |
| `stock_rating.band` | string | 景氣檔位：`BOOMING`、`EXPANDING`、`STABLE`、`SUBDUED` 或 `UNSPECIFIED`（未評級） |
| `stock_rating.score` | number | 景氣分，範圍 0~100，精度 0.01；未評級或缺失時為 null，有效 0 分保留 |
| `node_prosperity` | object | 當前分析節點的景氣評級；缺失時為 null |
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
| `quadrant_analysis` | object | 當前分析上下文的定性分析（不等同於鏈級 `qualitative_list`）；缺失時為 null |
| `quadrant_analysis.framework` | string | 分析框架：`SWOT`、`PEST` 或 `UNSPECIFIED` |
| `quadrant_analysis.quadrants` | object[] | 象限分析條目；數據源未提供時為空數組，顯式返回 null 時為 null |
| `quadrant_analysis.quadrants[].label` | string | SWOT 為 `STRENGTH`、`WEAKNESS`、`OPPORTUNITY`、`THREAT`；PEST 為 `POLITICAL`、`ECONOMIC`、`SOCIAL`、`TECHNOLOGICAL`；未知或缺失時為 `UNSPECIFIED` |
| `quadrant_analysis.quadrants[].content` | string | 象限分析正文，正文不作翻譯 |
| `quadrant_analysis.update_time` | integer | 定性分析更新時間，Unix 秒時間戳；缺失時為 null |
| `related_chains` | object[] | 其他關聯產業鏈，按個股景氣排序且不含當前 `chain_id`；數據源未提供時為空數組，顯式返回 null 時為 null |
| `related_chains[].chain_id` | integer | 關聯產業鏈 ID；缺失時為 null |
| `related_chains[].chain_type` | string | 產業鏈結構類型：`CHAIN`、`PARALLEL`、`UP_MID_DOWN` 或 `UNKNOWN` |
| `related_chains[].name` | string | 關聯產業鏈名稱；缺失時為空串 |
| `related_chains[].detail` | string | 關聯產業鏈簡介；缺失時為空串 |
| `related_chains[].panorama` | boolean | 是否展示關聯產業鏈全景圖；缺失時為 null，有效 `false` 保留 |
| `related_chains[].target_node_id` | integer | 該股票在關聯產業鏈中評分最高的目標節點 ID；缺失時為 null |
| `related_chains[].node_name` | string | 該股票在關聯產業鏈中的目標節點名稱；缺失時為空串 |
| `related_chains[].node_prosperity` | object | 關聯產業鏈目標節點的景氣評級；缺失時為 null |
| `related_chains[].node_prosperity.band` | string | 景氣檔位：`BOOMING`、`EXPANDING`、`STABLE`、`SUBDUED` 或 `UNSPECIFIED`（未評級） |
| `related_chains[].node_prosperity.score` | number | 景氣分，範圍 0~100，精度 0.01；未評級或缺失時為 null，有效 0 分保留 |
| `related_chains[].stock_prosperity` | object | 該股票在關聯產業鏈中的景氣評級；缺失時為 null |
| `related_chains[].stock_prosperity.band` | string | 景氣檔位：`BOOMING`、`EXPANDING`、`STABLE`、`SUBDUED` 或 `UNSPECIFIED`（未評級） |
| `related_chains[].stock_prosperity.score` | number | 景氣分，範圍 0~100，精度 0.01；未評級或缺失時為 null，有效 0 分保留 |
| `related_chains[].ai_interpretation` | string | 關聯產業鏈 AI 解讀正文，正文不作翻譯；缺失時為空串 |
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
    "chain_name": "人形机器人",
    "code": "US.NVDA",
    "last_updated": 1793874783,
    "node_name": "视觉算法",
    "node_prosperity": {
      "band": "BOOMING",
      "score": null
    },
    "quantitative": {
      "concentration": 100,
      "concentration_rank_pct": 3.44,
      "demand_rank_pct": 6.89,
      "demand_score": 94.11,
      "outlook_rank_pct": 3.44,
      "outlook_score": 93.32,
      "supply_rank_pct": 17.24,
      "supply_score": 71.07
    },
    "related_chains": [
      {
        "chain_id": 9620001,
        "chain_type": "UP_MID_DOWN",
        "name": "AI服务器",
        "node_name": "GPU",
        "node_prosperity": {
          "band": "EXPANDING",
          "score": null
        },
        "panorama": false,
        "stock_prosperity": {
          "band": "BOOMING",
          "score": null
        },
        "target_node_id": 9700002
      }
    ],
    "stock_rating": {
      "band": "BOOMING",
      "score": null
    },
    "target_node_id": 9700029
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `code` 或 `chain_id` 缺失、格式錯誤或正整數參數小於 1 |
| -5 | backend_biz_error / internal_error | 數據查詢或服務異常 |
| -7 | invalid_symbol | `code` 未匹配到已知標的 |
| -8 | unsupported | `code` 所屬市場前綴不支持 |
| -10 | no_data | 該股票在指定產業鏈或節點下暫無有效分析數據 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- `stock_rating` 僅表示股票在當前產業鏈與節點上下文中的景氣表現，並非全局股票評級。
- 可先通過 [個股所屬產業鏈](./industrial-chain-by-stock) 獲取個股關聯的 `chain_id`。
