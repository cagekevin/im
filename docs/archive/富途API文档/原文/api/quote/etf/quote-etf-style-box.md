---
title: ETF 投資風格箱
sidebar_position: 8
---

# ETF 投資風格箱

<Badge type="info" text="GET" /> `/api/v1.0/quote/{symbol}/etf/style-box`

獲取 ETF 的晨星投資風格箱分類，包含股票九宮格（大/中/小盤 × 價值/均衡/成長）或債券九宮格（高/中/低信用質量 × 低/中/高利率敏感度）。

## 請求參數

| 參數 | 類型 | 位置 | 必填 | 說明 |
| --- | --- | --- | --- | --- |
| `symbol` | string | 路徑 | 是 | ETF 代碼，格式 `MARKET.CODE`，如 `US.SPY`、`US.TLT`、`HK.02800`，最長 32 字節 |

## 請求示例

```bash
curl -s "https://webapi.futunn.com/api/v1.0/quote/US.SPY/etf/style-box" \
  -H "Authorization: Bearer <AccessToken>"
```

## 響應字段

以下為 `data` 內字段。

| 字段 | 類型 | 說明 |
| --- | --- | --- |
| `items` | object[] | 風格箱分類列表 |
| `items[].style_type` | integer | 風格箱數字枚舉：`1–9` 為債券風格箱，`10–18` 為股票風格箱 |
| `items[].style_name` | string | 風格箱可讀枚舉名稱，未識別時為 `UNKNOWN` |
| `items[].update_time` | integer | 數據更新時間，Unix 毫秒時間戳 |

**`style_type` 與 `style_name` 對應枚舉**

| `style_type` | `style_name` | 說明 |
| --- | --- | --- |
| `1` | `BOND_LIMITED_SEN_HIGH_QUAL` | 債券 · 低利率敏感 · 高信用質量 |
| `2` | `BOND_MODERATE_SEN_HIGH_QUAL` | 債券 · 中利率敏感 · 高信用質量 |
| `3` | `BOND_EXTENSIVE_SEN_HIGH_QUAL` | 債券 · 高利率敏感 · 高信用質量 |
| `4` | `BOND_LIMITED_SEN_MEDIUM_QUAL` | 債券 · 低利率敏感 · 中信用質量 |
| `5` | `BOND_MODERATE_SEN_MEDIUM_QUAL` | 債券 · 中利率敏感 · 中信用質量 |
| `6` | `BOND_EXTENSIVE_SEN_MEDIUM_QUAL` | 債券 · 高利率敏感 · 中信用質量 |
| `7` | `BOND_LIMITED_SEN_LOW_QUAL` | 債券 · 低利率敏感 · 低信用質量 |
| `8` | `BOND_MODERATE_SEN_LOW_QUAL` | 債券 · 中利率敏感 · 低信用質量 |
| `9` | `BOND_EXTENSIVE_SEN_LOW_QUAL` | 債券 · 高利率敏感 · 低信用質量 |
| `10` | `EQUITY_LARGE_VALUE` | 股票 · 大盤價值 |
| `11` | `EQUITY_LARGE_BLEND` | 股票 · 大盤均衡 |
| `12` | `EQUITY_LARGE_GROWTH` | 股票 · 大盤成長 |
| `13` | `EQUITY_MID_VALUE` | 股票 · 中盤價值 |
| `14` | `EQUITY_MID_BLEND` | 股票 · 中盤均衡 |
| `15` | `EQUITY_MID_GROWTH` | 股票 · 中盤成長 |
| `16` | `EQUITY_SMALL_VALUE` | 股票 · 小盤價值 |
| `17` | `EQUITY_SMALL_BLEND` | 股票 · 小盤均衡 |
| `18` | `EQUITY_SMALL_GROWTH` | 股票 · 小盤成長 |
| 其他 | `UNKNOWN` | 未分類或未知枚舉 |

## 響應示例

```json
{
  "ret_code": 0,
  "ret_msg": "success",
  "data": {
    "items": [
      {
        "style_type": 11,
        "style_name": "EQUITY_LARGE_BLEND",
        "update_time": 1795104000000
      }
    ]
  }
}
```

## 錯誤碼

| ret_code | error.code | 說明 |
| --- | --- | --- |
| -3 | invalid_parameter | `symbol` 缺失或格式非法 |
| -5 | backend_biz_error / internal_error | 服務調用異常或超時 |
| -7 | invalid_symbol | 標的代碼不存在 |
| -10 | no_data | 該標的暫無 ETF 風格箱數據（如非 ETF 標的） |
| -11 | rate_limited | 請求頻率超出限制 |
