---
title: 港股新股配售結果
sidebar_position: 24
---

# 港股新股配售結果

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/ipo/placing-result`

獲取港股新股公開配售結果彙總，包含申購人數、中籤人數、一手中籤率、超購倍數、公告鏈接及分組配售明細，不含個人中籤狀態。無需實時行情權限；無配售結果時 `groups` 返回空數組 `[]`。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | 港股代碼，格式 `MARKET.CODE`，如 `HK.09618`（最多 32 字符） |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/HK.09618/ipo/placing-result" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `apply_num` | integer | 公開認購總人數；無數據時省略 |
| `winning_num` | integer | 中籤總人數；無數據時省略 |
| `one_lot_win_rate` | string | 一手中籤率，小數比例字符串（如 `"0.3"` 表示 30%，`"1"` 表示 100%）；無數據時省略 |
| `oversub_multiple` | string | 公開發售超額認購倍數（十進制字符串，如 `"168.65"`）；無數據時省略 |
| `result_pdf` | string | 配售結果公告 PDF 文件鏈接；無數據時省略 |
| `win_ratio_msg` | string | 中籤說明文本（如 `"Request 40 lots and get at least 1"`）；無數據時省略 |
| `groups` | object[] | 按申購數量分檔的配售明細列表；無明細時為空數組 `[]` |
| `groups[].group_name` | string | 組別名稱（如 `"A"` 甲組、`"B"` 乙組）；缺省時為 `null` |
| `groups[].apply_shares` | integer | 該檔位申購股數 |
| `groups[].applicants` | integer | 該檔位有效申購人數 |
| `groups[].winners` | integer | 該檔位中籤數量（部分新股按獲配手數統計，可能高於 `applicants`） |
| `groups[].win_rate` | string | 該檔位中籤率，小數比例字符串（如 `"0.3"` 表示 30%，`"1"` 表示 100%） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "apply_num": 396096,
    "groups": [
      {
        "applicants": 154483,
        "apply_shares": 50,
        "group_name": "A",
        "win_rate": "0.1",
        "winners": 15448
      },
      {
        "applicants": 40910,
        "apply_shares": 100,
        "group_name": "A",
        "win_rate": "0.0517",
        "winners": 4227
      }
    ],
    "one_lot_win_rate": "0.1",
    "oversub_multiple": "178.9",
    "result_pdf": "https://www1.hkexnews.hk/listedco/listconews/sehk/2020/0617/9321405/2020061700028_c.pdf",
    "win_ratio_msg": "Request 40 lots and get at least 1",
    "winning_num": 119317
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 格式不合法或超過 32 字符 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -11 | rate_limited | 請求頻率超出限制 |
