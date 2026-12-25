---
title: 社區內容搜索
sidebar_position: 10
---

# 社區內容搜索

<Badge type="info" text="GET" /> `/api/v1.0/quote/community-search`

按關鍵詞或標的名稱搜索牛牛圈社區內容（討論 FEED、話題 TOPIC、直播 LIVE），單次最多返回 50 條。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `keyword` | string | 查詢 | 是 | 搜索關鍵詞或標的名稱，如 `AAPL`、`腾讯`，長度 1~200 字節 |
| `community_type` | string | 查詢 | 否 | 社區內容類型過濾：`ALL` 全部（默認）、`FEED` 討論、`TOPIC` 話題、`LIVE` 直播 |
| `sort_type` | string | 查詢 | 否 | 排序方式：`TIME` 按最新時間（默認）、`HEAT` 按熱度 |
| `lang` | string | 查詢 | 否 | 語言過濾，可選 `zh-CN`、`zh-HK`、`en`、`ja`；不傳使用默認語言 |
| `page_size` | integer | 查詢 | 否 | 返回條數，默認 10，支持 1~50 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/community-search?keyword=%E8%85%BE%E8%AE%AF&community_type=ALL&sort_type=TIME&page_size=2" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 社區內容列表；無匹配結果時為空數組 |
| `items[].id` | string | 社區內容唯一 ID；未返回時為 null |
| `items[].community_type` | string | 社區內容類型，取值 `FEED`、`TOPIC` 或 `LIVE` |
| `items[].title` | string | 標題或討論正文摘要，命中關鍵詞可能包裹 `<em>` 標籤；未返回時為 null |
| `items[].publish_time` | integer | 發佈時間，Unix 毫秒時間戳 |
| `items[].url` | string | 跳轉鏈接；為空或未提供時省略 |
| `items[].cover_image` | string | 配圖鏈接；為空或未提供時省略 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "community_type": "FEED",
        "id": "117663842893828",
        "publish_time": 1795407759000,
        "title": "港股午評：臨近午盤迴升！恒指跌0.64%，黃金股反彈，光通信概念股回暖"
      },
      {
        "community_type": "TOPIC",
        "id": "2124939280",
        "publish_time": 1778731587000,
        "title": "美国CPI周三揭晓！叠加港股重磅财报，8月投什么？"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 參數缺失或不合法，例如缺少 `keyword` 或 `page_size` 超出 1~50 |
| -5 | backend_biz_error / internal_error | 服務端異常或請求超時 |
| -11 | rate_limited | 請求超過限頻策略 |
