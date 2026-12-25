---
title: K 線形態列表
sidebar_position: 27
---

# K 線形態列表

<Badge type="info" text="GET" /> `/api/v1.0/quote/kline-shape/list`

返回系統支持的 20 種 K 線經典形態定義，包括形態 ID、枚舉名稱、多空方向、技術含義簡介及示意圖與幫助鏈接。支持按看漲、看跌或推薦形態篩選。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `filter_type` | string | 查詢 | 否 | 形態方向篩選，默認 `ALL`。詳見下方 `filter_type` 枚舉表 |

**`filter_type` 取值**

| 取值 | 說明 |
| --- | --- |
| `ALL` | 全部形態（默認） |
| `RISE` | 僅看漲形態 |
| `FALL` | 僅看跌形態 |
| `RECOMMEND` | 推薦形態 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/kline-shape/list?filter_type=ALL" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 支持的 K 線形態列表；無數據時為空數組 |
| `items[].shape_type` | integer | 形態類型 ID（1~10 為看漲形態，1001~1010 為看跌形態） |
| `items[].shape_name` | string | 形態枚舉名稱 |
| `items[].direction` | string | 多空方向：`BULLISH`（看漲）或 `BEARISH`（看跌） |
| `items[].shape_brief` | string | 形態技術含義簡介；無數據時為 `null` |
| `items[].shape_image` | string | 形態示意圖 URL；為空時省略 |
| `items[].shape_url` | string | 形態詳情說明 URL；為空時省略 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "shape_type": 1,
        "shape_name": "DOUBLE_BOTTOMS",
        "direction": "BULLISH",
        "shape_brief": "A double bottom is a bullish pattern with two lows at roughly the same level. This pattern indicates a bottom might show up and the trend might reverse.",
        "shape_image": "https://static.futunn.com/upload/%E7%BA%A23/W%E5%9E%8B%E5%BA%95-fba3944f3d2d353dcb011d9073956c92.png",
        "shape_url": "https://support.futunn.com/topic503"
      },
      {
        "shape_type": 2,
        "shape_name": "TRIPLE_BOTTOMS",
        "direction": "BULLISH",
        "shape_brief": "A triple bottom is a bullish pattern with three lows at roughly the same level, forming a strong support level. This pattern indicates the stock has the potential to continue rising if the resistance is broken.",
        "shape_image": "https://static.futunn.com/upload/%E7%BA%A23/%E4%B8%89%E9%87%8D%E5%BA%95-b9f7adddaae7179fea693a6e4957c053.png",
        "shape_url": "https://support.futunn.com/topic501"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `filter_type` 不在允許範圍內 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |
