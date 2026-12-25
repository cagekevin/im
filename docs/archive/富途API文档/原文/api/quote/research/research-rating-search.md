---
title: 搜索評級機構或分析師
sidebar_position: 50
---

# 搜索評級機構或分析師

<Badge type="info" text="GET" /> `/api/v1.0/quote/research/rating-search`

按關鍵詞搜索美股或加拿大市場的評級機構或分析師。通過 `search_type` 指定搜索機構（`INSTITUTION`）或分析師（`ANALYST`），單次最多返回 20 條匹配結果，未命中的另一數組返回 `null`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `keyword` | string | 查詢 | 是 | 搜索關鍵詞，最多 64 字節 |
| `search_type` | string | 查詢 | 否 | 搜索類型，默認 `INSTITUTION`；可選值：`INSTITUTION`（機構）、`ANALYST`（分析師） |
| `market` | string | 查詢 | 否 | 目標市場，默認 `US`；可選值：`US`、`CA` |
| `count` | integer | 查詢 | 否 | 返回條數上限，默認 10，範圍 1~20 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/research/rating-search?keyword=Goldman&search_type=INSTITUTION&market=US" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `institutions` | object[] | 匹配的評級機構列表；僅 `search_type=INSTITUTION` 且有匹配結果時返回，否則為 `null` |
| `institutions[].institution_uid` | string | 機構唯一 ID |
| `institutions[].institution_name` | string | 機構名稱（本地化） |
| `institutions[].institution_en_name` | string | 機構英文名稱 |
| `institutions[].institution_source_name` | string | 機構數據源名稱 |
| `institutions[].institution_picture_url` | string | 機構 Logo 圖片 URL；無圖片時可能為空串 |
| `institutions[].update_time` | string | 機構信息更新時間，Unix 秒級時間戳字符串，例如 `"1709278278"` |
| `analysts` | object[] | 匹配的分析師列表；僅 `search_type=ANALYST` 且有匹配結果時返回，否則為 `null` |
| `analysts[].analyst_uid` | string | 分析師唯一 ID |
| `analysts[].analyst_name` | string | 分析師姓名 |
| `analysts[].analyst_picture_url` | string | 分析師頭像圖片 URL；無頭像時為空串 |
| `analysts[].num_of_stars` | integer | 分析師星級原始整型值，按 `10^5` 放大（實際星級 = `num_of_stars / 100000`，例如 `500000` 表示 5.0 星） |
| `analysts[].success_rate` | integer | 整體推薦成功率原始整型值，按 `10^3` 放大後的百分數（實際百分比 = `success_rate / 1000`%，例如 `77900` 表示 77.9%） |
| `analysts[].excess_return` | integer | 平均超額回報率原始整型值，按 `10^3` 放大後的百分數，可為負數（實際百分比 = `excess_return / 1000`%，例如 `17500` 表示 17.5%、`-2999` 表示 -2.999%） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "institutions": [
      {
        "institution_uid": "d0e296b4-c2e4-4fad-837c-cd79aaed2e8e",
        "institution_picture_url": "https://foss1.futunn.com/tip_rank_analysts_data_sync/prod/institution/d0e296b4-c2e4-4fad-837c-cd79aaed2e8e.jpeg",
        "institution_name": "Goldman Sachs",
        "update_time": "1709278278",
        "institution_source_name": "Goldman Sachs",
        "institution_en_name": "Goldman Sachs"
      }
    ],
    "analysts": null
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 缺少 `keyword`、`keyword` 超過 64 字節、`count` 超出 1~20，或 `search_type` / `market` 不在允許枚舉內 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- `analysts[]` 中的 `num_of_stars`、`success_rate` 與 `excess_return` 為未縮放的原始整型值，讀取時需分別除以 `100000` 與 `1000` 還原為星級和百分比數值。
- 查詢特定機構或分析師的 UID 後，可用於調用評級走勢接口；若關鍵詞無任何命中，`institutions` 與 `analysts` 均返回 `null`。
