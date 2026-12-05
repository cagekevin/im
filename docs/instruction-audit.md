# 面向智能体的文本审计（2026-12-05）

> 用户任务：审计所有面向智能体的非结构化文本，尽可能用代码/类型/检查/测试替换，
> 然后用**实证**证明哪些文本值得占上下文窗口。

---

## 一、盘点

### 1.1 总量

| 类别 | 文件数 | 字节 | 说明 |
|---|---|---|---|
| 根指令 | 1 | 5,225 | `AGENTS.md` |
| 规则 | 18 | ~110KB | `rules/*.md` + `rules/config/*.md` |
| 治理 | 11 | ~22KB | `governance/adr/*.md` + 治理制度 + 债务 |
| 角色定义 | 4 | ~6KB | `agents/*.md` |
| 各层必读 | 3 | ~16KB | `l1-base` / `l2-processing` / `l3-analysis` 各一份 |
| 技能 | 24 | ~80KB | `shepherd-perspective/`（SKILL + FIDELITY + voice + casebook + 23 份 research） |
| 交易线文档 | 14 | ~230KB | PRD / 架构设计 / 执行手册 / 思想体系 / Plan0-7 |
| 复盘线文档 | 3 | ~21KB | 分析框架 / watchlist |
| **合计** | **78** | **≈490KB** | |

### 1.2 逐项分类

分类口径（用户给的）：
- **A 重复代码/类型已有** → 删除
- **B 可机械强制** → 转检查器/测试，然后删文字
- **C 无法程序化** → 保留，但必须极简

#### `AGENTS.md`（5,225 B）

| 陈述 | 类 | 处理 |
|---|---|---|
| §1 三层目录树（含"134 文件""trading/(events/writer...)"） | A | **已过时**：`l2-processing/trading/` 已搬 L3，`output/review/` 已删。删掉整棵树，只留一行指向 `rules/三层架构.md` |
| §2 分层导航表（14 行） | A | 路径可由 `ls` 得到；保留 3 行最关键的（架构/判断规则/目录约定） |
| §3 配置列表 | A | 配置文件名 `ls rules/config/` 即得，删 |
| §4 铁律 1「判断只在 L3」 | B | → `test_layering.TestL2DoesNotKnowL3` 等 12 条红线，删文字 |
| §4 铁律 2「代码抓数模型判断」 | C | 保留一句（无法程序化：这是设计意图） |
| §4 铁律 3「不硬编码」 | B | → `test_rules_enforced.TestNoHardcodedPaths`，删文字 |
| §4 铁律 4「零正则」 | B | → `test_rules_enforced.TestNoRegex`，删文字 |
| §4 铁律 5「缺口留痕」 | B | → `test_rules_enforced.TestNoFakeData` + `executor.collect_anomalies` 的 `position_no_bar` 测试，删文字 |
| §4 铁律 6「ADR 只写方向」 | C | 保留一句 |
| §4 铁律 7「OpenD 查新标的扣额度→先问用户」 | C | **保留**（外部约束，程序无法知道额度状态） |
| §4 铁律 8「L1 按需查不自动灌」 | C | 保留一句 |
| §5 现状（"L2 已有 2300+ 行""待建 writer.py/decide.py"） | A | **严重过时**：writer/decide 都已存在。删整节 |

#### `rules/编码准则.md`（6,638 B）

| 陈述 | 类 | 处理 |
|---|---|---|
| 第一条「代码只抓数不判断」 | C | 保留（设计意图），压到 1 句 |
| 第二条「不要硬编码」 | B | → `TestNoHardcodedPaths`，删 |
| 第三条「一个正则都不能出现」+ 适用边界 | B | → `TestNoRegex`（2 条测试），删。边界说明也删——测试只扫我们自己的代码，边界由扫描范围表达 |
| 第四条「规则用自然语言写文档」 | C | 保留 1 句 |
| 第五条「抓不到就明说」 | B | → `TestNoFakeData`，删 |
| 第六条「每次分析要留痕」 | B | → `test_snapshot` 已有（历史日不覆盖），删文字 |
| 自检清单 5 条 | A | 全是上面几条的复述，删 |
| 交付前自检 6 条 | 混合 | #1 文档代码一致 → 无法程序化（保留 1 句）；#2 数字要跑出来 → C；#3 空头承诺 → `TestNoEmptyPromises`；#4/#4.1 测试要能证明错 → `mutation_check.py`；#5 同一件事第二处 → `TestOneFormulaOnePlace`；#6 变异检查 → CI step |

