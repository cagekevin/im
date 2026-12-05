# Plan 7 · 分层修正

> 起因：2026-12-05 用户指出
> 「L1 提供元数据，L2 是加工数据，比如计算出 EMA 之类的，L3 只讲意图，从 L1 和 L2 去拿。」
> 「配置只能在 L3，因为 L3 要发意图。」
> 「允许哪些周期是 L1 自己的事，L3 只说我要哪些；L1 提供不了，就让 L2 算出来。」

---

## 零、先说清楚：哪些对，哪些错

**不是全错。** 数据流、事件流、公式这些骨架是对的，错的是**职责归属**——几个东西放错了层。

### 对的（不用改）

| # | 对的地方 | 证据 |
|---|---|---|
| 1 | L1 只搬不加工 | `l1-base/` 只有 adapter / fetch，没有一处算指标 |
| 2 | L2 只算数不判断 | `indicators.py` 的 `ladder(highs, lows)`、`cd_signals(...)` 签名里没有周期、没有阈值 |
| 3 | 事件流只追加 + 幂等 | `writer.append` 锁 + 幂等键；`events.derive` 纯函数推导 |
| 4 | 写入口只有一个 | 页面 / CLI / 机器人三条路都走 `writer.append` |
| 5 | 判断只有一个出口（业务上） | 只有 `decide.decide()` 产出 open / close / skip |

### 错的（这个 Plan 要修）

| # | 错的地方 | 一句话 |
|---|---|---|
| E1 | **配置散在三处**，没人说清谁是"意图" | `rules/config/params.json`、`data/watchlist/symbols.json`、`l3-analysis/concepts/concepts.json` |
| E2 | **周期表写死在 L2 的代码里** | `constants.LEVELS = ("weekly","daily","4h","2h","30m")`——这是替 L1 声明"我有什么" |
| E3 | **L3 没有代码实体** | `decide.py` 住在 `l2-processing/`（名字叫加工层） |
| E4 | **L3 有两个出口** | `decide.py` + `server/app.py`（后者自己挑 Decision、自己查池） |
| E5 | **缺口被默认值盖住** | 周线没有 → `resonance = 1` → 页面显示"共振 1 级"，像算过一样 |

---

## 一、三层各自干什么（一个例子贯穿）

拿 SPY 的 2026-12-03 这根日线举例。

### L1：提供元数据

**它回答："源给了我什么？"**

```
US.SPY 2026-12-03  O=738.00  H=741.20  L=737.50  C=739.18  V=...
```

原样落盘到 `data/kline/daily/US.SPY.json`，一个数都不改。
L1 不知道自己被用来干什么，也不知道 L3 想要什么。

### L2：加工数据

**它回答："按公式算出来是多少？"**

```
EMA(High,24) = 744.13   ← 蓝梯上沿
EMA(Low,23)  = 732.47   ← 蓝梯下沿
收盘 739.18 在带内       ← position = 1
```

产出 **Fact**（客观量）和 **Signal**（形体上发生了什么：cd_buy / cross_up …）。
L2 不说"该买"，只说"穿出了"。

### L3：只讲意图

**它回答："我要干什么？"**

```
SPY 在观察池 + 今天穿出上沿 + 没持仓 + 额度够
→ 意图：开 1 万
```

产出 **Decision**。L3 需要三样东西：

| 来源 | 拿什么 |
|---|---|
| **L1** | 有没有这只票、有没有这个周期的数据、最新到哪天 |
| **L2** | 算出来的 Fact / Signal（梯子值、位置、CD、穿出） |
| **L3 自己的配置** | 我要看哪些票、要哪些周期、本金多少、单笔多少、同概念最多几笔、六条纪律 |

**关键：那三样东西，前两样是"拿来的"，第三样是"自己定的"。**
配置 = 自己定的 = 意图 = **只能放在 L3**。

---

## 二、逐条错误与改法

### E1 · 配置散在三处，只有一处是合法位置

| 现在在哪 | 内容 | 是什么 | 该在哪 |
|---|---|---|---|
| `rules/config/params.json` | 本金/单笔/额度档/同概念上限/佣金 | **意图** | L3 ✅（位置对，归属要写明） |
| `data/watchlist/symbols.json` | 我要看这 81 只 | **意图** | ❌ 在 `data/`（L1 的地盘） → 移到 L3 |
| `l3-analysis/concepts/concepts.json` | 这几个算一个概念 | **意图** | L3 ✅ |
| `rules/config/levels.json`（我上一版建的） | 五个周期 + 收盘规则 + 默认周期 | **四种东西混在一起** | ❌ 拆开，见 E2 |

