# AGENTS.md

美股复盘 + 交易系统。三层：**L1 抓数 · L2 算数 · L3 判断**。

核心目标：防止**分叉**——同一概念多处实现、重复计算、跨类借数据、产物混入代码目录。

---

## 一、动手前工作流

### 1. 先跑测试确认基线

改代码前先执行：

```
cd l2-compute && python -m unittest discover -s tests
```

红灯即违规，测试名说明违反了哪条。测试本身是否有效由 `tests/mutation_check.py` 守卫。

| 规则 | 守着它的测试 |
|---|---|
| 分层单向、两线独立、每层一个总口 | `tests/test_layering.py`（18 条） |
| 外部数据只从 `data_ctx.RoundContext` 进 L3 | `test_layering.py::TestDataComesFromOnePlace` |
| `Fact` 唯一来源是事实表（`build` 不许回 K 线现算） | `test_engine.py::TestFactHasOneSource` |
| 零正则 / 不硬编码 / 公式唯一 / 不造假 / 空头承诺 | `tests/test_rules_enforced.py`（6 条） |
| 事件账本、通知、快照、读模型行为 | `tests/test_engine.py` 等 |
| 测试本身是不是摆设 | `tests/mutation_check.py` |

> **逻辑先于测试。** 逻辑没理清、反例没排掉之前写下的测试是**无效测试**——
> 它只会把当前实现固化下来，不能证明口径对。
>
> 顺序固定：**说清行为 → 找反例/漏洞 → 用真实数据确认结果 → 再写测试锁住已确认的口径。**
> 不许用"先写测试"代替逻辑推演；测试绿只代表和当前实现一致，不代表逻辑正确。

### 2. 新功能：设计三问

> 每加一个功能，**先在回复里交出三份东西，再动文件**。
> 看见"最快能用"的做法就上手，是把**分叉**埋进系统——今天省十分钟，以后花几天找哪份是对的。
> 三问的答案就是设计；代码只是把答案抄下来。

**第一问：归谁** → 交付：一个 owner 文件名 + 选择理由。

查下文「概念所有权」表。已有 owner 就从 owner 出；没有时先问现有实体改口径能否表达，能就不造新的。
完成标准：说得出文件名，且说得出为什么是它而不是别处。

**第二问：走哪条路** → 交付：通道名 + 接口数量是否变化。

按「数据分类与作用域」表选通道。已有通道能捎带就捎带，不为单一功能开新接口。
完成标准：说得出通道名；要新增接口时，先说清现有通道为什么职责不符。

**第三问：什么形态** → 交付：字段/函数的增删清单。

复用现有实体改口径，优先于新增字段或函数。**加一个就删掉对应的旧的**——两个并存即使结果一致也是**分叉**。
L3 只读不算：算数在 L2，前端只按位置/状态选值展示。
完成标准：清单里没有两个字段或函数表达同一件事。

---

## 二、系统分层与总口铁律

分层用于快速归因：亏钱时回答"是数据错了（L1）、算法错了（L2）、还是判断错了（L3）"。

### 1. 可见性边界

边界由 `_boot_*.py` 的 `sys.path` 强制表达，违规直接 `ModuleNotFoundError`：

| 层 | 看得见 | 看不见 |
|---|---|---|
| `common` | 只自己（叶子） | 全部 |
| L1 `l1-base` | 只自己 | L2、L3、`common` |
| L2 `l2-compute` | L1（经 `l1_out`） | L3 |
| L3 `trading_system` | L2 | **L1** |

父目录 `l3-analysis/` 不在任何 `sys.path` 里，兄弟线互相不可见。
L2 不下结论（判断藏在算数里就改不了）；L3 不重算指标（见「算一次，读很多次」）。

### 2. 每层一个总输入、一个总输出

| 层 | 总输入 | 总输出 |
|---|---|---|
| L1 | 各数据源适配器 | `l1-base/l1_out.py`（Python）+ `paths.mjs`（JS） |
| L2 | `l2-compute/l2_in.py` | `l2-compute/l2_out.py` |
| L3 | `trading_system/data_ctx.py`（读）+ `decide.py`（判定） | `ledger/writer.py`（写） |

绕过总口即违规，由 `TestNoHardcodedPaths` / `TestOneOwnerPerFile` / `TestDataComesFromOnePlace` 守着。

### 3. L3 取数：只走 `RoundContext`

`trading_system/data_ctx.py` 是交易线唯一读盘入口（事实表 / K 线 / 事件流 / 清单）。
别处写 `store.read_facts` 或 `events.load_events` 直接违规。