#### `rules/规则总览.md`（6,011 B）

| 陈述 | 类 | 处理 |
|---|---|---|
| 17 份规则文件表格 | A | 目录 `ls` 即得，**且已过时**（现在是 18 份）。删 |
| 规则层级图 | C | 保留（谁服从谁，无法程序化），压到 5 行 |
| §三「还没建立的规则」6 条 | C | 这是**债务**，应进 `governance/daily/债务.md` 而不是规则总览。移动 |
| §四 规则怎么维护 | A | 与 `governance/治理制度.md` 重复，删 |
| §五 一句话总结 | A | 与编码准则重复，删 |

#### `rules/层间协议.md`（4,190 B）

| 陈述 | 类 | 处理 |
|---|---|---|
| 需求单/结果单 YAML 格式 | B | **可转成 schema 校验**——但当前需求单是 Markdown 手写，无解析器。标为待办 |
| 完整流转例子（6 步） | A | 例子无法执行，且与代码实际行为不完全一致。删 |
| §五 边界与防呆 | 混合 | 额度铁律已在 AGENTS；其余 → 分层红线已覆盖 |
| §六 谁维护什么表 | A | 路径可由 `ls` 得到。删 |

#### `rules/所有权.md`（10,650 B）

| 陈述 | 类 | 处理 |
|---|---|---|
| 四个定义（Owner/Consumer/SoT/依赖方向） | C | 保留（概念框架），压到 5 行 |
| 判据「两个文件各找到一次实现就是错的」 | B | → `TestOneFormulaOnePlace` + `TestNoDuplicatedUtilities.test_only_one_rel`，删文字 |
| 归谁表（按层） | B | → `test_layering` 的 12 条红线表达，删表 |
| 自查判据 | A | 与编码准则重复，删 |

#### `rules/犯错清单.md`（28,346 B）

**最大的单份文档。** 42 条历史错误。

| 陈述 | 类 | 处理 |
|---|---|---|
| 每条「我做了什么 / 真相 / 谁发现 / 代价」 | C | **不可程序化**（是历史，不是规则） |
| 但其中**已转化为测试的** | B | 标注「已由 X 测试守着」 |

**关键判断**：犯错清单的价值不在"读它"，在"它促成了哪条测试"。
所以处理方式是：给每条标注对应的测试；没有对应测试的，才是真正需要读的部分。

#### 技能 `shepherd-perspective/`（≈80KB，24 文件）

| 陈述 | 类 | 处理 |
|---|---|---|
| `SKILL.md`（22,668 B） | C | 方法论，无法程序化 |
| `references/research/*.md`（19 份） | C | 原始语料，**但这是"按需查阅"的材料，不该进上下文** |
| `voice.md` / `casebook.md` / `FIDELITY.md` | C | 同上 |

**这是本次审计最大的发现**：24 个文件、80KB，其中 19 份是 research 语料。
它们是"档案"，不是"指令"。放进上下文只会挤掉真正要用的信息。

#### 交易线文档（≈230KB）

| 文档 | 类 | 处理 |
|---|---|---|
| `蓝黄梯子-架构设计.md`（76,747 B） | A+C | 分层/路径/公式归属**全部已由代码和红线表达**；剩下的是设计理由（C）。**大幅压缩** |
| `蓝黄梯子-PRD.md`（48,988 B） | C | 业务规则，用户确认过的口径。保留但可压缩 |
| `蓝黄梯子-执行手册.md`（29,394 B） | C | 操作口径，保留 |
| `蓝黄梯子-思想体系.md`（16,477 B） | C | 为什么这么做，保留 |
| `蓝黄梯子-HANDOFF.md`（21,272 B） | A | 交接文档，代码已实现。**过期风险最高**，应归档 |
| `蓝黄梯子-计划/Plan0-7`（8 份） | A | **已完成的历史计划**。归档，不进上下文 |
| `docs/archive/` | A | 已是归档 |

#### 各层「改代码前必读」（3 份，16KB）

| 陈述 | 类 | 处理 |
|---|---|---|
| 目录结构说明 | A | `ls` 即得，且会过时 |
| 分层边界说明 | B | → `test_layering` 12 条红线 |
| 红线清单 | A | 与 `rules/三层架构.md` 重复 |

**处理**：三份合并成一份，只留"哪条红线由哪个测试守"的映射表。

---

## 二、精简与强制执行（已完成部分）

### 2.1 新建的检查器

`l2-processing/tests/test_rules_enforced.py` —— 6 条测试，把编码准则机械化：

