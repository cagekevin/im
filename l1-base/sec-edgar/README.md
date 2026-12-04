# sec-edgar · SEC 一手披露数据源（L1）

## 角色
SEC EDGAR 官方 API——数据规范里**"一手·官方"最高档**，公司向监管交的原文，不是新闻转述。
代码只抓数，判断由大模型按 `l3-analysis/review-system/docs/分析框架.md` 做。

## 已验证（2026-11-25）
- submissions API：HTTP 200，Alphabet(tickers GOOGL/GOOG)
- 8-K 原文：能抓到（11-24 C$60亿债券发行，Item 8.01）
- recent 输出 20 条统一格式，契约校验 0 问题
- 已占 CIK：Alphabet 0001652044（GOOG/GOOGL）

## 文件
| 文件 | 用途 |
|---|---|
| `adapter.py` | recent（filing清单→8字段JSONL）/ detail（抓某份8-K正文） |

## 用法
```bash
cd l1-base/sec-edgar
../../.venv/Scripts/python.exe adapter.py                    # 最近filing（统一格式）
../../.venv/Scripts/python.exe adapter.py --detail US.GOOG 8-K  # 8-K正文
```
注意：SEC 要求 User-Agent 带联系方式，配置里用 `Research Assistant research@example.com`（实测能通）。

## 输出格式
每条 filing 一条 8 字段记录：
```json
{"symbol":"US.GOOG","name":"Alphabet Inc.","value":1004,"unit":"序号","ts":"2026-11-24","source":"sec_edgar","field":"8-K","raw":"0001193125-26-475973 | 8-K | 8.01,9.01"}
```
- `field` = 表格类型（8-K/10-Q/4/13F-HR…）
- `value` = 序号（数值，保持契约）；`raw` = accession + 标题
- 默认过滤噪音类型（144/CERT/8-A12B），配置在 `rules/config/SEC数据源配置.md`

## 判断价值（不是实施）
8-K=重大事件（最高）、10-Q/K=财报、4=内部人交易、13F=机构持仓——都是一手硬证据。
单条 = Normal News（一个公司的披露），需多方印证才升级 Big News。

## 配置
标的→CIK 映射、表格类型说明、User-Agent、过滤规则都在 `rules/config/SEC数据源配置.md`。新增标的先查 CIK 登记。
