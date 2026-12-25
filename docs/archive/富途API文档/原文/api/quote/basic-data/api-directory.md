---
title: 查詢 API 目錄
sidebar_position: 18
---

# 查詢 API 目錄

<Badge type="info" text="GET" /> `/api/v1.0/quote/apis`

按路徑升序列出已上線的公開接口定義，包括請求方法、路徑、參數約束和響應字段說明（可能包含本文檔未單獨成頁的線上接口，如資訊類接口）；本目錄查詢、權限查詢、額度查詢及訂閱接口不在此列表中。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `page` | integer | 查詢 | 否 | 頁碼，從 1 開始，默認 `1` |
| `page_size` | integer | 查詢 | 否 | 每頁接口數，默認 `10`，範圍 1~20 |
| `keyword` | string | 查詢 | 否 | 關鍵詞篩選（忽略大小寫與首尾空格），匹配 `api_id`、`path`、`description` 或 `description_en` 子串；省略時列出全部條目 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/apis?keyword=/api/v1.0/quote/search-hot-topics&page_size=1" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

本接口無 `data` 包裹，成功響應頂層直接返回 `apis` 和 `pagination`。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `apis` | object[] | 匹配的接口定義列表，按 `path` 升序排列；無匹配項時為空數組 |
| `apis[].api_id` | string | 接口唯一標識 |
| `apis[].path` | string | 接口請求路徑 |
| `apis[].method` | string | HTTP 請求方法（如 `GET`、`POST`） |
| `apis[].description` | string | 接口中文說明；未配置時省略 |
| `apis[].description_en` | string | 接口英文說明；未配置時省略 |
| `apis[].request` | object | 請求參數與請求體定義 |
| `apis[].request.params` | object[] | 路徑與查詢參數列表；無參數時為空數組 |
| `apis[].request.params[].name` | string | 參數名稱 |
| `apis[].request.params[].type` | string | 參數類型（如 `string`、`int`、`number`、`bool`、`array<string>`、`object_array`） |
| `apis[].request.params[].required` | boolean | 是否必填；非必填時省略 |
| `apis[].request.params[].default` | string / number / boolean | 默認值；未設置時省略 |
| `apis[].request.params[].min` | number | 數值下限；未設置時省略 |
| `apis[].request.params[].max` | number | 數值上限；未設置時省略 |
| `apis[].request.params[].minimum` | number | 數值下限；未設置時省略 |
| `apis[].request.params[].maximum` | number | 數值上限；未設置時省略 |
| `apis[].request.params[].minLength` | integer | 字符串最小字節長度或數組最小元素數；未設置時省略 |
| `apis[].request.params[].maxLength` | integer | 字符串最大字節長度或數組最大元素數；未設置時省略 |
| `apis[].request.params[].pattern` | string | 正則表達式校驗規則；未設置時省略 |
| `apis[].request.params[].min_items` | integer | 數組最小元素數；未設置時省略 |
| `apis[].request.params[].max_items` | integer | 數組最大元素數；未設置時省略 |
| `apis[].request.params[].enum` | string[] / integer[] | 允許的枚舉取值列表；未設置時省略 |
| `apis[].request.params[].desc` | string | 參數中文說明；未配置時省略 |
| `apis[].request.params[].desc_en` | string | 參數英文說明；未配置時省略 |
| `apis[].request.params[].fields` | object[] | 嵌套子字段列表（元素結構同 `params[]`）；無子字段時省略 |
| `apis[].request.body` | object[] | 請求體字段列表（元素結構同 `request.params[]`）；無請求體時為空數組 |
| `apis[].response` | object | 響應結構定義 |
| `apis[].response.wrap` | string | 數據外層包裝字段名（如 `items`）；無包裝時省略 |
| `apis[].response.fields` | object | 響應字段字典（鍵為字段名）；無聲明字段時為空對象 |
| `apis[].response.fields.<field>.desc` | string | 字段中文說明；未配置時省略 |
| `apis[].response.fields.<field>.desc_en` | string | 字段英文說明；未配置時省略 |
| `apis[].response.fields.<field>.nullable` | boolean | `true` 表示該字段明確允許返回 JSON `null`；省略表示目錄未聲明，不能據此判斷字段一定非空 |
| `apis[].response.fields.<field>.wrap` | string | 子樹列表包裝字段名；無包裝時省略 |
| `apis[].response.fields.<field>.fields` | object | 嵌套子字段字典（結構同 `response.fields`）；無子字段時省略 |
| `pagination` | object | 頂層分頁信息 |
| `pagination.page` | integer | 當前頁碼（從 1 開始） |
| `pagination.page_size` | integer | 每頁條目數 |
| `pagination.total` | integer | 匹配的接口總數 |
| `pagination.total_pages` | integer | 總頁數；無匹配項時為 `0` |
| `pagination.has_next` | boolean | 是否有下一頁 |
| `pagination.has_prev` | boolean | 是否有上一頁；無匹配項時為 `false` |

## 響應示例

```json
{
  "apis": [
    {
      "api_id": "quote.search_hot_topics",
      "description": "获取全市场实时热门搜索词条与话题列表。\n返回包含：词条 ID（item_id）、词条文本（text）、热度值（hot_value）与落地页跳转链接（url_scheme）。\n",
      "description_en": "Get real-time trending search topics and keywords.\nReturns: item_id, text, hot_value, and url_scheme.\n",
      "path": "/api/v1.0/quote/search-hot-topics",
      "method": "GET",
      "request": {
        "params": [],
        "body": []
      },
      "response": {
        "wrap": "items",
        "fields": {
          "hot_value": {
            "desc": "热度值",
            "desc_en": "Heat value"
          },
          "item_id": {
            "desc": "热点词条唯一 ID",
            "desc_en": "Topic item unique ID"
          },
          "text": {
            "desc": "热点词条文本",
            "desc_en": "Trending topic text"
          },
          "url_scheme": {
            "desc": "跳转链接",
            "desc_en": "Landing URL"
          }
        }
      }
    }
  ],
  "pagination": {
    "page": 1,
    "page_size": 1,
    "total": 1,
    "total_pages": 1,
    "has_next": false,
    "has_prev": false
  }
}
```

## 錯誤碼

分頁參數錯誤使用 HTTP 400 返回 `{"error", "message"}`，不使用統一信封：

| HTTP 狀態 | error | 說明 |
| --- | --- | --- |
| 400 | `invalid_page` | `page` 不是正整數 |
| 400 | `invalid_page_size` | `page_size` 不是正整數 |
| 400 | `page_size_too_large` | `page_size` 超過上限 `20` |
| 400 | `page_out_of_range` | 存在匹配項且請求的 `page` 大於 `total_pages` |

```json
{
  "error": "page_size_too_large",
  "message": "page_size must be <= 20 (got 21)"
}
```

```json
{
  "error": "page_out_of_range",
  "message": "page 2 exceeds total_pages 1"
}
```

限頻或訪問策略錯誤使用 HTTP 200 返回 `ret_code`、`ret_msg` 與 `error`：

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -9 | `permission_denied` | 當前訪問策略拒絕 |
| -11 | `rate_limited` | 請求頻率超出限制；若返回 `Retry-After`，按其秒數退避 |
| -13 | `quota_unavailable` | 限頻依賴暫時不可用 |

## 說明

- 當 `keyword` 無匹配項（`total=0`）時，即使 `page` 大於 1 也返回 HTTP 200，其中 `apis` 為空數組、`total_pages` 為 `0`、`has_next` 和 `has_prev` 均為 `false`。