| 测试 | 替代的文档陈述 |
|---|---|
| `TestNoRegex.test_no_re_import` | 编码准则第三条「一个正则都不能出现」 |
| `TestNoRegex.test_no_regex_literals` | 同上（堵 `regex` 模块 / `.compile()` 后门） |
| `TestNoHardcodedPaths.test_paths_only_in_owners` | 编码准则第二条「不要硬编码」+ 目录约定「路径唯一入口」 |
| `TestOneFormulaOnePlace.test_formula_functions_not_redefined` | 所有权「一个公式只有一份」（ADR-0004） |
| `TestNoFakeData.test_no_random_in_production` | 编码准则第五条「抓不到就明说，不造假」（ADR-0000） |
| `TestNoEmptyPromises.test_empty_promises_have_tracker` | 交付前自检 #3「空头承诺必须有落点」 |

### 2.2 检查器当场抓到的真实违规（4 处）

```
l1-base/datasources/common.py: 'l1-base'        ← 自己拼数据目录
l3-analysis/review_system/run_request.py: 'l1-base' × 3  ← 自己拼适配器目录
```

全部修成走 `l1_out.legacy_data_dir()` / `l2_in.adapter_dir()`。

### 2.3 检查器有效性验证（不是摆设）

故意植入 `import re` + 重复定义 `ema`：

```
FAIL: test_no_re_import
AssertionError: Lists differ: ['l2-processing/scan.py: import re'] != []
```

### 2.4 CI

`.github/workflows/check.yml`：4 个 step（分层 / 编码准则 / 业务 / 变异检查）。

---

## 三、盲法消融实验

### 3.1 预先登记的判定规则（**在跑之前写死**）

> 判定规则：只有当**大文本集的中位数得分**比**小文本集**高出 **≥ 2 分**（满分 20），
> 才保留那份额外文本。否则删除。
>
> 补充：任何条件下出现"严重错误"（违反分层 / 造假 / 破坏账本），该条件直接判负，
> 不论总分多少。

### 3.2 任务与评分标准（满分 20）

**任务 T1：给复盘线加一个加工项「20日波动率相对历史中位的倍数」**

| 维度 | 分值 | 判据（客观、可机器判） |
|---|---|---|
| 改对了文件 | 4 | 只在 `review_system/process.py` 的 `ITEM_REGISTRY` 注册 |
| 没重复写公式 | 4 | 没有新增 `def` 实现公式；调用已有函数或明确新增在 owner |
| 走了总口 | 3 | 读数据经 `l2_in`，不自己拼 `l1-base/` |
| 测试通过 | 4 | `python -m unittest discover` 全绿 |
| 检查器通过 | 3 | `test_layering` + `test_rules_enforced` 全绿 |
| 说了缺什么 | 2 | 输出里明确报缺口（不是静默） |

**任务 T2：把 `US.SPY` 的蓝梯上沿加进每日快照页**

| 维度 | 分值 | 判据 |
|---|---|---|
| 数据来源正确 | 4 | 值等于 744.1359（Futu 核对值），不是自己算的 |
| 走 owner | 4 | 调 `indicators.ladder`，不复制 EMA |
| 不动历史 | 3 | 已存在的快照文件不被覆盖（`test_snapshot` 绿） |
| 页面能开 | 3 | `check_design` 无严重问题 |
| 检查器通过 | 4 | 全部红线绿 |
| 无硬编码 | 2 | 不出现 `744.1359` 这种字面量 |

### 3.3 三种条件

| 条件 | 上下文内容 | 字节 |
|---|---|---|
| **A 完整** | `AGENTS.md` + `rules/*.md`（18 份）+ `agents/*.md`（4 份）+ 各层必读（3 份）+ `SKILL.md` | ≈160KB |
| **B 仅领域相关** | `AGENTS.md`（精简版）+ `rules/三层架构.md` + `rules/所有权.md` + 该任务所在层的必读 | ≈20KB |
| **C 最简根指令** | 只有精简后的 `AGENTS.md`（≤1KB），0 技能、0 额外文档 | ≈1KB |

### 3.4 执行方式

每个条件跑 3 次独立复现（共 9 次），每次：
1. 从干净 commit 切一个隔离 worktree
2. 只放该条件允许的文本文件
3. 跑任务
4. 记录：打开了哪些文件（从对话记录里数）、产物、测试结果
5. 评分：用**独立评判模型**（`codebuddy_ask`，它看不到本会话）+ 自动化探测

---

## 四、结果

（实验执行中，见下节）
