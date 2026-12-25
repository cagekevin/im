---
title: 港股遞表企業
sidebar_position: 22
---

# 港股遞表企業

<Badge type="info" text="GET" /> `/api/v1.0/quote/ipo/hk/filings`

獲取港股已遞表企業列表，包含申請進度（正在處理或已通過聆訊）、招股書鏈接、公司簡介及保薦人等信息，不含個人申購記錄。無需實時行情權限。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `page_size` | integer | 查詢 | 否 | 每頁返回條數，默認 `20`，範圍 1~50 |
| `page_flag` | string | 查詢 | 否 | 起始下標（1 開始的整數字符串），首頁默認 `"1"`，翻頁時回傳 `pagination.page_flag`（最多 20 字符） |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/ipo/hk/filings?page_size=2&page_flag=1" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 遞表企業記錄列表；無記錄時為空數組 `[]` |
| `items[].name` | string | 企業名稱；缺省時為 `null` |
| `items[].process` | string | 申請進度狀態：`IN_PROCESS`（正在處理）、`HEARING_COMPLETED`（已通過聆訊） |
| `items[].process_desc` | string | 申請進度英文描述（如 `"Hearing Completed"`、`"Processing"`）；無數據時省略 |
| `items[].apply_date` | string | 申請或刊發日期文本，格式通常為 `YYYY-MM-DD`；無數據時省略 |
| `items[].plate` | string | 擬上市板塊名稱（如 `"Main Board"`、`"GEM"`）；無數據時省略 |
| `items[].prospectus_url` | string | 招股書 PDF 鏈接；無數據時省略 |
| `items[].profile` | string | 公司簡介文本；無數據時省略 |
| `items[].sponsors` | string[] | 保薦人機構名稱列表；無數據時為 `null` |

### 分頁字段（頂層 pagination）

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `completed` | boolean | 是否已到末頁（`true` 表示無更多數據） |
| `page_flag` | string | 下一頁起始下標；已到末頁時為空串 `""` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "apply_date": "2026-03-31",
        "name": "TOP TOY International Group Limited",
        "plate": "Main Board",
        "process": "IN_PROCESS",
        "process_desc": "Processing",
        "profile": "TOP TOY潮玩品牌于2020年12月成立,致力于打造全球最大最全的世界级潮玩品牌,搭建与年轻人深度沟通的潮玩体验&消费主场,构建种类最全、艺术&商业价值最高的潮玩平台。",
        "prospectus_url": "https://www1.hkexnews.hk/app/sehk/2026/108384/documents/sehk26033103585_c.pdf",
        "sponsors": [
          "UBS Securities Hong Kong Limited",
          "J.P. Morgan Securities (Far East) Limited"
        ]
      }
    ]
  },
  "pagination": {
    "completed": false,
    "page_flag": "2"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `page_size` 超出 1~50 或非整數，或 `page_flag` 超過 20 字符 |
| -5 | backend_biz_error / internal_error | `page_flag` 不是有效整數字符串，或服務調用異常、超時 |
| -11 | rate_limited | 請求頻率超出限制 |
