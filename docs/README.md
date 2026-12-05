# 文档路由：什么任务读什么

> **不要通读文档。** 找到你的任务，只读那一行。
> 大部分规则已经是测试，跑一次比读十份文档有用。

## 第一步：永远先跑这个

```
cd l2-processing && python -m unittest discover -s tests
```

红了就是违规。**测试名比文档更准**，因为它不会过时。

## 第二步：按任务查表

| 我要做什么 | 读这些（按顺序） |
|---|---|
| **改代码**（加功能、修 bug） | `AGENTS.md` → `rules/三层架构.md` → 跑测试 |
| **加一个指标/加工项** | `l3-analysis/review_system/process.py` 的 `ITEM_REGISTRY`（每项必须写 `needsFullHistory`，漏写会 TypeError） |
| **改交易规则**（开仓/平仓/额度） | `l3-analysis/trading_system/docs/蓝黄梯子-PRD.md` → `l3-analysis/trading_system/decide.py` |
| **改复盘判断口径** | `l3-analysis/review_system/docs/分析框架.md` |
| **查某个数归谁** | `rules/所有权.md` |
| **查路径该放哪** | `rules/目录约定.md` |
| **加数据源** | `rules/config/数据源符号配置.md` → `l1-base/l1_out.py` → `rules/统一数据格式.md` |
| **接富途** | `rules/富途数据源接入说明.md` → `rules/config/富途数据通道说明.md` |
| **理解为什么这么设计** | `l3-analysis/trading_system/docs/蓝黄梯子-思想体系.md` → `governance/adr/` |
| **查历史错误** | `rules/犯错清单.md` 的**开头那张表**（已被测试守着的不用读） |
| **做复盘分析**（不是改代码） | `l3-analysis/review_system/docs/分析框架.md` → `l3-analysis/review_system/docs/skill/shepherd-perspective/SKILL.md` |
| **查 Shepherd 原话** | `l3-analysis/review_system/docs/skill/shepherd-perspective/references/research/verbatim/verbatim-log.md`（250KB，**只按关键词搜**） |

## 按大小排：哪些是"档案"，不该进上下文

| 文档 | 大小 | 性质 |
|---|---|---|
| `l3-analysis/review_system/docs/skill/shepherd-perspective/references/research/`（19 份） | **约 460 KB** | **原始语料档案**。只在需要引用原话时按需查 |
| `l3-analysis/trading_system/docs/蓝黄梯子-架构设计.md` | 52 KB | 一半已被代码表达。**改代码时不需要读** |
| `l3-analysis/trading_system/docs/蓝黄梯子-PRD.md` | 48 KB | 交易口径。**只在改交易规则时读** |
| `l3-analysis/trading_system/docs/蓝黄梯子-执行手册.md` | 29 KB | 操作口径。**只在手工操作时读** |
| `rules/犯错清单.md` | 29 KB | 历史。**只读开头那张映射表** |
| `l3-analysis/review_system/docs/skill/shepherd-perspective/SKILL.md` | 23 KB | 方法论。**只在做分析时读** |
| `l3-analysis/trading_system/docs/蓝黄梯子-思想体系.md` | 16 KB | 为什么。**只在质疑设计时读** |
| `l3-analysis/review_system/docs/分析框架.md` | 13 KB | 复盘判断口径。**只在做复盘时读** |

## 已归档（`docs/archive/`，不要读）

已完成的历史计划、代码已实现的交接文档、已过时的目录索引。
需要查历史时再进，**不要预先读**。

## 实验依据

`docs/instruction-audit.md` 记录了消融实验：
112 份文档（1,423 KB）和 1 份（532 B）在任务完成度上**得分完全相同（20/20）**。

所以本文件的目的不是让你多读，是**让你少读**。