**改**：所有"我要什么"的文件集中在 L3 目录，`data/` 下只剩抓下来的数据。

**判据**：`find data/ -name "*.json" | xargs grep -l "symbols\|want\|capital"` → 应为空。

### E2 · 周期表写死在 L2 代码里

```12:16:l2-processing/constants.py
LEVELS = ("weekly", "daily", "4h", "2h", "30m")
```

**错**：这一行在替 L1 回答"我有什么"。而磁盘事实是：

| 周期 | 实际文件 | L1 支持吗 |
|---|---|---|
| daily | 122 只 | ✅ 拉了 |
| 30m | 4 只 | ✅ 能拉，没拉全 |
| 2h / 4h | 各 1 只 | ✅ 能拉，没拉全 |
| **weekly** | **0（目录不存在）** | ✅ **能拉**（`periods.mjs` 有 `weekly: {ktype: 3}`），没拉 |
| 60m | 1 只 | ✅ 能拉，代码里却不认 |

**改**：
1. 删掉 `constants.LEVELS`
2. 新增 `paths.l1_levels()`：扫 `data/kline/` 下的子目录，返回 `{level: {"symbols": n, "latestBar": "..."}}`——**这就是 L1 的回答**
3. L3 的配置里写 `"want": ["daily", "30m"]`——**这是 L3 的意图**
4. L2 收到 `level` 参数就算，不判断"该不该算"

**判据**：往 `data/kline/` 加一个 `60m/` 目录，不改一行代码，它出现在可选周期里。

### E3 · L3 没有代码实体

```
l2-processing/decide.py    ← 唯一发意图的代码，住在"加工层"目录
```

**改**：搬到 `l3-analysis/trading_system/decide.py`。

引用关系（改完是单向的）：

| 谁 | import 谁 | 方向 |
|---|---|---|
| `l3/decide.py` | `money` / `paths` / `concepts`（L2 的叶子工具） | L3 → L2 ✅ |
| `executor.py` | `decide` | 执行 → L3 ✅ |
| `server/app.py` | `decide` | 呈现 → L3 ✅ |
| `scan.py` / `indicators.py` | **不许 import decide** | L2 不依赖 L3 ✅ |

**代价**：5 处 `sys.path` + 5 处 `import` + 1 个 `__init__.py`。
风险是"文档目录里混进 .py"——**取舍：分层可见 > 目录整齐**。

**判据**：`ls l2-processing/decide.py` 不存在；`grep -n "import decide" scan.py indicators.py` 为空。

### E4 · L3 有两个出口

```185:205:l2-processing/server/app.py
d = next((x for x in b["decisions"] if ...), None)
if d is None:
    in_pool = any(...)
    if not in_pool: return _err(422, "not_in_pool", ...)
    return _err(422, "no_signal", ...)
if d.action != "open": ...
```

**错**：呈现层在替 L3 决定"这笔能不能开"。它不产出 Decision，但效果一样——**判断权有两个出口**。

**改**：

```
decide.open_verdict(b, symbol, level)    → 意图是什么（含原因码）
decide.remove_verdict(b, symbol, level)  → 移不移得出去
```

`app.py` 只做：校验请求字段 → 调 verdict → 写事件或回 422。

**判据**：`grep -nE "action ==|in_pool|already_open" server/app.py` → 只剩原因码透传。

### E5 · 缺口被默认值盖住

```46:46:l2-processing/decide.py
resonance: int = 1
```

**错**：周线没有 → 共振级（周→日→4h→…）**第一层就断了** → 算不出来。
现在填 1，等于"假装算过，结果是 1 级"。这是最坏的一种缺口：**缺口被伪装成一个合法值**。

**改**：
- 共振级改成 `None`，表示"算不出"
- 排序时"算不出"排最后，`detail` 写"共振级算不出（周线缺失）"
- 不许用 1 兜底

**判据**：删掉 `data/kline/weekly/` → 观察池里的共振级显示"算不出"，不显示"1 级"。

