# 复盘系统 · SEC EDGAR 数据源配置（非代码）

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
