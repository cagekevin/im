# 参考：stock-screener 的完整算法实现

> 2026-12-09。**参考资料，不是本仓库的规范，也不实施。**
> 来源：本地 `/Users/kevin/Documents/stock-screener`（GitHub: xang1234/stock-screener）。
> 全部公式逐文件读源码核对过，每项标注**源码文件 + 函数 + 行号**。
> 我们自己的落地计划见 `PLAN-17`（大盘评分）、`PLAN-19`（概念组强弱排名）；
> 本文只回答"对方到底怎么算的"，不混我们的取舍。

---

## 目录

1. [全景：数据从哪来、怎么流](#一全景)
2. [相对强度 RS Rating（其它一切的底座）](#二相对强度-rs-rating)
3. [六个筛选器的评分](#三六个筛选器的评分)
4. [综合分 composite_score 与评级](#四综合分与评级)
5. [Top Scan Candidates / Leaders（头号候选与领导者）](#五候选榜与领导者榜)
6. [Top Groups（行业组排名）](#六行业组排名)
7. [Market Health & Exposure（大盘评分）](#七大盘评分)
8. [Correction Survivors（调整期幸存者）](#八调整期幸存者)
9. [数据源与存储](#九数据源与存储)
10. [如何获取对方算好的数据](#十如何获取对方算好的数据)
11. [与我们的差异速查](#十一与我们的差异速查)

---

## 一、全景

对方是一套 FastAPI + PostgreSQL + Redis/Celery 的全栈应用，每天盘后跑 pipeline：

```
yfinance / Finviz / SEC EDGAR / 官方X(可选)
        ↓  Celery 定时抓数
PostgreSQL（~47 张表）  ← SQLAlchemy + Alembic
        ↓  每日 pipeline: feature run → scan → breadth → group rank → exposure → snapshot
Daily Snapshot payload（一个 JSON）→ React 前端 / 静态站点 / MCP
```

**评分体系分两层**：

- **底层 RS**：全市场相对强度，1–99 百分位，被 CANSLIM / Minervini / 候选榜 / 组排名共同引用
- **上层 6 个筛选器**：各自 0–100 分，平均成 `composite_score`，决定候选榜

大盘评分（Exposure）和幸存者（Survivors）是**另外两套独立算法**，不走 composite。

---

## 二、相对强度 RS Rating

**Owner**: `backend/app/domain/relative_strength/calculator.py`
**输入构建**: `backend/app/services/market_rs_inputs.py` L319–331
**版本**: `BALANCED_RS_FORMULA_VERSION = "balanced-horizon-percentile-v2"`（calculator.py L8）

### 2.1 原始输入 = 超额收益（不是纯涨幅）

```
excess_return_h = (P_now / P_anchor_h − 1) − (基准_now / 基准_anchor_h − 1)
```

- `P` = 复权收盘价 `adj_close`（market_rs_inputs.py L161–166）
- 基准按市场注册（美股 SPY）
- 锚点按**交易日 sessions** 取，不是自然日

### 2.2 七个时间窗（calculator.py L20–40）

| key | sessions | 加权权重 | 用途 |
|---|---:|---:|---|
| 1d | 1 | — | 仅展示（`composite_weight=None`） |
| 1w | 5 | — | 仅展示 |
| 1m | 21 | **0.20** | 加权 + scanner 字段 |
| 3m | 63 | **0.30** | 加权 + scanner 字段 |
| 6m | 126 | **0.20** | 加权 |
| 9m | 189 | **0.15** | 加权 |
| 12m | 252 | **0.15** | 加权 + scanner 字段 |

### 2.3 百分位公式（calculator.py L98–125）

```
rating = int(1 + floor(98 × (平均名次 − 1) / (N − 1) + 0.5))
```

- `N` = 参与排名的股票数
- **并列取平均名次**（`bisect_left`/`bisect_right` 定位区间，`average_rank = (start+1 + end+1)/2`）
- 输出 1–99，N<2 或输入非有限数直接抛错

### 2.4 综合（calculator.py L218–267）

```
每个 horizon: RS_h = percentile_ratings(全市场该 horizon 的超额收益)   → 1–99
weighted = 0.20×RS_1m + 0.30×RS_3m + 0.20×RS_6m + 0.15×RS_9m + 0.15×RS_12m
overall_rs = percentile_ratings(weighted)                              ← 再做一次全市场百分位
```

**关键**：不是"加权后直接用"，而是**加权后再百分位一次**。

### 2.5 次新股（calculator.py L128 起 `StockRsPlacement`）

历史不足 252 日的股票走 `place_stock_rs`：只在它已有的前缀周期上定位，**不给 overall rating**。
扫描器侧遇到 `stock_rs_lacks_overall` 就让需要 RS 的筛选器跳过（`rs_resolution.py` L16–39），
拿不到就抛 `CanonicalStockRsUnavailable` → fail-closed，不造数。

---

## 三、六个筛选器的评分

默认启用（`domain/scanning/defaults.py` L11–18）：
`minervini, canslim, ipo, custom, volume_breakthrough, setup_engine`。
（`bootstrap` 时少一个 setup_engine。）

### 3.1 Minervini 趋势模板（0–100）

**Owner**: `backend/app/scanners/minervini_scanner.py`，汇总 `_calculate_minervini_score` L532–636（docstring L540–546 列权威权重）

| 项 | 满分 | 规则（L555–629） |
|---|---:|---|
| RS Rating | 20 | ≥80→20；≥70→15；≥60→10；否则 `RS/60×10`。通过线 70 |
| Stage 2 | 20 | Stage2→20；Stage1→10；3/4→0 |
| **均线排列（含 200 日线趋势）** | **25** | `minervini_ma_score/100 × 25`（L583–584）。该 0–100 分来自 `criteria/moving_averages.py` L211–218：完美排列(价>50>150>200) +40、200日线一个月上行 +30、50日线高于150/200 +30。**2026-12-20 修正：旧版本此处为 15 分，当前源码为 25** |
| 52 周位置 | 15 | 高于52周低点≥30% → +7；距52周高点≤25% → +8 |
| VCP 形态 | 20 | `vcp_score/100 × 20`；**未算 VCP 时其余 80 分按比例放大到 100**（L627） |

VCP 子分（`analysis/patterns/legacy_vcp_detection.py` L463–478）：
```
vcp_score = 回撤收缩×0.35 + 成交量收缩×0.25 + 贴近高点×0.25 + ATR收缩×0.15
vcp_detected = score≥65 且 depth 收缩 且贴近高点
```

评级（L472–496）：`passes_template = score≥70 且 RS≥70 且 Stage==2`；
满足时 ≥85 → Strong Buy、否则 Buy；不满足但 ≥60 → Watch；否则 Pass。
通过模板是**严格条件**，跟分数高低分开判断。

### 3.2 CANSLIM（0–100）

**Owner**: `backend/app/scanners/canslim_scanner.py`，汇总 `_calculate_canslim_score` L460–494

| 维度 | 满分 | 规则 | 单项通过线 |
|---|---:|---|---|
| C 当季盈利 | 20 | EPS环比 ≥40%→20；≥25%→15；≥15%→10；0~15%→`growth/15×10`；≤0→0（L214–223） | ≥25%（L229） |
| A 年度盈利 | 15 | EPS同比 ≥25%→15；≥15%→12；≥5%→8；0~5%→4；负→0（L260–274） | ≥15%（`consistent`） |
| N 新高 | 15 | 距52周高点<5%→15；<10%→12；<15%→8；15~25%→`(25−d)/10×5`；≥25%→0（L301–311） | ≤15%（L318） |
| S 供需量能 | 15 | 近50日 上涨日成交量/下跌日成交量 ≥1.5→15；≥1.3→12；≥1.1→8；0.9~1.1 线性；<0.9→0（L352–361） | ≥1.3（L369） |
| L 领涨性 | 20 | RS≥90→20；≥80→15；≥70→10；<70→`RS/70×10`（L395–402） | ≥80（L408） |
| I 机构持股 | 15 | 50–70%→15；40–80%→12；30–90%→8；20–30% 或 90–95%→4；其余 0（L441–450） | 40–80%（L456） |

**总分通过** = `score≥70 且 C 通过 且 L 通过`（L485–489）。
评级（L496–518）：`score≥80 且 EPS环比≥25% 且 RS≥80` → Strong Buy；≥70 → Buy；≥60 → Watch；否则 Pass。

**M（市场方向）不在 CANSLIM 里扫**——文件头注明它是 scan-level 的判断。

### 3.3 IPO（0–100）

**Owner**: `backend/app/scanners/ipo_scanner.py`，汇总 `_calculate_ipo_score` L490–517

```
score = IPO年龄(25) + 上市以来表现(25) + 价格稳定性(20) + 成交量形态(15) + 营收增长(15)
通过 = score≥65 且 年龄在 6个月~2年（理想区间）
```

- 年龄（L158–245）：6mo–2yr→25；3–6mo→20；2–3yr→15；<3mo→`(月数/3)×15`；>3yr→`max(0, 15−(年数−3)×3)`
- 其余四项的分档见 L267–461

### 3.4 Custom（0–100）

**Owner**: `backend/app/scanners/custom_scanner.py`，L263：`score = 通过项点数 / 总可能点数 × 100`；
`passes = score ≥ min_score`（默认 70）。

默认过滤条件（`defaults.py` L23–34）：

```
price 20~500, rs_rating≥75, volume≥1,000,000, market_cap≥10亿,
eps_growth≥20%, sales_growth≥15%, ma_alignment=True
```

各项满Points（源码 `max_points=`）：价格区间 10、成交量 10、RS 15（`rs_rating` L445：达门槛 10，RS≥90 给 15，中间线性 10~15）、市值 10、EPS增长 15、营收增长 15、均线排列 15、接近高点 15、负债率 10、行业/板块过滤各 10。
增长率类：达门槛给 10、达两倍门槛给 15、中间线性（L518–523、L540–545）。

### 3.5 Volume Breakthrough（0–100）

**Owner**: `backend/app/scanners/volume_breakthrough_scanner.py`

- 检查最近 5 天（`LOOKBACK_RECENT_DAYS = 5`）有没有**成交量创 N 年新高**
- 每次突破基础 33 分；成交量比前高 ≥20% 再加 10 分 → 单次最多 43（L345–348）
- 最多 3 类（5年高/1年高/上市以来高）→ `MAX_RAW_SCORE = 129`（L187）
- 时间衰减（L73）：近5天乘数 `[1.0, 0.95, 0.90, 0.85, 0.80]`
- 归一化：`score = raw × decay / 129 × 100`（L200–202）
- 通过：至少一次突破

### 3.6 Setup Engine（0–100）

**Owner**: `backend/app/scanners/setup_engine_scanner.py` + `backend/app/analysis/patterns/`

**完整算法不在本文**——当前实现的分数合成、校准包络、10 道 Gate、主形态选择都比旧版复杂，
已在 `docs/参考-stock-screener交易体系.md` §6 逐条核对源码写清（含行号）。
本文只留 screener 外壳：`score = payload["setup_score"] or 0.0`（`scanners/setup_engine_scanner.py:283`），
周线数据不足时不启用（`scan_orchestrator.py` L203–212、L295–296）。

---

## 四、综合分与评级

**Owner**: `backend/app/domain/scanning/scoring.py`（纯函数）
**调用点**: `backend/app/scanners/scan_orchestrator.py` L696–716

### 4.1 综合分（scoring.py L63–100）

```
method = weighted_average（默认，defaults.py L20）：
    weights 传了 → 加权平均（缺省权重 1.0）
    weights 没传 → 6 个 screener.score 的算术平均       ← 编排器实际没传 weights

method = maximum → 取最高分；minimum → 取最低分
```

**次新股加分**（scan_orchestrator.py L231–243、L709–714）：
```
若 history_bars < 252 且 ipo_score ≥ 60：
    bonus = 15 × (252 − history_bars)/(252 − 30)
    composite = min(100, composite + bonus)
```

### 4.2 总体评级（scoring.py L113–151）

两步：
```
1) 阈值：≥80 Strong Buy；≥70 Buy；≥60 Watch；否则 Pass
2) 通过率调整：
   pass_count == 0               → 强制 Pass
   pass_count < 总数/2           → 降一级（Strong Buy→Buy→Watch→Watch）
   否则                          → 保持
```

### 4.3 质量降级（scoring.py L158–243）

按 `field_completeness_score`（数据完整度）再调整一次：

```
None（未知）              → 不动（不惩罚历史行）
< 30                      → 强制 Pass
30 ≤ score < 60           → 再降一级
≥ 60                      → 不动
```

降级原因写进 `QualityAdjustment.reason`，前端能追溯为什么被降级。

### 4.4 排序口径（scoring.py L25–31 + `infra/db/composite_rank.py`）

次新股因 IPO 加分可能超过核心筛选器的票，所以最佳优先排序是：
**`core_scored`（Minervini 或 CANSLIM 有分）优先 → composite_score 降序 NULLS LAST → symbol**。
SQL 和前端各有一份同构实现。

---

## 五、候选榜与领导者榜

**Owner**: `backend/app/services/daily_snapshot_service.py` L465–488
**常量**: `backend/app/domain/scanning/leadership_policy.py` L9–11

### Top Scan Candidates（头号候选）

```
过滤：日均成交额 ≥ 1 亿美元（美股默认 minVolume，default_filters.py L16）
排序：composite_score DESC
取前 20（DAILY_SNAPSHOT_TOP_RESULTS = 20，daily_snapshot_service.py L55）
```

### Leaders（领导者）

在 Candidates 的过滤上再加两道：

```
+ RS rating ≥ 80        (LEADERS_MIN_RS_RATING)
+ IBD 行业排名 ≤ 40     (LEADERS_MAX_GROUP_RANK)
同样按 composite_score DESC 取 20
```

Leaders 是 Candidates 的更严子集，两榜会有重叠。
排序键 `leadership_order_key`（leadership_policy.py L20–27）同时用于别处的一致性校验。

---

## 六、行业组排名

**Owner**: `backend/app/services/canonical_group_ranking_service.py` L96–178
**组定义**: `data/IBD_industry_group.csv`（10105 行，`symbol → IBD 行业组` 的人工策展映射）

### 6.1 组定义从哪来

`IBDIndustryService.get_group_memberships()`（`ibd_industry_service.py` L362）读 CSV，
非美股走各自的 taxonomy（`market_taxonomy_service.py`）。

### 6.2 组分数

```
对每个行业组：
  成员 = CSV 映射到该组的所有 symbol
  有效成员 = 当天 Market RS run 里有 overall_rs 的
  有效成员 < 3 → 跳过（L107–108）
  组分数 = 有效成员 overall_rs 的算术平均（L110、L136）   ← 不是市值加权
  另外算：各 horizon 平均 RS、中位数、市值加权平均、RS≥80 占比、标准差、组内 RS 最高票
                                                              （L111–156，只用于展示）
按组分数降序（并列按组名）排名（L165–172）
```

**注意**：市值加权 `weighted_avg_rs_rating`（L118–125）算了，但**排序用简单平均**。

### 6.3 前端 Top 10

`daily_snapshot_service.py` L57 `TOP_GROUPS_LIMIT = 10`，`_build_top_groups()` L390–402
取 `get_current_rankings(limit=10)`，展示 `rank_change_1w`（相对上周名次变化）、`top_symbol` 等。

---

## 七、大盘评分

**Owner**: `backend/app/services/market_exposure_service.py`
**版本常量**: 该文件模块级常量（L34–94），注释说"tuning problem, not architecture one"

### 7.1 输入（文件头 L1–16）

- 指数 OHLCV（派发日、FTD、50/200 日线、趋势）
- 市场宽度（net 4% movers）
- VIX（仅美国）
全部是**库里已有的数据**，不新抓。计算一次落 `market_exposure` 表，每天 pipeline 跑。

### 7.2 前置指标

```
派发日       = 最近 25 个 session 内：跌幅 ≥ 0.2% 且 成交量 > 前一日
               （DISTRIBUTION_LOOKBACK=25 / DOWN_THRESHOLD=0.002，L34-35）
FTD          = 由市场周期状态机判定（owner: domain/markets/market_cycle.py）:
               UPTREND→CORRECTION（收盘低于阶段高点 8% 或跌破 rally low）
               → RALLY_ATTEMPT（首个收盘上涨日）
               → 第 ≥4 天、涨幅 ≥1.5% 且放量 → 该日为 FTD
               参数 correction_pct=0.08 / ftd_gain_pct=0.015 /
               ftd_min_rally_day=4 / attempt_expiry_sessions=25（market_cycle.py L39-42）
               失败：收盘跌破 rally low → failed_ftd_date（market_cycle.py L7-8、L86-88）
               ⚠ 2026-12-20 修正：旧版本此处写"最近15个session内涨幅≥1.5%且放量，
               在最近20session低点后≥4天"，是旧哈希算法；当前源码已改为状态机，
               完整转移规则见 `参考-stock-screener交易体系.md` §3.2
MA50/MA200   = 收盘价简单均线（MA_FAST=50 / MA_SLOW=200，L38-39）
趋势         = price>ma50>ma200 → bullish；price<ma50<ma200 → bearish；否则 neutral
```

### 7.3 评分（`_score()` L175–234，基础 50 分）

```
+ clamp((price/ma200 − 1) × 250, −30, +30)     DIST_200_GAIN=250, CAP=30
+ clamp((price/ma50  − 1) × 250, −12, +12)     DIST_50_GAIN=250, CAP=12
+ 8 若 ma50 >= ma200，否则 −8                  MA_ALIGN_BONUS
− min(20, 3 × max(0, 派发日 − 3))              基线 3 天，每天扣 3，最多扣 20
− 6  若 net4% < 0
− 8  若 VIX > 20
− 10 若 VIX > 30（与上一条叠加）
```

**硬上限**：
```
price < ma200  → min(core, 50)    （CAP_BELOW_200DMA）
派发日 ≥ 8     → min(core, 45)    （DIST_HEAVY / CAP_HEAVY_DISTRIBUTION）
```

**FTD 保底**（L229–231）：
```
若 ftd 且 price <= ma50 且 core < 45 → core = 45
```

最后 clamp 到 0–100。注释说与指数"距 200 日均线百分比"相关性约 0.93。

### 7.4 分档（`_stance()` L236）

| 分数 | stance |
|---:|---|
| ≥85 | Power Trend |
| ≥65 | Confirmed Uptrend |
| ≥50 | Uptrend Under Pressure |
| ≥30 | Downtrend/Caution |
| <30 | Correction — In Cash |

每个加减项都记进 `components`（L202 等），前端展示"Why this score"。
前端组件：`frontend/src/components/MarketScan/MarketHealthExposure.jsx`，FTD 在历史曲线上画事件点。

---

## 八、调整期幸存者

**Owner**: `backend/app/domain/scanning/opportunity_state/policy.py`（纯策略函数）

### 8.1 韧性分数（0–100，`_score_pillars` L136–186）

五项直接相加：

| 支柱 | 满分 | 规则 |
|---|---:|---|
| benchmark_leadership | 20 | 65日跑赢基准 +12；RS线新高或蓝点 +8 |
| multi_horizon_rs | 20 | `RS_1m/100×10 + RS_3m/100×10` |
| trend_integrity | 20 | Stage∈{1,2} +8；均线排列 +8；无硬失效 +4 |
| structure_tightness | 20 | 有主形态 +8；squeeze +4；紧凑收盘≥3 +3；安静日≥3 +3；量≤缩量阈值 +2 |
| liquidity_freshness | 20 | 流动性达标 +10；特征完整且可扫描 +10 |

**任一输入未知 → 所有柱子为 None、分数为 None**（L139–140、L189–193），不填 0。

### 8.2 五道闸门（L62–69，全 True 才算幸存者）

```
required_evidence_complete （数据齐全、基准日期不超前）
leadership_gate  = (65日跑赢基准 OR RS线新高/蓝点) AND 1月RS≥80 AND 3月RS≥70（L225–249）
trend_gate       = Stage∈{1,2} AND 均线排列 AND 无硬失效（L252–255）
structure_gate   = 形态/squeeze/紧凑≥3/安静≥3/缩量 五者至少一（L258–286）
liquidity_gate   = 流动性达标（L289–292）
freshness_gate   = 特征完整 AND 可扫描（L295–301）
```

三值逻辑：True/False/None，**None 不算通过**。

### 8.3 动作状态（L334–359，按优先级短路）

```
硬失效       → Exit Risk
财报临近     → Event Risk
过度延伸     → Extended
证据不全     → Data Limited
非幸存者     → Watch
幸存者+早期区 → Setup Ready
幸存者+非早期 → Watch
```

前端 `CorrectionSurvivorsPanel.jsx`，按动作状态分组展示。

---

## 九、数据源与存储

| 项 | 内容 |
|---|---|
| 主库 | PostgreSQL 16，`postgresql://...@localhost:5432/stockscanner`（`backend/.env:73`），~47 张表，SQLAlchemy + Alembic |
| 缓存/队列 | Redis 三个库：db0 Celery broker、db1 结果、db2 缓存（`settings.py` L402–422） |
| 行情源 | yfinance、Finviz、SEC EDGAR、官方 X API（可选） |
| 关键表 | `stock_prices`、`stock_universe`、`stock_technicals`、`stock_fundamentals`、`scans`、`scan_results`、`stock_feature_daily`、`market_breadth`、`market_status`、`market_exposure`、`ibd_group_ranks`、主题相关十几张 |
| 组定义文件 | `data/IBD_industry_group.csv`（10105 行） |
| 最终产物 | Daily Snapshot payload → React 前端 / 静态站点 / MCP |

---

## 十、如何获取对方算好的数据

> 本节解决的是"**能不能不自己算、直接拿对方算好的**"。
> 结论：**能**。对方每天盘后把结果 publish 成公开快照，免费、无需 API key、无需跑服务。
> 用户定案（2026-12-09）：只取来**显示**、不做判定依据；我们的 PLAN-19 暂时冻结。

### 10.1 两个公开入口

对方提供两条只读通道，读的是**同一份每天盘后的快照**：
（依据：`stockscreen-mcp/README.md` L1–20）

| 入口 | 形态 | 适合 |
|---|---|---|
| **MCP（`uvx stockscreen-mcp`）** | stdio MCP 服务，6 个只读工具 | 程序化取数——我们要的就是这个 |
| **静态站点** `https://xang1234.github.io/stock-screener/` | 每天盘后更新的 plain-HTML + JSON | 人工查看 / 兜底抓取 |

MCP **不需要 API key、不需要自己跑服务**，`uvx stockscreen-mcp` 直接起。
静态站点同样数据（`home.json` + 每只票的 HTML 页，`static_site_export_service.py` L531）。

### 10.2 MCP 六个工具返回什么（README L27–47，全部 read-only）

| 工具 | 返回 |
|---|---|
| `list_markets` | 当前 publish 里有哪些市场、各自的数据日期、状态、特性 |
| `list_screens` | 28 个预设筛选及其精确规则（Minervini / CANSLIM / VCP / 杯柄 / 高高旗 / 动量 / IPO …） |
| `run_screen` | 在某个市场的扫描结果上跑预设 + 自定义过滤，排序并给匹配数；预设返回的结果和网站一致 |
| `get_stock` | **单只票**：RS 评级（overall / 1M / 3M / 12M）、Stage、各 screener 得分、成长、行业组排名、setup 和形态字段、通过了哪些筛选 |
| `market_overview` | 大盘评分 + stance、派发日、FTD、StockBee 式宽度（4% 涨跌、5/10 日比率、T2108、52周高低）、主要指数、Top groups |
| `group_rankings` | IBD 式行业组按 RS 排名，带 1W/1M/3M/6M 名次变化与周内 mover；传组名可拿该组历史排名和最强成员 |

**覆盖 12 个市场**：US / CA / DE / HK / CN / JP / KR / TW / IN / SG / MY / AU。

### 10.3 数据的口径与时效（README L49–55）

- **RS 评级是 1–99 百分位，在股票所属市场内排名**，99 最强
  （≠ 我们清单内的 RS；也 ≠ 其它市场的 RS——跨市场不可比）
- **Group rank 1 = 最强组**
- **每个结果都有 `as_of_date`**：publish 覆盖的最后一个完整交易日
- **纯盘后数据，没有任何盘中数据，不实时从行情商拉取**

### 10.4 若接到我们这边（用户定案："只显示，不判定"）

可行的形态（**只是设想，本仓库不实施**）：

```
L1 新增取数：每天盘后经 MCP 取扫描快照
    → 落 l1-base/data/market/rs-rating/<date>.json（按日，和涨跌分布同层）
    → 失败登记异常；拿不到就显示"无数据"，不填 0、不猜
L3 展示：个股卡片 / 观察台行上多显示一个"全市场 RS"字段
    → 对照下面两条口径，页面标清来源
    → 不进 decide.py、不进额度、不进账本
```

**必须标清的两条口径**：
1. 对方的 RS = "跑赢该市场全市场 90%"，不是跑赢我们清单
2. `as_of_date` 可能与我们本地最新 Bar 差一天（它取最后一个完整交易日）——两处日期都显示，不冒充同一天

### 10.5 代价（诚实列出）

| 代价 | 说明 |
|---|---|
| 依赖外部服务 | 对方停更 / 改格式 / 站点下线 → 我们断粮；必须有"无数据"降级 |
| 时效 | 盘后一次，非实时——我们的日线 CD/蓝梯判定本来也是收盘制，够用 |
| 覆盖 | 它扫的是全市场；我们清单里个别冷门票可能没有 → 报缺，不填 0 |
| 口径混用 | 全市场 RS 与我们池内 RS（PLAN-19 若恢复）是两套，不可放一起比较、不可共用阈值 |

### 10.6 为什么不自己算（当前阶段）

不是不能——PLAN-19 已核实 370 根 K 线足够算 5 窗 RS——
而是**现在只想多一个显示字段**，为这个去实现整套 RS + 组排名管线不划算。
直接拿对方盘后算好的，成本最低；等确认"强弱过滤"真的有用、且需要池内口径时，再恢复 PLAN-19。

### 10.7 实测：拉取耗时与数据路径（2026-12-09 晚，macOS 家宽）

**当时对方数据的 `as_of_date = 2026-12-08`**（美股最后完整交易日）。

MCP 客户端源码（`stockscreen-mcp/src/stockscreen_mcp/data.py:22`）：
```
DEFAULT_BASE_URL = "https://xang1234.github.io/stock-screener/static-data/"
```
注意是 `/static-data/` 前缀——直接 curl 站点根下的 `home.json` 会 404。

**实测表**：

| 方式 | 耗时 | 拿到什么 | 大小 |
|---|---:|---|---:|
| `uvx stockscreen-mcp screen minervini --market US --limit 25 --json` 首次（含包下载） | 17.3 秒 | Minervini 前 25 完整字段 | 16 KB |
| 同一命令第二次（包已缓存） | 10.9 秒 | 同上 | 16 KB |
| `curl static-data/manifest.json` | 0.82 秒 | 数据日期 + 全部文件索引 | 20 KB |
| `curl .../markets/us/scoreboard.json` | 1.0 秒 | 大盘/候选榜/领先组摘要 | 160 KB |
| `curl .../markets/us/charts/index.json` | 1.0 秒 | 图表索引 | 149 KB |
| `curl .../markets/us/groups_matrix.json` | 2.15 秒 | 完整行业组矩阵 | 4.5 MB |

**结论**：一次完整拉取（manifest + 几个核心 JSON）**3–5 秒**；MCP CLI 那 10 秒主要是
Python/uv 冷启动，不是数据慢。自己写脚本直接 curl 静态 JSON 就是秒级。
每天盘后跑一次，成本可忽略。

**实测样本**（Minervini 第一名 `MORN`，2026-12-08）：
```json
{
  "symbol": "MORN",
  "rs_rating": 87,
  "rs_rating_1m": 60,
  "rs_rating_3m": 90,
  "rs_rating_12m": 67,
  "stage": 2,
  "composite_score": 60.03,
  "minervini_score": 97.2,
  "canslim_score": 64,
  "ibd_industry_group": "Comml Svcs-Market Rsrch",
  "ibd_group_rank": 12,
  "eps_growth_qq": 30
}
```
`rs_rating` / `stage` / `composite_score` 正是"多显示一个字段"需要的。

**网络坑**：实测中出现一次 `SSLEOFError(8, 'EOF occurred in violation of protocol')`
（`uvx stockscreen-mcp` 拉 manifest 时），重跑即好。公网依赖不是 100% 稳定——
**再次印证 10.5 的降级要求**：拿不到显示"无数据"，重试有限次，不填 0、不猜。

### 10.8 静态站实际文件结构（2026-12-10 实测）

这一节是**真抓下来看过的结构**，明天照着拼 URL 就行，不要再猜。

#### 拼路径规则（这里踩过坑，必须照做）

1. 先取索引：`https://xang1234.github.io/stock-screener/static-data/manifest.json`
2. 从索引里拿 `data_root`，形如 `g/20261209T070350Z-0a161fb4/`
3. 数据文件 = `static-data/` + `data_root` + `path`
   （索引里的 `assets.*.path` 和 `pages.*.path` 都是**相对 data_root**）

**坑**：不拼 `data_root`、直接请求 `static-data/markets/us/scoreboard.json` → **返回空**，
`json.load` 直接报 `Expecting value: line 1 column 1`。必须带版本目录。

#### manifest.json（约 20KB）关键字段

```json
{
  "as_of_date": "2026-12-08",
  "generated_at": "2026-12-09T07:03:50Z",
  "data_root": "g/20261209T070350Z-0a161fb4/",
  "default_market": "US",
  "rs_formula_version": "balanced-horizon-percentile-v2",
  "rs_universe_size": 1784,
  "features": {"breadth": true, "charts": true, "groups": true,
               "opportunity_state": true, "options": true, "rrg": true, "scan": true},
  "assets": {
    "scoreboard":        {"path": "markets/us/scoreboard.json"},
    "groups_matrix":     {"path": "markets/us/groups_matrix.json"},
    "groups_rrg":        {"path": "markets/us/groups_rrg.json"},
    "factor_attribution":{"path": "markets/us/factor_attribution.json"},
    "charts":            {"path": "markets/us/charts/index.json", "symbols_total": 2253},
    "options":           {"path": "options/manifest.json"},
    "cot":               {"path": "cot/index.json"},
    "breadth_contributors": {"index_path": "markets/us/breadth/contributors/index.json"}
  },
  "pages": {
    "home":    {"path": "markets/us/home.json"},
    "breadth": {"path": "markets/us/breadth.json"},
    "groups":  {"path": "markets/us/groups.json"},
    "scan":    {"path": "markets/us/scan/manifest.json"}
  },
  "markets": {"US": {...}, "CA": {...}, ...}   // 12 个市场，各自 assets/features/freshness
}
```

**注意 `rs_universe_size: 1784`**——US 的 RS 池只有 1784 只，不是 10.1 里说的 ~8000。
我们清单里的冷门票是否在这 1784 里，**必须先验证覆盖率**，缺就报缺、不填 0。

#### home.json（US，首页聚合）

顶层：

| 键 | 类型 | 内容 |
|---|---|---|
| `as_of_date` | str | `2026-12-08` |
| `market_health_exposure` | dict | **16 键**，见下 |
| `dashboard_sections` | dict | 6 键：`chart_entries` / `correction_survivors` / `default_filters` / `leaders` / `rows_by_symbol` / `top_candidates` |
| `scan_summary` | dict | `rows_total: 10050`、`default_filtered_rows_total: 1144`、`top_results` |
| `top_groups` | list | 10 条，见下 |
| `key_markets` | list | 9 |
| `freshness` | dict | 12 |

`market_health_exposure` 实测字段：

```
benchmark_symbol: "SPY"    exposure_score: 16.2
stance: "Correction — In Cash"   cycle_state: "rally_attempt"   trend: "neutral"
distribution_day_count: 8        follow_through_day: false      rally_day: 11
vix: 21.83                       breadth_divergence: {5 键}      components: {9 键}
history: [125 条]                ← **大盘评分自带 125 天历史**
```

`dashboard_sections.rows_by_symbol`：**全市场 10050 行**，每行字段（样本）：
`rs_rating` / `rs_rating_1m/3m/12m` / `beta_adj_rs` / `stage` / `composite_score` /
`canslim_score` / `canslim_rating` / `minervini_score` / `adr_percent` / `action_state` /
`current_price` / `company_name` / `correction_survivor` / `applicable_screeners`。
**一次 HTTP 拿全市场 RS，不用逐只调 `get_stock`。**

`top_groups` 样本：

```
industry_group: "Soap & Clng Preparatns"  rank: 1
avg_rs_rating: 87.0   median_rs_rating: 88.0   num_stocks: 3
pct_rs_above_80: 100.0
rank_change_1w: 1  rank_change_1m: 2  rank_change_3m: 178  rank_change_6m: 128
```

#### scoreboard.json（约 160KB）

顶层只有 `cohorts`（105 条）+ 元信息：
`schema_version: "static-scoreboard-v1"`、`benchmark: "SPY"`、`recording_since`、
`scored_since`、`ledger_through`、`missing_sessions`。
**候选榜在 `home.json` 的 `dashboard_sections`，不在 scoreboard 顶层**（10.7 的措辞不准）。

#### 价值判断（对我们的缺口）

| 数据 | 位置 | 价值 |
|---|---|---|
| 全市场扫描行（含 RS/composite/stage） | `home.json` → `dashboard_sections.rows_by_symbol` | **最高**：一次拿全，PLAN-19 的主需求 |
| 大盘健康 + 125 天历史 | `home.json` → `market_health_exposure` | **高**：派发日/FTD/VIX/宽度背离我们完全没有，且自带历史 |
| 行业组排名 + 名次变化 | `home.json` → `top_groups` | 中高：我们的概念组没有 1W/1M/3M/6M 变化 |
| 调整期幸存者 | `dashboard_sections.correction_survivors` | 中：抗跌票视角 |
| 候选/领先榜 | `top_candidates` / `leaders` | 中：我们有自己的规则 |
| 市场宽度（T2108、52 周高低、4% 涨跌比） | `pages.breadth` → `markets/us/breadth.json` | 中高：我们完全没有 |
| RRG 相对轮动 | `groups_rrg.json` | 中：可视化，不是数字 |
| 期权 / 期货持仓 / 因子归因 | `options/` `cot/` `factor_attribution` | 低：离我们远 |

#### 两个必须记住的事实

1. **`as_of_date = 2026-12-08` 是正常的，不是数据缺失。**
   对方取的是"最后一个**已收盘**交易日"；美东 12-09 当天尚未收盘时，12-08 就是最后一个完整交易日。
   拉取时刻是美东 12-09，`session_lag` 显示 1 天滞后、`state` 显示 `stale`（它把未收盘的当天也计入判断），
   这都是**预期行为**，不代表对方漏发。等美东 12-09 收盘并发布后，`as_of_date` 自然变成 12-09。
   **不要把这个 `stale` 当成故障信号，也不要因此去补抓。**
2. **`as_of_date` 与我们本地最新 Bar 可能差一天**：两处日期都要显示，不冒充同一天（10.4 已写）。

---

## 十一、与我们的差异速查

| 维度 | 对方 | 我们（PLAN-19 / 17） |
|---|---|---|
| 排名池 | 全市场 **1784**（US 实测 `rs_universe_size`） | 直接取对方值，不自己排名 |
| RS 窗口 | 7 窗（1d/1w/1m/3m/6m/9m/12m） | 5 加权窗（21/63/126/189/252） |
| RS 权重 | 0.20/0.30/0.20/0.15/0.15 | **同左** |
| 百分位 | 并列平均名次 + 二次百分位 | **同左** |
| 组定义 | IBD CSV 人工策展 | `watchlist.json` 概念分组 |
| 组分数 | 组内 overall_rs 简单平均 | **同左** |
| 组展示 | Top 10 | 全部 25 组 |
| 大盘评分 | 50 分起 + 距离/派发日/VIX/net4% + 硬上限 + FTD 保底 | **同左**（VIX 后置） |
| 存储 | PostgreSQL 表 | 本地 JSONL（`l2-compute/output/`） |
| 进判定 | 对方自己的策略 | **不进我们的 `decide.py` / 额度 / 账本** |

**一句话**：算法本身照抄，差别只在"在哪个池子里排名"和"产物落在哪"。
我们的 RS=90 表示"跑赢我们清单内 90%"，**不能与对方的全市场 RS 混用**。
