---
title: 產業板塊簡介
sidebar_position: 22
---

# 產業板塊簡介

<Badge type="info" text="GET" /> `/api/v1.0/quote/industrial-plate/info`

按產業板塊代碼或板塊數值 ID 獲取產業板塊的文字簡介。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `plate_code` | string | 查詢 | 否 | 板塊代碼（如 `HK.LIST1284`）或數字 ID 字符串，最長 64 字節；與 `plate_id` 至少傳一個，同時傳入時優先使用 `plate_code` |
| `plate_id` | integer | 查詢 | 否 | 產業板塊數值 ID（正整數）；與 `plate_code` 至少傳一個 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/industrial-plate/info?plate_id=10010158" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `plate_id` | integer | 產業板塊 ID |
| `summary` | string | 產業板塊簡介；無簡介時為空串或省略 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "plate_id": 10010158,
    "summary": "AI芯片也被称为AI加速器或计算卡，即专门用于处理人工智能应用中的大量计算任务的模块。 当前，AI芯片主要分为CPU、GPU、FPGA和ASIC。"
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `plate_code` 與 `plate_id` 均未傳，或參數格式不合法 |
| -5 | backend_biz_error / internal_error | 數據查詢或服務異常 |
| -7 | invalid_symbol | 傳入帶市場前綴的 `plate_code` 但未匹配到已知板塊 |
| -8 | unsupported | `plate_code` 所屬市場前綴不支持 |
| -10 | no_data | 該板塊暫無簡介數據 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 獲取產業板塊成分股請使用 [產業鏈與板塊成分股](./industrial-plate-stock)；反查板塊關聯的產業鏈請使用 [關聯產業鏈](./industrial-chain-by-plate)。
