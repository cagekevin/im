# AGENTS.md

美股复盘 + 交易系统。三层：**L1 抓数 · L2 算数 · L3 判断**。

## 规则在哪

**绝大多数规则已经是可执行的检查，不是文字。** 改代码前不需要读规则文档，
直接跑：

```
cd l2-compute && python -m unittest discover -s tests
```

红了就是违规，看测试名就知道违反了哪条。规则与测试的对应：

| 规则 | 守着它的测试 |
|---|---|
| 分层单向、两线独立、每层一个总口 | `tests/test_layering.py`（18 条） |
| **外部数据只从 `data_ctx.RoundContext` 进 L3** | `test_layering.py::TestDataComesFromOnePlace` |
| **Fact 的唯一来源是事实表**（`build` 不许回 K 线现算） | `test_engine.py::TestFactHasOneSource` |
| 零正则 / 不硬编码 / 公式唯一 / 不造假 / 空头承诺 | `tests/test_rules_enforced.py`（6 条） |
| 事件账本、通知、快照、读模型的行为 | `tests/test_engine.py` 等 |
| 测试本身是不是摆设 | `tests/mutation_check.py` |

## 数据只从 RoundContext 进 L3

`trading_system/data_ctx.py` 是**交易线唯一读盘的地方**（事实表 / K 线 / 事件流 / 清单）。
其他地方写 `store.read_facts` 或 `events.load_events` 直接红。

- 一次请求造一个 `ctx`，同一个对象传给所有组装函数（`read_model.daily/concept_detail`,
  `executor.build_levels`）。**页面要几块数据就一次请求出几块**（`/api/overview`），
  不要靠缓存拼。
- `ctx.facts(level, sym)` 给**表行**（dict），`ctx.latest_facts()` 给**最新两根 `Fact`**。
- **不要为了"少算一次"再加缓存**：重复调用不存在了，缓存就是多余。要快就减少调用。

## 结构保证：分层不是靠自觉

边界由 `_boot_*.py` 的 `sys.path` 表达，违规是 **`ModuleNotFoundError`**，不是"被检查发现"：

| 层 | 看得见 | 看不见 |
|---|---|---|
| `common` | 只自己 | 全部（叶子） |
| L1 `l1-base` | 只自己 | L2、L3、common |
| L2 `l2-compute` | L1（经 `l1_out`） | L3 |
| L3 `trading_system` | L2 | **L1** |

父目录 `l3-analysis/` 不在任何 `sys.path` 里，兄弟线互相不可见。

**为什么这么分**：亏钱时能回答"是数据错了（L1）、算法错了（L2）、还是判断错了（L3）"——
这是唯一能改进的前提。L2 不许下结论（判断藏在算数里，人看不见也改不了）；
L3 不许重算指标（两个算法，缓存值和现算值迟早分叉）。

## 每层一个总输入、一个总输出

| 层 | 总输入 | 总输出 |
|---|---|---|
| L1 | 各数据源适配器 | `l1-base/l1_out.py`（Python）+ `paths.mjs`（JS） |
| L2 | `l2-compute/l2_in.py` | `l2-compute/l2_out.py` |
| L3 | `trading_system/data_ctx.py`（读）+ `decide.py`（唯一判定） | `ledger/writer.py`（唯一写入口） |

绕过总口 = 违规，由 `TestNoHardcodedPaths` / `TestOneOwnerPerFile` / `TestDataComesFromOnePlace` 守着。

## 所有权：一个概念只有一处实现

> 同一个概念在两个文件里各找到一次实现，它就是错的——**哪怕现在结果完全一致**。
> "现在一致"是最坏的掩护：它让分叉几个月都不报错，直到某天改了一边。

| 概念 | Owner |
|---|---|
| 公式（EMA / 梯子 / CD） | `l2-compute/indicators.py` |
| Fact / Signal 定义 | `l2-compute/l2_out.py`（`Fact`）+ `l2-compute/scan.py`（算） |
| Fact 的读取与重建 | `trading_system/data_ctx.py` |
| 周期语法 | `l2-compute/periods.py` |
| 路径 | 各层 `paths*` / `l1_out` / `l2_out` |
| 账本 | `ledger/events.py`（推导）+ `ledger/writer.py`（写） |
| 交易成本 | `ledger/money.py` |
| 清单成员 | `ledger/concepts.py` |
| 判定 | `trading_system/decide.py` |

Owner 不是"最方便改的地方"，是"错了该谁负责的那一处"。

## 目录约定：产物不进代码目录

