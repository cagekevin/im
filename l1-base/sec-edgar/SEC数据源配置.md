# 复盘系统 · SEC EDGAR 数据源配置（非代码）

> **数据在 `config.json` / `sources.json`，本文件只解释为什么。**
> 代码不读本文件——2026-12-05 之前它拿 Markdown 表格当数据库，
> 改个标题就静默返回空配置，全链路拿空数据跑。

> SEC 是**一手·官方**披露（数据规范第四节最高档）。代码只抓数，判断由大模型按分析框架做。
> 改标的/参数只改这里，不动代码。

## 数据源端点（已验证 2026-11-25）

- 提交清单：`https://data.sec.gov/submissions/CIK{10位CIK}.json`（HTTP 200）
- 文件原文：`https://www.sec.gov/Archives/edgar/data/{CIK去前导0}/{accession去掉横线}/{primaryDocument}`
- SEC 要求 User-Agent 带联系方式：`Research Assistant research@example.com`（用的这个，实测能通）

## 标的 → CIK 映射

| 统一符号 | 公司 | CIK |
|---|---|---|
| US.GOOG | Alphabet Inc. | 0001652044 |
| US.GOOGL | Alphabet Inc. | 0001652044 |
| US.T | AT&T Inc. | 0000732717 |
| US.VZ | Verizon Communications Inc. | 0000732712 |
| US.TMUS | T-Mobile US, Inc. | 0001283699 |
| US.MU | Micron Technology, Inc. | 0000723125 |
| US.SNDK | Sandisk Corporation | 0002023554 |
| US.NVDA | NVIDIA Corporation | 0001045810 |
| US.DELL | Dell Technologies Inc. | 0001571996 |

> 新标的：先去 https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany 查 CIK 再登记。

## 表格类型（form）说明

| form | 含义 | 判断价值 |
|---|---|---|
| 8-K | 重大事件（Item 8.01 等） | 最高——融资/并购/管理层变动 |
| 10-Q / 10-K | 季报/年报 | 高——财务一手 |
| 4 | 内部人交易（Form 4） | 中高——增减持 |
| 13F-HR | 机构持仓 | 中——季度 |
| 144 | 拟出售受限股 | 低——量大噪音多 |
| 424B2/424B5/FWP | 债券发行材料 | 中——融资细节 |
| CERT / 8-A12B | 交易所登记/认证 | 低 |

## 默认过滤

抓"最近披露"时默认跳过噪音大的类型（144/CERT/8-A12B），聚焦 8-K/10-Q/10-K/4/13F-HR/424B*。
条数默认 10 条。

## 缺口规则

抓不到（网络失败/CIK 不对）→ 如实报错，不编造（编码准则第五条）。

## XBRL companyfacts（财务指标一手数据）

- 端点：`https://data.sec.gov/api/xbrl/companyfacts/CIK{10位CIK}.json`
- 毛利率 = `GrossProfit ÷ Revenues`（或 `RevenueFromContractWithCustomerExcludingAssessedTax`），同一 accn 配对，单季取 75–100 天窗口
- **财年 Q4 通常没有单季标签**，只有全年（约 360 天）——需用全年减前三季累计反推，并标注"反推值"，不能混作 SEC 直接标注值
- NVDA 的 revenue 字段 2022 年换过名：早期用 `RevenueFromContractWithCustomerExcludingAssessedTax`，近期用 `Revenues`
- 2026-11-30 已验证：MU/SNDK/NVDA/DELL 四家均能取到单季毛利率，accn 配对全部一致