- 一次请求造一个 `ctx`，同一对象传给所有组装函数（`read_model.daily/concept_detail`、
  `executor.build_levels`）。页面要几块数据就一次请求出齐（`/api/overview`）。
- `ctx.facts(level, sym)` 给表行（dict）；`ctx.latest_facts()` 给最新两根 `Fact`。
- 请求内复用同一个 `ctx` 就消除了重复调用，缓存没有存在意义（见「算一次，读很多次」）。

---

## 三、数据分类、所有权与计算纪律

### 1. 数据分类与作用域

跨类借数据是**分叉**的起点。要把一屏读模型里的某块提升为全局，先走第一问确认 owner。

| 类别 | Owner / 位置 | 作用域 | 例子 |
|---|---|---|---|
| 启动数据 | `health`（`/api/health` 与 `SNAPSHOT.health` 同构） | 全局，`boot()` 一次 | 周期表、默认周期、UI 文案、纪律、标的清单 |
| 一屏读模型 | `read_model.overview` / `read_model.stock_page` | 单次请求共享 `ctx` | 观察台、账本、概念详情、个股详情 |
| 唯一实体 | `read_model.quote()` | 三个以上投影复用 | 观察池行、概念成员、详情页速览 |
| 共享列表投影 | `read_model.brief()` | 屏幕内共享 | 全部标的摘要（表格 / 侧边栏） |
| 原子事实 | `l2_out.Fact` | 只读，各方从 `ctx` 取 | 价格、梯子、CD、距离 |
| 公共前端组件 | `app.js` 顶层 | 所有视图调用 | `posDist` / `multiPeriodTable` / `makePoolCard` |
| 图表私有状态 | 各 `LadderChart` 实例 | 只属于自己；跨图走 `link` | 缩放、平移、十字光标位置 |

屏幕块只能从该屏读模型出：`health` 只给启动数据，不给行情；列表块是 `brief` 的字段选择，不是第二份实现。

### 2. 概念所有权：单一实现

同一概念在两处实现，即使当前结果完全一致也是错的——"现在一致"会掩盖**分叉**，直到某天改了一边。
Owner 是"错了该谁负责的那一处"，不是"最顺手改的地方"。

| 概念 | Owner |
|---|---|
| 公式（EMA / 梯子 / CD） | `l2-compute/indicators.py` |
| `Fact` / `Signal` 定义与计算 | `l2-compute/l2_out.py`（`Fact`）+ `l2-compute/scan.py`（算） |
| `Fact` 的读取与重建 | `trading_system/data_ctx.py` |
| `Quote` / `Brief` 定义与投影 | `server/read_model.py` |
| 屏幕读模型（一屏一口） | `server/read_model.py`（`overview` / `stock_page`） |
| 周期语法 | `l2-compute/periods.py` |
| 路径 | 各层 `paths*` / `l1_out` / `l2_out` |
| 账本 | `ledger/events.py`（推导）+ `ledger/writer.py`（写） |
| 交易成本 | `ledger/money.py` |
| 清单成员 | `ledger/concepts.py` |
| 判定 | `trading_system/decide.py` |

### 3. 算一次，读很多次

> 仓库的老毛病：**一个 Fact 就在那里，却被重复算很多遍。**
> 靠减少调用次数提速，不靠加缓存掩盖——缓存让两个算法迟早分叉。

| 重复形态 | 正确做法 | 守卫 / 位置 |
|---|---|---|
| 回原始 K 线现算 `Fact` | L3 只读事实表 | `test_engine.py::TestFactHasOneSource` |
| L3 重算 L2 指标 | L2 算好，L3 只按状态选值展示 | 上文分层边界 |
| 一次页面加载 build 多轮 | 一个请求一个 `ctx`，要几块出几块 | `read_model.overview` |
| 多个派生函数各读一遍盘 | 读一次，同一份 `raw` / `ctx` 传下去 | `concepts._doc()` / `RoundContext` |
| 同一事件流截断/读两遍 | 截断一次，推导与计数共用 | `read_model._payload` |
| 逐根重算梯子/CD | 整段算一次，按下标取每根 | `scan.scan_history` |

完成标准：一次请求里，同一个 `Fact`、清单、事件流、build 结果只算一次、只读一次盘。

---

## 四、目录、编码与特殊约束

### 1. 目录与产物

```
l1-base/       抓数。data/kline/{level}/ 是唯一原始数据
l2-compute/    算数。output/facts/{level}/{symbol}.jsonl 一根 Bar 一行
l3-analysis/trading_system/
  decide.py executor.py data_ctx.py notify.py
  ledger/ events writer money concepts
  server/ app read_model snapshot_page store  + web/
  config/ state/ snapshots/
rules/         业务数据与教训
docs/          审计报告 + 归档
governance/    ADR + 债务账本
```