### E6 · 周线：L1 能拉就拉，拉不到让 L2 算

**三层递进，不是"归谁"的问题：**

| 情况 | 谁负责 | 现在 |
|---|---|---|
| L1 能提供（`periods.mjs` 有 weekly ktype 3） | **L1 拉** | ❌ 没拉 |
| L1 拉不到（源不支持 / 额度不够） | **L2 从日线聚合**（按自然周取 O/H/L/C，落盘标 `derivedFrom: "daily"`） | ❌ 没实现 |
| 两条都断 | 报缺口（`l1_no_weekly` / `aggregate_failed`），进 anomalies | ❌ 被 `resonance = 1` 盖住 |

**"L1 没有"不是终点。** L1 只有元数据；元数据不够时，L2 要用已有元数据算出来。

**判据**：
- 跑一次 L1 拉取 → `data/kline/weekly/` 有 122 个文件
- 删掉 weekly 目录 → 跑 scan 自动聚合，文件里带 `derivedFrom`
- 连 daily 也删 → 报 `aggregate_failed`，异常清单可见

### E7 · `read_model` 直接调 `executor.build()`

它跳过层边界，直接调编排层。

**现状可接受**（`build()` 是唯一一轮状态入口，避免第三条链路），但要写清：
`read_model` 调它 = "我要这一轮的完整状态"，不是"我自己算"。
加守卫测试：`read_model` 不许 import `scan` / `decide`。

**判据**：`grep -n "import scan\|import decide" server/read_model.py` → 空。

### E8 · 前端拿着一份规则文本（已改一半）

`RULES` 六条纪律、`STATUS` 状态名、`LEVELS` 周期表原来都写死在 `app.js`。

**改**：全部由 `/api/health` 下发（周期表的来源是 **L1 探测**，不是配置）。
**判据**：`grep -nE "站上蓝梯|可开仓|破位就走" server/web/app.js` → 只剩注释。

---

## 三、搬 `decide.py` 进 L3（详细做法）

E3 只说"L3 没有代码实体"。这一节说**怎么搬、动哪些行、怎么回滚**。

### 3.1 现状与目标

```
现状：
l2-processing/
├── decide.py          ← 唯一发意图的代码，住在"加工层"目录
├── executor.py        ← 执行层，import decide
├── scan.py            ← L2，算数
├── indicators.py      ← L2，公式
└── server/
    ├── app.py         ← 呈现层，import decide（还要收判断权，见 E4）
    └── read_model.py  ← 呈现层

目标：
l3-analysis/trading_system/
├── decide.py          ← L3，只发意图
├── __init__.py        ← 新加，让它成为包
└── （其余 .md 文档不动）

l2-processing/
├── scan.py / indicators.py / concepts.py / store.py   ← L2 只算数
├── executor.py / writer.py / events.py / notify.py    ← 执行层
└── server/                                            ← 呈现层
```

### 3.2 依赖方向（改完必须单向）

| 文件 | 现在 import | 改后 import | 方向 |
|---|---|---|---|
| `l3/decide.py` | `money` `paths` | 不变 | L3 → L2 的叶子工具 ✅ |
| `l2/executor.py` | `import decide` | 从 L3 路径导入 | 执行 → L3 ✅ |
| `l2/server/app.py` | `import decide` | 从 L3 路径导入 | 呈现 → L3 ✅ |
| `l2/server/read_model.py` | `import decide`（翻译原因码） | 从 L3 路径导入 | 呈现 → L3 ✅ |
| `l2/scan.py` | 不 import decide | **保持不 import** | L2 ↛ L3 ✅ |
| `l2/indicators.py` | 不 import decide | **保持不 import** | L2 ↛ L3 ✅ |

**没有循环**：`decide` 只依赖 `money` / `paths`，这两个是叶子模块，不知道 `scan` / `events` / `writer` 的存在。

### 3.3 要动的具体位置

