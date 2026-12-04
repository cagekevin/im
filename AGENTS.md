# AGENTS.md · 复盘系统总入口

> 接手本项目先读本文，再按指向分层阅读。此文件也是代码定位根目录的锚点。

## 1. 这是什么

一个基于 Shepherd 视角的美股复盘系统。

**三层 = L1 直接抓取来的东西 · L2 被我们加工后的东西 · L3 意识发生区。**（详见 `rules/三层架构.md`）

三层架构：

```
l1-base/       基础数据层：只搬数据（raw 原样）
                 数据源：datasources/(腾讯/Yahoo) · futu-rest(K线) · futu-opend(实时) · sec-edgar(SEC一手披露)
                 data/kline/{level}/ ← L1 唯一原始数据（134 文件，2026-12-05 从仓库根归位）
l2-processing/ 数据加工层：只算数不判断（Fact/Signal/指标）
                 层内分线：trading/(events/writer/money/concepts/reset) · review/(process)
                 output/trading/YYYY-MM（facts/signals）· output/review/YYYY-MM（R-*）
l3-analysis/   分析层：唯一判断权 + 触发 + 呈现
                 层内分线：trading-system/(蓝黄梯子：判定/页面/state/snapshots)
                           review-system/(复盘：code 在根，config/docs/output 分目录)
rules/         跨层规则 + config/ 配置
governance/    治理（ADR 记方向、债务账本、脚本唯一入口）
agents/        AI 角色定义（各治理/分析场景的行为准则）
```

## 2. 分层导航（从这里开始读）

| 想知道 | 去哪 |
|---|---|
| 三层怎么分、判断权在哪 | `rules/三层架构.md` |
| 核心判断规则（Big News） | `l3-analysis/review-system/docs/分析框架.md` |
| 判断方法论源头（Shepherd skill） | `l3-analysis/review-system/docs/skill/shepherd-perspective/SKILL.md`（案例/原话在 `references/`） |
| 剧本本身（牛市引擎换代） | `l3-analysis/review-system/docs/watchlist-美股牛市引擎与AI应用层.md` |
| 三层怎么沟通（需求单/结果单） | `rules/层间协议.md` · 范本在 `l3-analysis/review-system/output/` 各日期目录 |
| 数据长什么样、怎么统一 | `rules/数据规范.md` · `rules/统一数据格式.md` |
| SEC 一手披露 | `l1-base/sec-edgar/README.md` · 配置 `rules/config/SEC数据源配置.md` |
| 怎么写代码（宪法） | `rules/编码准则.md` |
| **东西该放哪** | `rules/目录约定.md` · 唯一代码入口 `l2-processing/paths.py`（JS 用 `l1-base/paths.mjs`）<br>**新增产物只能进 `output/` / `state/` / `snapshots/`，不得写进代码目录** |
| **一个数该归谁** | `rules/所有权.md`（每个概念的唯一 owner + 三条自查判据） |
| **我犯过什么错** | `rules/犯错清单.md`（42 条真实案例，每条有证据和代价；第 39–42 条是"写完了不回读"） |
| 全部规则索引 | `rules/规则总览.md` |
| 治理（ADR/债务） | `governance/治理制度.md` |
| AI 各角色行为准则 | `agents/` |

## 3. 配置（改这里，不改代码）

- `rules/config/数据源符号配置.md` — 标的映射、字段位置、降级链、标准字段集
- `rules/config/富途标的配置.md` — OpenD 标的
- `rules/config/配置样例.md` — Yahoo symbol

## 4. 铁律（不可绕）

> **第一铁律：L1/L2 最重要是诚实，不是完成任务。** 拿到 3 个报 3 个，做不到报失败，不知道说不知道。任务可以失败，数据不许撒谎。详见 `governance/adr/ADR-0000-诚实高于完成任务.md`。
>
> **总纲：让正确路径比错误路径更容易走。**
> 每加一条规则、一个闸门、一份文档前先问：它有没有让正确做法更好走？只是「多一道要遵守的关卡」而不降低正确路径的阻力，那就别加——它会被绕开。

1. **判断只在 L3**，L1/L2 碰判断就是 bug。
2. **代码抓数，模型判断**；规则在文档，不在代码。
3. **不硬编码**，配置外置到 `rules/config/`。
4. **零正则**（只约束自建代码，第三方库不算）。
5. **缺口如实留痕**，不用代理冒充、不静默跳过。
6. **ADR 只写方向**，具体落地归结构；能让写错不可能就别写文档。
7. **OpenD 查新标的历史K线扣稀缺额度**（每只首次扣1、总300、约一个月恢复）→ **查新标的先问用户**；已占额度的标的（如GOOG）可随便查；K线优先走REST（不占额度）。
8. **L1 是基础设施，按需查非自动灌**：数据源备好不等于自动跑；L3 判断需要什么才去查什么，L1/L2 不自己启动。

## 5. 现状

- L1：✅ 完成（kline: REST主源(已通,8ETF×740根)→Yahoo→腾讯；quote: Yahoo主源→OpenD→腾讯；OpenD待程序；私钥待轮换 TD-安全-1）
- L2：**已有 2300+ 行**（indicators/events/paths/process/run_request/snapshot，不是"待建"）。
  2026-12-04 新增 `scan.py`：Bar → Fact/Signal 日线扫描（只算数、不写盘）。
  **待建**：`writer.py`（阶段2）、`decide.py`（阶段3）。
  ⚠️ 旧链路 `process.py → futu_rest_kline.jsonl` 在本机找不到该文件，**可能只是数据放在另一台机器没同步**，不要据此判定它已废弃。
- L3：规则齐（含 Shepherd skill 全套 23 文件，为方法论源头），待 L2 连通
