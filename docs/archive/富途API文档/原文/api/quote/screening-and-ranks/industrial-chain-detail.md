---
title: 產業鏈詳情
sidebar_position: 20
---

# 產業鏈詳情

<Badge type="info" text="GET" /> `/api/v1.0/quote/industrial-chain/detail`

獲取單條產業鏈的基本資料、層序節點樹、市值與成分股數量、全景圖開關、鏈景氣度、AI 一句話解讀、SWOT/PEST 定性分析、領漲股 Top 3 及資訊鏈接。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `chain_id` | integer | 查詢 | 是 | 產業鏈 ID，正整數，來自產業鏈列表返回的 `chain_id` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/industrial-chain/detail?chain_id=9610089" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `chain_id` | integer | 產業鏈 ID |
| `chain_type` | string | 產業鏈結構類型：`CHAIN`（鏈式）、`PARALLEL`（並列）、`UP_MID_DOWN`（上中下游）、`UNKNOWN`（未知） |
| `name` | string | 產業鏈名稱 |
| `detail` | string | 產業鏈簡介；無簡介時為空串 |
| `panorama` | boolean | 是否展示產業全景圖 |
| `market_cap` | number | 相關總市值（上市貨幣，元） |
| `stocks_num` | integer | 成分股數量 |
| `qualitative_list` | object[] | 鏈級定性分析列表（SWOT / PEST）；無數據時為空數組 |
| `qualitative_list[].framework` | string | 分析框架：`SWOT`、`PEST` 或 `UNSPECIFIED` |
| `qualitative_list[].quadrants` | object[] | 框架下的象限分析列表；無數據時為空數組 |
| `qualitative_list[].quadrants[].label` | string | 象限標籤：SWOT 為 `STRENGTH`、`WEAKNESS`、`OPPORTUNITY`、`THREAT`；PEST 為 `POLITICAL`、`ECONOMIC`、`SOCIAL`、`TECHNOLOGICAL`；未知為 `UNSPECIFIED` |
| `qualitative_list[].quadrants[].content` | string | 象限分析正文 |
| `default_node_id` | integer | 默認選中節點 ID（景氣分最高的有效葉子節點）；未指定時為 0 |
| `prosperity_score` | number | 鏈景氣分，範圍 0~100，精度 0.01；未評級時為 0 |
| `prosperity_band` | string | 鏈景氣檔位：`BOOMING`、`EXPANDING`、`STABLE`、`SUBDUED` 或 `UNSPECIFIED`（未評級） |
| `ai_interpretation` | string | 鏈 AI 一句話解讀；無數據時省略 |
| `top_stocks` | object[] | 領漲股 Top 3；無數據時為空數組 |
| `top_stocks[].code` | string | 標的代碼 |
| `top_stocks[].name` | string | 標的名稱 |
| `top_stocks[].change_ratio` | number | 漲跌幅（百分數，如 `1.25` 表示 `1.25%`） |
| `nodes` | object[] | 節點列表，按層序遍歷排列（先第 1 層全部節點，再第 2 層，以此類推） |
| `nodes[].node_id` | integer | 節點 ID |
| `nodes[].parent_node_id` | integer | 父節點 ID，一級節點為 0 |
| `nodes[].layer` | integer | 節點層級，從 1 開始 |
| `nodes[].name` | string | 節點名稱 |
| `nodes[].plate_id` | integer | 關聯產業板塊 ID，未關聯板塊時為 0 |
| `nodes[].prosperity_score` | number | 節點景氣分，範圍 0~100，精度 0.01；未評級時為 0 |
| `nodes[].prosperity_band` | string | 節點景氣檔位：`BOOMING`、`EXPANDING`、`STABLE`、`SUBDUED` 或 `UNSPECIFIED`（未評級） |
| `nodes[].top_stock` | string | 該節點景氣分最高的個股代碼；無數據時省略 |
| `articles` | object[] | 資訊鏈接列表；無數據時為空數組 |
| `articles[].title` | string | 資訊標題；數據源缺失時為 null |
| `articles[].url` | string | 資訊鏈接；數據源缺失時為 null |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "articles": [],
    "chain_id": 9610089,
    "chain_type": "UP_MID_DOWN",
    "default_node_id": 0,
    "detail": "",
    "market_cap": 21114472672543.668,
    "name": "人形机器人",
    "nodes": [
      {
        "layer": 1,
        "name": "大脑 / 智能层",
        "node_id": 1,
        "parent_node_id": 0,
        "plate_id": 0,
        "prosperity_band": "UNSPECIFIED",
        "prosperity_score": 0
      },
      {
        "layer": 1,
        "name": "身体 / 硬件层",
        "node_id": 2,
        "parent_node_id": 0,
        "plate_id": 0,
        "prosperity_band": "UNSPECIFIED",
        "prosperity_score": 0
      },
      {
        "layer": 2,
        "name": "大模型",
        "node_id": 4,
        "parent_node_id": 1,
        "plate_id": 10104249,
        "prosperity_band": "UNSPECIFIED",
        "prosperity_score": 0
      }
    ],
    "panorama": true,
    "prosperity_band": "UNSPECIFIED",
    "prosperity_score": 0,
    "qualitative_list": [],
    "stocks_num": 212,
    "top_stocks": []
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `chain_id` 缺失或小於 1 |
| -5 | backend_biz_error / internal_error | 數據查詢或服務異常（如 `chain_id` 不存在） |
| -10 | no_data | 該產業鏈暫無結構與詳情數據 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 使用葉子或二級節點 `node_id` 可進一步查詢 [產業鏈節點分析](./industrial-chain-node-detail)；使用 `chain_id` 或節點關聯的 `plate_id` 可查詢 [產業鏈或產業板塊的成分股列表](./industrial-plate-stock) 與 [產業板塊簡介](./industrial-plate-info)。