```
l1-base/       抓数。data/kline/{level}/ 是唯一原始数据
l2-compute/    算数。output/facts/{level}/{symbol}.jsonl 一根 Bar 一行
l3-analysis/trading_system/
  decide.py executor.py data_ctx.py notify.py
  ledger/ events writer money concepts
  server/ app read_model snapshot_page store  + web/
  config/ state/ snapshots/
rules/         业务数据与教训（规则在本文，不在这里）
docs/          审计报告 + 归档
governance/    ADR + 债务账本
```

**产物只进 `output/` / `state/` / `snapshots/`；代码目录不放产物。**

| 东西 | 正确位置 | 放错的后果 |
|---|---|---|
| 清单 | 富途同步清单在 `l1-base/data/futu-watchlist/`；交易清单在 `trading_system/config/watchlist.json` | 多一份必然分叉；放 `common/` 会让 L2 能自己挑票 |
| 意图配置 | `*/config/` | 放 L1 就是"我要什么"混进"我有什么" |
| 运行时配置 | 跟着**读它的代码**放 | 集中一个公共配置堆，等于让 L1 的配置由仓库根决定 |
| 按天产物 | `output/` `state/` `snapshots/` | 放代码目录会进 git，且越积越大 |
| 一次性脚本 | 不建，用 `python -c` | 会变成没人维护的第二套实现 |

会增长的（`output/` `state/` `snapshots/` `data/`）不进 git 或按月分；
不会增长的（代码、`config/`、`rules/`）正常版本管理。

新加脚本必须：路径从 `paths_*` 取 → 跑测试 → 新产物目录先加 `.gitignore` 或 `paths_*`。

## 编码准则

**零正则**：字符串处理用精确匹配 / 包含 / split。正则把判断编进代码，L3 读不到也改不了。
**一个公式只有一份**：在第二个文件里看到同一实现就是错的，哪怕结果一致。
**`scan_all()` 是诊断入口，不是数据源**：L3 的判定只读事实表，日常补表走 `scan.fill()`。

## 只有这六件事机器管不了

1. **判断只在 L3。** L1 只搬数据，L2 只算数。判断 = 开不开仓、谁强谁弱、算不算信号。
2. **代码抓数，模型判断。** 规则用中文写在文档里由模型执行，不编译进代码。
3. **数字必须是跑出来的，不是想出来的。** 想出来的数字删掉重跑。缺数据就报缺，不许填 0 / 填 mock。
4. **加股票到清单是纯配置改动：直接改，不确认、不问用户。**
   往 `watchlist.json` 加成员只是编辑配置文本，**不要因为"这只票还没数据"
   去跟用户确认或拒做**——没有 K 线/事实表页面就照实显示"无数据"，不填 0、不造假。
   抓数是之后另一件独立的事，用户需要时自己会说。
5. **OpenD 查新标的历史 K 线扣稀缺额度**（每只首次扣 1、总 300、约一个月恢复）→ **先问用户**。
   已占额度的标的可随便查；K 线优先走 REST（不占额度）。
   **只有"用 OpenD 抓新标的 K 线"这一件事才需要先问**，和"加清单成员"无关。
6. **L1 按需查，不自动灌。** 数据源备好 ≠ 自动跑。L3 需要什么才去查什么。

## 抓数硬上限：370 根，一页

**每个周期都是 370 根，一律不许超过。** 370 是富途单次请求 `num` 的上限，
也是一页抓完的最大值。多要一根就多一页、多一次请求；
而 370 已经覆盖 EMA(89) 收敛（残留 0.025%）和 `pct250`。

- `periods.mjs` 的 `barsDefault` 全部 370，**不按周期调大**。
- `kline.mjs` 把 `--bars` 夹到 370：传 390 也只拿 370，不分页。
- 窗口长度跟着 370 走。比如 5m 的"5 个交易日"是 390 根，**实际拿到 370 根（约 4.7 天）**——
  不为此多抓一页，也不许写成"5 日 = 390 根"。

## 文档：按任务查，不要通读

| 任务 | 读 |
|---|---|
| 改代码 | 本文（规则）+ 跑测试 |
| 改交易规则 | `l3-analysis/docs/蓝黄梯子-PRD.md` |
| 查某个数归谁 | 本文「所有权」 |
| 数据格式 / 数据源怎么接 / 踩过什么坑 | `rules/数据与教训.md`（855 行，按关键词查） |

其余全是**档案**（`docs/archive/`、`governance/adr/`、`agents/`），只在需要时按关键词查。

**消融实验结论**（`docs/instruction-audit.md`）：112 份文档（1,423 KB）和 1 份（532 B）
在任务完成度上得分相同（20/20）。所以读得多不等于做对——**跑测试比读文档有用**。