| # | 文件 | 改什么 |
|---|---|---|
| 1 | `l2-processing/decide.py` | 整个文件移到 `l3-analysis/trading_system/decide.py`；文件头的 `sys.path.insert` 加一行指向 `l2-processing`（否则找不到 `money` / `paths`） |
| 2 | `l3-analysis/trading_system/__init__.py` | 新建空文件 |
| 3 | `l2-processing/executor.py` | 顶部加 `sys.path.insert(0, <l3 路径>)`；`import decide as decide_mod` 不变 |
| 4 | `l2-processing/server/app.py` | 同上，加 L3 路径 + `import decide` |
| 5 | `l2-processing/server/read_model.py` | 同上（它用 `decide.REASONS` 翻译原因码） |
| 6 | `l2-processing/tests/test_engine.py` | 加 L3 路径 |
| 7 | `l2-processing/tests/test_events_api.py` | 加 L3 路径（它 `import decide` 构造 Decision） |

### 3.4 代价与风险（说清楚，不藏）

| 项 | 内容 |
|---|---|
| 改动文件数 | 7 个 |
| 新增代码 | 每个文件 2 行（`sys.path.insert`），共约 14 行 |
| 风险 1 | `l3-analysis/trading_system/` 里全是 `.md`，混进 `.py` 显得不整齐。**取舍：分层可见 > 目录整齐** |
| 风险 2 | 如果哪天有人从 `l3-analysis/` 里 import 了 `l2-processing` 的东西却忘了加路径，会 `ModuleNotFoundError`。**缓解：在 `decide.py` 顶部用 `os.path.dirname(__file__)` 相对定位，不用绝对路径** |
| 风险 3 | `git mv` 之后历史会断（文件改名）。**可接受**，diff 里仍能看出内容没变 |

### 3.5 回滚

```bash
git mv l3-analysis/trading_system/decide.py l2-processing/decide.py
# 撤掉 7 个文件里的 sys.path 那两行
```

### 3.6 判据（可执行）

```bash
# ① L2 里不该再有 decide.py
test ! -f l2-processing/decide.py && echo "OK"

# ② L3 里有
test -f l3-analysis/trading_system/decide.py && echo "OK"

# ③ L2 不依赖 L3（反向依赖检查）
grep -n "import decide" l2-processing/scan.py l2-processing/indicators.py \
    l2-processing/concepts.py l2-processing/store.py
#   → 必须为空

# ④ 全链路能跑
python3 -m unittest discover -s tests
python3 l2-processing/executor.py --level daily
```

---

## 四、分段交付

| 段 | 内容 | 闸门 |
|---|---|---|
| **P7-a** | 能力探测：`paths.l1_levels()`；删 `constants.LEVELS`；`events.VALID_LEVELS` 改动态 | 加目录不改代码就出现 |
| **P7-b** | 意图归位：配置集中到 L3；`symbols.json` 移出 `data/`；`levels.json` 只留 `want` + `defaultLevel` | `data/` 下无"我要什么" |
| **P7-c** | 对账留痕：`意图 ∩ 能力` → anomalies（`level_missing` / `level_partial` / `symbol_missing`） | 30m 只有 4 只时必须说出来 |
| **P7-d** | 搬 `decide.py` 进 L3 | L2 里没有 decide.py |
| **P7-e** | 收判断权：`open_verdict` / `remove_verdict` | app.py 无业务 if |
| **P7-f** | 缺口不伪装：共振级"算不出"与"1 级"分开 | 删周线 → 显示"算不出" |
| **P7-g** | 周线两条路：L1 拉 / L2 聚合 / 都断就报 | 删 weekly 自动聚合 |

**顺序理由**：先 a（能力从哪来），b 才有依据；d 在 e 之前（先立位置再收回判断权）；f 依赖 c；g 依赖 f。

---

## 五、不做

| 不做 | 为什么 |
|---|---|
| 重写前端 | 只改数据来源，不改布局 |
| 改 `indicators.py` 的公式 | 公式是 L2 的资产，不在本次范围 |
| 给 L2 加"读配置"的能力 | 那是这次要消灭的东西 |
| 顺手实现共振级算法 | 本次只把"算不出"如实表达出来，真算法另开任务 |
| 把 `executor` / `server` 也搬出 `l2-processing` | 再搬是四层大重构，另开一版 |

---

## 六、做完的标志

