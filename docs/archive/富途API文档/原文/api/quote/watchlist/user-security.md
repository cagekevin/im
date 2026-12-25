---
title: 獲取自選股
sidebar_position: 1
---

# 獲取自選股

<Badge type="info" text="GET" /> `/api/v1.0/quote/user-security`

獲取登錄用戶指定自選分組下的證券列表，返回每隻標的的代碼、名稱、每手股數、證券類型及期權/期貨屬性。需登錄用戶身份（無需實時行情權限）；同名分組取首個匹配，空分組返回空數組。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `group_name` | string | 查詢 | 是 | 自選分組名稱，最多 100 字節；系統分組支持英文或中文名稱（英文不區分大小寫），自定義分組需精確匹配，可通過 `/api/v1.0/quote/user-security-group` 獲取 |

## 請求示例

```bash
curl -s -G "https://webapi.futunn.com/api/v1.0/quote/user-security" \
  --data-urlencode "group_name=All" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `security_list` | object[] | 指定分組下的自選股列表；空分組返回空數組 `[]` |
| `security_list[].code` | string | 標的代碼，格式 `MARKET.CODE`，例：`HK.00700` |
| `security_list[].name` | string | 英文名稱，例：`TENCENT` |
| `security_list[].sc_name` | string | 簡體中文名稱，例：`腾讯控股` |
| `security_list[].tc_name` | string | 繁體中文名稱，例：`騰訊控股` |
| `security_list[].lot_size` | integer | 每手股數（期權為合約股數，期貨為合約乘數），例：`100` |
| `security_list[].stock_type` | string | 證券類型，常見取值：`STOCK`（正股）、`ETF`（基金/REIT）、`WARRANT`（認股證/牛熊證）、`DRVT`（期權）、`FUTURE`（期貨）、`IDX`（指數）、`BOND`（債券）、`CRYPTO`（加密貨幣） |
| `security_list[].stock_child_type` | integer | 證券子類型數值，例：`3002` |
| `security_list[].stock_owner` | string | 窩輪或期權對應的正股代碼，例：`HK.00700`；非衍生品為空字符串 `""` |
| `security_list[].option_type` | string | 期權方向，取值 `ALL`、`CALL`、`PUT` 或 `N/A`；非期權返回 `ALL` |
| `security_list[].strike_time` | string | 期權行權日，格式 `yyyy-MM-dd`（UTC），例：`2026-06-29`；非期權為空字符串 `""` |
| `security_list[].strike_price` | number | 期權行權價，例：`390.0`；非期權為 `0` |
| `security_list[].listing_date` | string | 上市日期，格式 `yyyy-MM-dd`（UTC），例：`2004-06-15`；無數據時為空字符串 `""` |
| `security_list[].stock_id` | integer | 證券數值 ID，例：`54047868453564` |
| `security_list[].main_contract` | boolean | 是否為期貨主連合約；非期貨固定為 `false` |
| `security_list[].last_trade_time` | string | 期權或期貨最後交易日，格式 `yyyy-MM-dd`（UTC）；不適用時為空字符串 `""` |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "security_list": [
      {
        "code": "HK.00700",
        "last_trade_time": "",
        "listing_date": "2004-06-15",
        "lot_size": 100,
        "main_contract": false,
        "name": "TENCENT",
        "option_type": "ALL",
        "sc_name": "腾讯控股",
        "stock_child_type": 3002,
        "stock_id": 54047868453564,
        "stock_owner": "",
        "stock_type": "STOCK",
        "strike_price": 0,
        "strike_time": "",
        "tc_name": "騰訊控股"
      },
      {
        "code": "SH.600030",
        "last_trade_time": "",
        "listing_date": "2003-01-05",
        "lot_size": 100,
        "main_contract": false,
        "name": "CITIC",
        "option_type": "ALL",
        "sc_name": "中信证券",
        "stock_child_type": 3002,
        "stock_id": 51784422287902,
        "stock_owner": "",
        "stock_type": "STOCK",
        "strike_price": 0,
        "strike_time": "",
        "tc_name": "中信證券"
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | 缺少 `group_name`、`group_name` 超過 100 字節或指定的分組不存在 |
| -5 | internal_error | 服務調用異常或超時 |
| -9 | permission_denied | 用戶身份缺失或無效 |
| -11 | rate_limited | 請求頻率超出限制 |

## 說明

- 支持全部已註冊市場以及正股、ETF、窩輪、期權、期貨、指數、債券、加密貨幣等各類自選標的。
- 若存在同名分組，系統返回首個匹配分組的自選股列表；獲取分組列表請用 `GET /api/v1.0/quote/user-security-group`，修改自選請用 `POST /api/v1.0/quote/modify-user-security`。