产物只进 `output/` / `state/` / `snapshots/`，代码目录不放产物。

| 东西 | 正确位置 | 放错的后果 |
|---|---|---|
| 清单 | 富途同步清单 `l1-base/data/futu-watchlist/`；交易清单 `trading_system/config/watchlist.json` | 多一份必然分叉；放 `common/` 会让 L2 能自己挑票 |
| 意图配置 | `*/config/` | 放 L1 就是"我要什么"混进"我有什么" |
| 运行时配置 | 跟着读它的代码放 | 集中一个配置堆，等于让 L1 的配置由仓库根决定 |
| 按天产物 | `output/` `state/` `snapshots/` | 放代码目录会进 git，且越积越大 |
| 一次性脚本 | 不建，用 `python -c` | 会变成没人维护的第二套实现 |

会增长的（`output/` `state/` `snapshots/` `data/`）不进 git 或按月分；不会增长的（代码、`config/`、`rules/`）正常版本管理。
新加脚本的完成标准：路径全从 `paths_*` 取、新产物目录已在 `.gitignore`、首节测试通过。

**删除单只标的的数据**：用现成工具，不要手写 `rm`。

```
python3 governance/tools/purge_symbol.py US.ANT --dry-run   # 先看会删什么
python3 governance/tools/purge_symbol.py US.ANT             # 真删
```

只删 L1 K 线和 L2 事实表（路径由 `l1_out.kline_path` / `l2_out.facts_path` 拼），
不动清单成员、事件账本、持仓、快照。删完下次「抓数据 + 执行扫描」会重新生成。

### 2. 编码准则

- **零正则**：字符串处理用精确匹配 / 包含 / split。正则把判断编进代码，L3 读不到也改不了。
- **唯一实现**：见「概念所有权」——同一概念两处实现就是错的，公式尤其如此。
- **`scan_all()` 是诊断入口，不是数据源**：L3 判定只读事实表，日常补表走 `scan.fill()`。

### 3. 抓数硬上限：370 根

**每周期 370 根，不许超过。** 370 是富途单次 `num` 上限、一页抓完的最大值；多要一根就多一页请求，而它已覆盖 EMA(89) 收敛（残留 0.025%）和 `pct250`。

窗口长度跟着 370 走，不反推抓数（5m 的"5 日"是 390 根，实拿 370 根 ≈ 4.7 天；
不为此多抓一页，也不许写成"5 日 = 390 根"）。
`periods.mjs` 的 `barsDefault` 各周期都是 370，不按周期调大；`kline.mjs` 把超额参数夹到 370、不分页。
具体写法按关键词查代码，不在这里复述。

### 4. 只有这六件事机器管不了

1. **判断只在 L3。** L1 搬数据，L2 算数。判断 = 开不开仓、谁强谁弱、算不算信号。
2. **代码抓数，模型判断。** 规则用中文写在文档里由模型执行，不编译进代码。
3. **数字必须跑出来，不是想出来。** 想出来的数字删掉重跑。缺数据就报缺，不许填 0 / 填 mock。
4. **加股票到清单是纯配置改动：直接改，不确认、不问用户。** 往 `watchlist.json` 加成员只是编辑配置文本，
   **不要因为"这只票还没数据"去确认或拒做**——页面照实显示"无数据"，不填 0、不造假。抓数是之后另一件独立的事。
5. **OpenD 查新标的历史 K 线扣稀缺额度**（每只首次扣 1、总 300、约一个月恢复）→ **先问用户**。
   已占额度的可随便查；K 线优先走 REST（不占额度）。**全篇只有这一件事需要先问**，与"加清单成员"无关。
6. **L1 按需查，不自动灌。** 数据源备好 ≠ 自动跑。L3 需要什么才查什么。

---

## 五、文档查阅策略

按任务查，不通读。

| 任务 | 读 |
|---|---|
| 改代码 | 本文 + 跑首节测试 |
| 改交易规则 | `l3-analysis/docs/蓝黄梯子-PRD.md` |
| 查某个数归谁 | 本文「概念所有权」 |
| 数据格式 / 数据源怎么接 / 踩过什么坑 | `rules/数据与教训.md`（按关键词查） |

其余都是**档案**（`docs/archive/`、`governance/adr/`、`agents/`），只在需要时按关键词查。

消融实验（`docs/instruction-audit.md`）：112 份文档（1,423 KB）与 1 份（532 B）得分相同（20/20）。
读得多不等于做对——**跑测试比读文档有用**。