- [ ] `grep -rn "LEVELS = (" l2-processing/` 无命中
- [ ] 加一个 `data/kline/60m/` 目录，不改代码就出现在可选周期里
- [ ] L3 的 `want = ["daily","30m"]`，30m 只有 4 只 → 异常清单出现 `level_partial`
- [ ] `ls l2-processing/decide.py` 不存在；`ls l3-analysis/trading_system/decide.py` 存在
- [ ] `grep -n "import decide" l2-processing/scan.py l2-processing/indicators.py` 为空
- [ ] `grep -nE "action ==|in_pool|already_open" server/app.py` 只剩原因码透传
- [ ] 删 weekly → 自动聚合（带 `derivedFrom`）；再删 daily → 报 `aggregate_failed`，共振级显示"算不出"
- [ ] `data/` 下没有任何"我要什么"的文件
- [ ] `rules/config/levels.json` 里只有 `want` 和 `defaultLevel`

---

## 七、要一起改的文档

代码改完不算完。**这四份文档里现在写的是错的**，不改就会出现"代码按新规则跑、文档按旧规则描述"。

### 7.1 `rules/三层架构.md`

| 位置 | 现在写的 | 要改成 |
|---|---|---|
| 第 52–65 行「L2 数据加工层」 | "L2 只算数不判断" | 补一句：**L2 也不读配置**。要算什么（哪些周期、哪些标的）由调用方传参，L2 不自己决定 |
| 第 67–75 行「L3 大模型分析层」 | "L3 = 大模型判断" | 补一句：**交易系统里的 L3 是确定性规则（`decide.py`），不是模型**。判断权在 L3，与判断者是模型还是规则无关 |
| 层级铁律第 1 条 | "L1 是基础设施，按需查非自动灌" | 补：**L1 回答"有什么"（能力），L3 回答"要什么"（意图）；两者对不上必须留痕** |

### 7.2 `rules/所有权.md`

| 行 | 现在 | 改成 |
|---|---|---|
| 第 3 行（级别列表） | owner = `constants.LEVELS` | owner = **`paths.l1_levels()`（探测出来的事实）**；`levels.json` 只拥有"意图"（我要哪些） |
| 第 12 行（判定） | owner = `decide.decide` | 路径改为 `l3-analysis/trading_system/decide.py` |
| 新增一行 | — | **配置（意图）**：owner = `rules/config/*.json` + `l3-analysis/concepts/concepts.json` + L3 的标的清单；消费者只有 L3 |

### 7.3 `蓝黄梯子-架构设计.md`

| 位置 | 现在写的 | 要改成 |
|---|---|---|
| 2.5 节「每种原语谁能改」 | "**Level（周期枚举）✅ 能加**：加周期 = 加数据通道 + 加换算，不改公式" | 改成：**加周期是两件事**——① L1 有没有这个通道（探测）② L3 要不要它（意图）。两件事都满足才算"能加" |
| 2.5 节末尾 | "目前它只写在文档里，机器读不到。第一步要把它变成一份机器可读的配置" | 这句话现在要**分成两半**：能变的（意图）落 L3 配置；不能变的（公式）留在 L2 代码。**不要一份 JSON 装两层的东西** |
| 5.4 落位表 | Fact/Signal/Decision 都在 `l2-processing/output/` | Decision 是 L3 的产物，落位可以不变（产物跨层没问题），但要注明"**产出者是 L3**" |

### 7.4 `蓝黄梯子-HANDOFF.md`

| 位置 | 要加什么 |
|---|---|
| 2.2 模块清单 | `decide.py` 的路径改成 L3；补一行"L1 能力探测 = `paths.l1_levels()`" |
| 2.4 架构哪里不对 | 现在写的四条里，补上"配置归属"和"L3 没有代码实体"这两条（或指向本 Plan） |

### 7.5 `蓝黄梯子-PRD.md`

| 位置 | 现在写的 | 要改成 |
|---|---|---|
| 2.4 周期 | 五个周期并列，像都可用 | 每个周期标上**实际覆盖**：`daily 122 / 30m 4 / 2h 1 / 4h 1 / weekly 0`，缺的写清"L1 未拉"还是"L2 未聚合" |

---

## 八、这次写文档犯的错（自己记一笔）

第一版 Plan7 写了 9 条错误 + 搬 decide 的详细代价 + 要改的文档清单，约 340 行。
第二版重写"写明白一点"时，把这几节**压缩掉了**，掉到 261 行。

**教训**：用户说"写明白一点"= **写详细**，不是写短。
详略的标准不是行数，是**接手的人能不能照着做**。删掉"改哪些行""怎么回滚"，就变成了一段观点。
