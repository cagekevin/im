# 文档路由：什么任务读什么

> **不要通读文档。** 找到你的任务，只读那一行。
> 大部分规则已经是测试，跑一次比读十份文档有用。

## 第一步：永远先跑这个

```
cd l2-compute && python -m unittest discover -s tests
```

红了就是违规。**测试名比文档更准**，因为它不会过时。

## 第二步：按任务查表

| 我要做什么 | 读这些（按顺序） |
|---|---|
| **改代码**（加功能、修 bug） | `AGENTS.md`（规则全在里面）→ 跑测试 |
| **加一个指标/加工项** | `l2-compute/indicators.py`（公式唯一 owner）→ `l2-compute/metrics.py`（开关，未实现的会抛 ValueError）→ 跑测试 |
| **改交易规则**（开仓/平仓/额度） | `l3-analysis/docs/蓝黄梯子-PRD.md` → `l3-analysis/trading_system/decide.py` |
| **改前端** | `l3-analysis/docs/蓝黄梯子-PRD.md` 第三章（页面结构）→ `l3-analysis/trading_system/server/web/app.js` |
| **缠论（概念/本仓实现/配置口径/未来函数与选股/参考仓库对照）** | `docs/缠论/README.md`（按问题进对应篇） |
| **改定时 / 补数据** | `agents/数据层守护者.md`「抓数幂等」章（按需抓数、抓过跳过）→ `l1-base/futu-rest/kline.mjs`（REST 补历史 K 线） |
| **改概念/交易清单** | `l3-analysis/trading_system/config/watchlist-README.md` → `l3-analysis/trading_system/config/watchlist.json` |
| **查某个数归谁** | `docs/CONVENTIONS.md` §4.2「概念单一实现（Owner 清单）」 |
| **改接口 / 字段 / 命名 / 文件位置前** | `docs/CONVENTIONS.md` §2.4「接口、字段与命名的收口规范」+ §5.2「目录布局与产物归属」→ 对应六张对照表 |
| **查接口请求/响应/错误契约、factsCard 模板字段对照** | `docs/接口契约对照表.md` |
| **查同一个东西的名字 / 跨层字段映射** | `docs/同物异名清单.md` |
| **查配置 / 凭据 / 状态文件谁读谁写、缺失语义** | `docs/配置与状态文件对照表.md` |
| **查周期值、富途 ktype、抓取与页面展示规则** | `docs/周期对照表.md` |
| **查落盘产物路径、生产者/消费者、是否可重建** | `docs/落盘产物对照表.md` |
| **查路径该放哪** | `docs/CONVENTIONS.md` §5.2「目录布局与产物归属」 |
| **加数据源** | `l1-base/futu-rest/README.md`（REST 抓数）/ `l1-base/futu-opend/README.md`（OpenD 抓数）→ `l1-base/l1_out.py` |
| **数据长什么样 / 怎么接数据源** | `rules/数据规范.md`（5 字段契约、来源分级、缺口留痕、L1 落盘格式、富途两通道与凭据） |
| **接富途** | `rules/数据规范.md` 第三节 → `l1-base/futu-rest/README.md`（REST）/ `l1-base/futu-opend/README.md`（OpenD） |
| **理解为什么这么设计** | `l3-analysis/docs/蓝黄梯子-思想体系.md` → `governance/adr/` |
| **查历史错误** | `rules/教训.md` **开头那张表**（已被测试守着的不用读） |

## 两条硬规矩（改代码前必须知道）

| 规矩 | 守它的测试 | 为什么 |
|---|---|---|
| **代码不许读 Markdown** | `TestNoMarkdownAsData` | Markdown 解析失败时返回空、不抛异常。改个标题程序就静默拿空配置跑。数据放 JSON，说明放 Markdown |
| **清单只有两份** | `TestL2DoesNotKnowL3` | 富途同步清单由 `l1-base/futu-rest/watchlist.mjs` 落盘（L1 的事实），交易清单在 `l3-analysis/trading_system/config/watchlist.json`（L3 的意图）。中间（L2 / common）不放 |

## 按大小排：哪些是"档案"，不该进上下文

| 文档 | 大小 | 性质 |
|---|---|---|
| `l3-analysis/docs/蓝黄梯子-架构设计.md` | 52 KB | 一半已被代码表达。**改代码时不需要读** |
| `l3-analysis/docs/蓝黄梯子-PRD.md` | 49 KB | 交易口径。**只在改交易规则/前端时读** |
| `l3-analysis/docs/蓝黄梯子-执行手册.md` | 29 KB | 操作口径。**只在手工操作时读** |
| `rules/数据规范.md` | 8 KB | 数据格式 + 数据源。**按关键词查，不通读** |
| `rules/教训.md` | 29 KB | 历史教训犯错清单。**按关键词查，不通读** |
| `l3-analysis/docs/蓝黄梯子-思想体系.md` | 16 KB | 为什么。**只在质疑设计时读** |

## 已归档（`docs/archive/`，不要读）

已完成的历史计划、代码已实现的交接文档、已过时的目录索引、复盘线留档。
需要查历史时再进，**不要预先读**。

## 实验依据

`docs/instruction-audit.md` 记录了消融实验：
112 份文档（1,423 KB）和 1 份（532 B）在任务完成度上**得分完全相同（20/20）**。

所以本文件的目的不是让你多读，是**让你少读**。
