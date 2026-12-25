---
title: 港股新股機構名單
sidebar_position: 7
---

# 港股新股機構名單

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/ipo/institutions`

獲取港股新股的保薦人、承銷商、基石投資者與發起人公開名單及各基石投資者的認購比例和彙總信息，不含個人申購或中籤狀態。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 港股標的代碼，格式 `MARKET.CODE`，最多 32 字節，如 `HK.02525` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.02525/ipo/institutions" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `cornerstone_total_ratio` | string | 基石投資者合計認購佔全球發售比例（十進制小數字符串，如 `"0.2773"` 表示 `27.73%`，`"0"` 表示無基石認購）；無數據時省略 |
| `cornerstone_actual_all_published` | boolean | 基石投資者實際認購股數是否已全部公佈；無數據時省略 |
| `sponsors` | object[] | 保薦人列表；無數據時為空數組 |
| `sponsors[].name` | string | 機構名稱；缺失時為 `null` |
| `sponsors[].role` | string | 角色名稱，如 `Sponsor`、`Joint-Sponsor`；為空時省略 |
| `sponsors[].type` | integer | 角色類型編碼，保薦人常見 `1711`、`1716`、`1721`；為空時省略 |
| `underwriters` | object[] | 承銷商列表；無數據時為空數組 |
| `underwriters[].name` | string | 機構名稱；缺失時為 `null` |
| `underwriters[].role` | string | 角色名稱，如 `Underwriter`；為空時省略 |
| `underwriters[].type` | integer | 角色類型編碼，承銷商常見 `1201`、`1206`、`1211`；為空時省略 |
| `cornerstones` | object[] | 基石投資者列表；無數據時為空數組 |
| `cornerstones[].name` | string | 基石投資者名稱；缺失時為 `null` |
| `cornerstones[].planned_shares` | string | 計劃認購股數（十進制數字字符串）；為空時省略 |
| `cornerstones[].actual_shares` | string | 實際認購股數（十進制數字字符串）；僅在該投資者 `actual_published=true` 且股數已知時返回，已公佈的零股為 `"0"` |
| `cornerstones[].planned_ratio` | string | 該投資者的計劃認購比例，十進制小數字符串（未乘 100，如 `"0.125"` 表示 `12.5%`）；未知時省略 |
| `cornerstones[].actual_ratio` | string | 該投資者的實際認購比例，十進制小數字符串（未乘 100，如 `"0.125"` 表示 `12.5%`）；僅在 `actual_published=true` 且比例已知時返回 |
| `cornerstones[].actual_published` | boolean | 該投資者的實際認購情況是否已公佈，與彙總標誌 `cornerstone_actual_all_published` 不同；未知時省略 |
| `cornerstones[].lockup_date` | integer | 禁售解禁日，Unix 秒級時間戳；未配置或為 `0` 時省略 |
| `promoters` | object[] | 發起人列表（適用於 SPAC 等新股）；無數據時為空數組 |
| `promoters[].name` | string | 發起人名稱；缺失時為 `null` |

## 響應示例

以下比例僅作示例，單個投資者的比例不能用彙總字段 `cornerstone_total_ratio` 代替。

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "cornerstone_actual_all_published": true,
    "cornerstone_total_ratio": "0.2773",
    "cornerstones": [
      {
        "actual_shares": "1831500",
        "lockup_date": 1773504000,
        "name": "HHLR Advisors, Ltd.",
        "planned_shares": "1709400",
        "planned_ratio": "0.1618",
        "actual_ratio": "0.1733",
        "actual_published": true
      },
      {
        "actual_shares": "1098900",
        "lockup_date": 1773504000,
        "name": "WT Asset Management Limited",
        "planned_shares": "1025640",
        "planned_ratio": "0.0971",
        "actual_ratio": "0.104",
        "actual_published": true
      }
    ],
    "promoters": [],
    "sponsors": [
      {
        "name": "China International Capital Corporation Hong Kong Securities Limited",
        "role": "Joint-Sponsor",
        "type": 1721
      },
      {
        "name": "Guotai Junan Financing Co., Ltd.",
        "role": "Joint-Sponsor",
        "type": 1721
      }
    ],
    "underwriters": [
      {
        "name": "China International Capital Corporation Hong Kong Securities Limited",
        "role": "Underwriter",
        "type": 1201
      },
      {
        "name": "Guotai Junan Securities (Hong Kong) Limited",
        "role": "Underwriter",
        "type": 1201
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式不合法或長度超過 32 字節 |
| -5 | backend_biz_error / internal_error | 後端服務或處理異常 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 僅針對港股新股返回機構數據；傳入非港股代碼或無記錄標的時，會返回空數組並省略 `cornerstone_total_ratio` 與 `cornerstone_actual_all_published`。
