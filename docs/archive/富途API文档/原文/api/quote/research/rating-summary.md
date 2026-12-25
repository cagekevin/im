---
title: 評級彙總
sidebar_position: 6
---

# 評級彙總

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/research/rating-summary`

獲取單個標的的分析師評級彙總，支持按機構（`rating_dimension_type=1`）或分析師（`rating_dimension_type=2`）維度聚合，並使用 `next_key` 遊標分頁，單頁最多返回 20 條。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 標的代碼，格式 `MARKET.CODE`（如 `US.AAPL`、`HK.00700`），最多 32 字節 |
| `rating_dimension_type` | integer | 查詢 | 否 | 聚合維度，默認 `1`；可選值：`1`（按機構維度聚合，填充 `inst_rating_summary_list`）、`2`（按分析師維度聚合，填充 `analyst_rating_summary_list`） |
| `next_key` | string | 查詢 | 否 | 翻頁遊標，默認為空串；首頁不傳或傳空串，續頁原樣回傳上一頁 `pagination.next_key`（需匹配整數或 `-1`），最多 1000 字節 |
| `limit` | integer | 查詢 | 否 | 每頁返回條數，默認 `10`，最大 `20` |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.AAPL/research/rating-summary?rating_dimension_type=1&limit=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `inst_rating_summary_list` | object[] | 機構維度彙總列表；僅 `rating_dimension_type=1` 時填充，`rating_dimension_type=2` 時為空數組，無數據時為 `null` |
| `inst_rating_summary_list[].institution_info` | object | 機構信息對象 |
| `inst_rating_summary_list[].institution_info.institution_uid` | string | 機構唯一 ID；缺失時為 `null` |
| `inst_rating_summary_list[].institution_info.institution_picture_url` | string | 機構 Logo 圖片 URL；缺失時為 `null` |
| `inst_rating_summary_list[].institution_info.institution_name` | string | 機構名稱（本地化）；缺失時為 `null` |
| `inst_rating_summary_list[].institution_info.institution_en_name` | string | 機構英文名稱；缺失時為 `null` |
| `inst_rating_summary_list[].institution_info.institution_source_name` | string | 機構數據源名稱；缺失時為 `null` |
| `inst_rating_summary_list[].institution_info.update_time` | integer | 機構信息更新時間，Unix 毫秒時間戳；缺失時省略 |
| `inst_rating_summary_list[].institution_info.update_time_str` | string | 機構信息更新時間字符串（ISO8601 UTC）；缺失時省略 |
| `inst_rating_summary_list[].rating_item_list` | object[] | 該機構下的評級記錄列表；無記錄時為 `null` |
| `inst_rating_summary_list[].rating_item_list[].analyst_uid` | string | 分析師唯一 ID；機構維度下常為 `null` |
| `inst_rating_summary_list[].rating_item_list[].institution_uid` | string | 所屬機構 ID；缺失時為 `null` |
| `inst_rating_summary_list[].rating_item_list[].rating` | integer | 分析師評級：`1`=Sell（賣出）、`2`=Hold（持有）、`3`=Buy（買入）；缺失時為 `null` |
| `inst_rating_summary_list[].rating_item_list[].target_price` | number | 目標價，按報告幣種計價的實際價格；未給出目標價時省略 |
| `inst_rating_summary_list[].rating_item_list[].recommendation_date` | integer | 評級建議日期，Unix 毫秒時間戳；缺失時省略 |
| `inst_rating_summary_list[].rating_item_list[].recommendation_date_str` | string | 評級建議日期字符串（ISO8601 UTC）；缺失時省略 |
| `inst_rating_summary_list[].rating_item_list[].rating_url` | string | 評級報告鏈接 URL；缺失時為 `null` |
| `inst_rating_summary_list[].rating_item_list[].update_time` | integer | 評級記錄更新時間，Unix 毫秒時間戳；缺失時省略 |
| `inst_rating_summary_list[].rating_item_list[].update_time_str` | string | 評級記錄更新時間字符串（ISO8601 UTC）；缺失時省略 |
| `analyst_rating_summary_list` | object[] | 分析師維度彙總列表；僅 `rating_dimension_type=2` 時填充，`rating_dimension_type=1` 時為空數組，無數據時為 `null` |
| `analyst_rating_summary_list[].analyst_info` | object | 分析師信息對象 |
| `analyst_rating_summary_list[].analyst_info.analyst_uid` | string | 分析師唯一 ID；缺失時為 `null` |
| `analyst_rating_summary_list[].analyst_info.analyst_name` | string | 分析師姓名；缺失時為 `null` |
| `analyst_rating_summary_list[].analyst_info.analyst_picture_url` | string | 分析師頭像 URL；缺失時為 `null`，無頭像時可能為空串 |
| `analyst_rating_summary_list[].analyst_info.num_of_stars` | number | 分析師星級評分（1~5 星）；缺失時省略 |
| `analyst_rating_summary_list[].analyst_info.success_rate` | number | 整體推薦成功率，單位為百分數（例如 `67.1` 表示 `67.1%`）；缺失時省略 |
| `analyst_rating_summary_list[].analyst_info.excess_return` | number | 平均超額回報率，單位為百分數（例如 `44.7` 表示 `44.7%`）；缺失時省略 |
| `analyst_rating_summary_list[].analyst_info.stock_success_rate` | number | 對該標的的推薦成功率，單位為百分數；部分標的缺失時省略 |
| `analyst_rating_summary_list[].analyst_info.stock_avg_return` | number | 對該標的的平均回報率，單位為百分數；部分標的缺失時省略 |
| `analyst_rating_summary_list[].analyst_info.update_time` | integer | 分析師信息更新時間，Unix 毫秒時間戳；缺失時省略 |
| `analyst_rating_summary_list[].analyst_info.update_time_str` | string | 分析師信息更新時間字符串（ISO8601 UTC）；缺失時省略 |
| `analyst_rating_summary_list[].analyst_info.institution_info` | object | 分析師所屬機構信息對象 |
| `analyst_rating_summary_list[].analyst_info.institution_info.institution_uid` | string | 所屬機構唯一 ID；缺失時為 `null` |
| `analyst_rating_summary_list[].analyst_info.institution_info.institution_picture_url` | string | 所屬機構 Logo 圖片 URL；缺失時為 `null` |
| `analyst_rating_summary_list[].analyst_info.institution_info.institution_name` | string | 所屬機構名稱（本地化）；缺失時為 `null` |
| `analyst_rating_summary_list[].analyst_info.institution_info.institution_en_name` | string | 所屬機構英文名稱；缺失時為 `null` |
| `analyst_rating_summary_list[].analyst_info.institution_info.institution_source_name` | string | 所屬機構數據源名稱；缺失時為 `null` |
| `analyst_rating_summary_list[].analyst_info.institution_info.update_time` | integer | 所屬機構信息更新時間，Unix 毫秒時間戳；缺失時省略 |
| `analyst_rating_summary_list[].analyst_info.institution_info.update_time_str` | string | 所屬機構信息更新時間字符串（ISO8601 UTC）；缺失時省略 |
| `analyst_rating_summary_list[].rating_item_list` | object[] | 該分析師下的評級記錄列表；無記錄時為 `null` |
| `analyst_rating_summary_list[].rating_item_list[].analyst_uid` | string | 分析師唯一 ID；缺失時為 `null` |
| `analyst_rating_summary_list[].rating_item_list[].institution_uid` | string | 所屬機構 ID；缺失時為 `null` |
| `analyst_rating_summary_list[].rating_item_list[].rating` | integer | 分析師評級：`1`=Sell（賣出）、`2`=Hold（持有）、`3`=Buy（買入）；缺失時為 `null` |
| `analyst_rating_summary_list[].rating_item_list[].target_price` | number | 目標價，按報告幣種計價的實際價格；未給出目標價時省略 |
| `analyst_rating_summary_list[].rating_item_list[].recommendation_date` | integer | 評級建議日期，Unix 毫秒時間戳；缺失時省略 |
| `analyst_rating_summary_list[].rating_item_list[].recommendation_date_str` | string | 評級建議日期字符串（ISO8601 UTC）；缺失時省略 |
| `analyst_rating_summary_list[].rating_item_list[].rating_url` | string | 評級報告鏈接 URL；缺失時為 `null` |
| `analyst_rating_summary_list[].rating_item_list[].update_time` | integer | 評級記錄更新時間，Unix 毫秒時間戳；缺失時省略 |
| `analyst_rating_summary_list[].rating_item_list[].update_time_str` | string | 評級記錄更新時間字符串（ISO8601 UTC）；缺失時省略 |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `total` | integer | 符合條件的彙總記錄總數 |
| `has_more` | boolean | 是否還有下一頁；為 `false` 時停止翻頁 |
| `next_key` | string | 分頁遊標；`has_more` 為 `true` 時原樣回傳到下一次請求的 `next_key` 參數，末頁為 `"-1"` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "analyst_rating_summary_list": [],
    "inst_rating_summary_list": [
      {
        "institution_info": {
          "institution_en_name": "J.P. Morgan",
          "institution_name": "J.P. Morgan",
          "institution_picture_url": "https://foss1.futunn.com/tip_rank_analysts_data_sync/prod/institution/f5ec822c-d561-4db3-a09d-a1e71a9a832f.jpeg",
          "institution_source_name": "J.P. Morgan",
          "institution_uid": "f5ec822c-d561-4db3-a09d-a1e71a9a832f",
          "update_time": 1709278278000,
          "update_time_str": "2024-03-01T07:31:18Z"
        },
        "rating_item_list": [
          {
            "analyst_uid": null,
            "institution_uid": "f5ec822c-d561-4db3-a09d-a1e71a9a832f",
            "rating": 3,
            "rating_url": "https://www.tipranks.com/news/blurbs/analysts-offer-insights-on-technology-companies-apple-aapl-and-semtech-smtc-blurbs-news",
            "recommendation_date": 1795064400000,
            "recommendation_date_str": "2026-11-19T05:00:00Z",
            "target_price": 355,
            "update_time": 1795343466493,
            "update_time_str": "2026-11-22T10:31:06.493Z"
          }
        ]
      }
    ]
  },
  "pagination": {
    "has_more": true,
    "next_key": "2",
    "total": 33
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式非法、`rating_dimension_type` 非 `1`/`2`、`next_key` 格式非法或 `limit` 超過 20 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時（如 `limit` 為負數） |
| -7 | invalid_symbol | 標的代碼不存在 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 目標標的暫無評級彙總數據時，接口仍返回 `ret_code: 0`，此時 `inst_rating_summary_list` 與 `analyst_rating_summary_list` 均為 `null`，`pagination.total` 為 `0`、`pagination.has_more` 為 `false`。
- 切換 `rating_dimension_type` 時，未選中的另一維度數組返回空數組 `[]`。
