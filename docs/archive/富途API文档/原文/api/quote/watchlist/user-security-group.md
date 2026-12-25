---
title: 獲取自選股分組
sidebar_position: 2
---

# 獲取自選股分組

<Badge type="info" text="GET" /> `/api/v1.0/quote/user-security-group`

獲取當前登錄用戶的可見自選股分組列表（含系統預置分組與用戶自定義分組）。需登錄用戶身份；不返回已隱藏分組以及持倉、外匯、基金分組，系統分組優先返回英文名稱。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `group_type` | string | 查詢 | 否 | 分組類型過濾，默認 `ALL`；取值：`ALL`（全部）、`CUSTOM`（用戶自定義）、`SYSTEM`（系統預置） |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/user-security-group?group_type=ALL" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `group_list` | object[] | 可見自選股分組列表 |
| `group_list[].group_name` | string | 分組名稱；系統分組優先使用英文名（如 `All`、`US`、`HK`、`Favorites`），無英文名時回退中文，自定義分組保留用戶原名 |
| `group_list[].group_type` | string | 分組類型，取值：`SYSTEM`（系統預置）、`CUSTOM`（用戶自定義） |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "group_list": [
      {
        "group_name": "All",
        "group_type": "SYSTEM"
      },
      {
        "group_name": "Favorites",
        "group_type": "SYSTEM"
      },
      {
        "group_name": "A股持仓",
        "group_type": "CUSTOM"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `group_type` 不在 `ALL`、`CUSTOM`、`SYSTEM` 取值範圍內（區分大小寫） |
| -5 | internal_error | 服務調用異常或超時 |
| -9 | permission_denied | 用戶身份缺失或無效 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 僅返回當前可見分組（用戶已隱藏的分組不返回）；持倉、外匯與基金分組不在返回範圍內。
- 獲取指定分組下的自選股列表請用 `GET /api/v1.0/quote/user-security`，修改自選股請用 `POST /api/v1.0/quote/modify-user-security`。
