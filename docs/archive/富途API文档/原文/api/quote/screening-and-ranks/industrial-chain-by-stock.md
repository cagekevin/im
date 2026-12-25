---
title: 個股所屬產業鏈
sidebar_position: 24
---

# 個股所屬產業鏈

<Badge type="info" text="GET" /> `/api/v1.0/quote/industrial-chain/by-stock`

按股票代碼反查關聯產業鏈與結構路徑，`node_chains` 保留該股票所在的路徑分組與節點順序，`related_plates` 返回相關產業板塊 ID。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `code` | string | 查詢 | 是 | 股票代碼，格式 `MARKET.CODE`，如 `HK.00700`、`US.NVDA`，最長 160 字節 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/industrial-chain/by-stock?code=US.NVDA" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `code` | string | 查詢的股票代碼 |
| `items` | object[] | 個股關聯的產業鏈列表，按個股景氣排序；數據源未提供時為空數組，顯式返回 null 時為 null |
| `items[].chain_id` | integer | 產業鏈 ID |
| `items[].chain_type` | string | 產業鏈結構類型：`CHAIN`（鏈式）、`PARALLEL`（並列）、`UP_MID_DOWN`（上中下游）、`UNKNOWN`（未知） |
| `items[].name` | string | 產業鏈名稱 |
| `items[].target_node_id` | integer | 該股在當前產業鏈景氣分最高的目標節點 ID；無目標節點時為 0 |
| `items[].node_name` | string | 目標節點名稱；缺失時為空串 |
| `items[].node_prosperity_band` | string | 目標節點景氣檔位：`BOOMING`、`EXPANDING`、`STABLE`、`SUBDUED` 或 `UNSPECIFIED`（未評級） |
| `items[].stock_prosperity_band` | string | 該股票在本產業鏈的景氣檔位：`BOOMING`、`EXPANDING`、`STABLE`、`SUBDUED` 或 `UNSPECIFIED`（未評級） |
| `items[].node_chains` | object[] | 個股所在的結構路徑列表，保留路徑分組；數據源未提供時為空數組，顯式返回 null 時為 null |
| `items[].node_chains[].layer_num` | integer | 結構路徑層數 |
| `items[].node_chains[].nodes` | object[] | 路徑中的節點列表，按路徑順序排列；數據源未提供時為空數組，顯式返回 null 時為 null |
| `items[].node_chains[].nodes[].node_id` | integer | 節點 ID |
| `items[].node_chains[].nodes[].parent_node_id` | integer | 父節點 ID，一級節點為 0 |
| `items[].node_chains[].nodes[].layer` | integer | 節點層級，從 1 開始 |
| `items[].node_chains[].nodes[].name` | string | 節點名稱 |
| `items[].node_chains[].nodes[].plate_id` | integer | 關聯產業板塊 ID，未關聯板塊時為 0 |
| `items[].node_chains[].nodes[].prosperity_score` | number | 節點景氣分，範圍 0~100，精度 0.01；未評級時為 0 |
| `items[].node_chains[].nodes[].prosperity_band` | string | 節點景氣檔位：`BOOMING`、`EXPANDING`、`STABLE`、`SUBDUED` 或 `UNSPECIFIED`（未評級） |
| `items[].node_chains[].nodes[].top_stock` | string | 該節點景氣分最高的個股代碼；無法識別或缺失時省略 |
| `related_plates` | object[] | 相關產業板塊 ID 列表；數據源未提供時為空數組，顯式返回 null 時為 null |
| `related_plates[].plate_id` | integer | 產業板塊 ID |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "code": "US.NVDA",
    "items": [
      {
        "chain_id": 9610020,
        "chain_type": "UP_MID_DOWN",
        "name": "AI",
        "node_chains": [
          {
            "layer_num": 1,
            "nodes": [
              {
                "layer": 1,
                "name": "应用层",
                "node_id": 11,
                "parent_node_id": 0,
                "plate_id": 10010508,
                "prosperity_band": "UNSPECIFIED",
                "prosperity_score": 0
              }
            ]
          }
        ],
        "node_name": "",
        "node_prosperity_band": "UNSPECIFIED",
        "stock_prosperity_band": "UNSPECIFIED",
        "target_node_id": 0
      }
    ],
    "related_plates": [
      {
        "plate_id": 10010160
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `code` 缺失或不符合 `MARKET.CODE` 格式 |
| -5 | backend_biz_error / internal_error | 數據查詢或服務異常 |
| -7 | invalid_symbol | `code` 未匹配到已知標的 |
| -8 | unsupported | `code` 所屬市場前綴不支持 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 使用返回的 `chain_id` 可查詢 [產業鏈詳情](./industrial-chain-detail) 或 [個股產業鏈分析](./industrial-chain-stock-analysis)；使用 `plate_id` 可查詢 [產業板塊簡介](./industrial-plate-info)。
- `node_chains` 僅包含當前股票所在的路徑分支，不代表完整產業鏈節點樹。
