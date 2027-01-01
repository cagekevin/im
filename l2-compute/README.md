# L2 · 计算层

> **这一层只做计算。没有判断，没有意图，没有配置。**

---

## 一、它是什么

**输入一根 Bar，输出这根 Bar 的事实。**

```
Bar（价格） → [公式] → Fact（梯子 + CD + 位置 + 距离）
```

事实是"已经发生过的东西"：2026-12-01 那根日线，它的梯子在哪、
有没有 CD，**那天就定死了**。今天算、明天算、十年后算都是同一个答案。

所以：**算一次，存永久，永不修改。**

---

## 二、它不是什么

| 不做 | 为什么 |
|---|---|
| 不判断"该不该开仓" | 那是 L3 |
| 不判断"谁强谁弱" | 那是 L3 |
| 不读 `config/` | 配置 = 意图，归 L3 |
| 不读 `events.jsonl` | 谁持仓是 L3 的事 |
| 不决定"要算哪些周期" | 调用方传进来 |
| 不决定"要算哪些标的" | 调用方传进来 |
| 不写页面、不发通知 | 那是 L3 |

**判断权 100% 在 L3。L2 是哑巴管道。**

---

## 三、文件清单（每个文件只干一件事）

| 文件 | 干什么 |
|---|---|
| `indicators.py` | **公式 owner**：EMA / 梯子 / CD / 涨跌 / 分位 |
| `bars.py` | **读**：L1 原始 K 线 → Bar 序列。**不计算任何指标** |
| `scan.py` | **算**：Bar → Fact / Signal。**唯一的公式调用点** |
| `periods.py` | 周期名的语法 + "5 个交易日"换算 |
| `metrics.py` | 可选指标开关：哪些算进事实表 |
| `paths.py` | 项目根 + 路径显示口径 |
| `l2_in.py` | **总输入口**：读 L1 |
| `l2_out.py` | **总输出口**：写事实（不提供数据查询） |
| `sector_metrics.py` | 板块/概念层聚合指标（复用 indicators 公式） |
| `chanlun.py` | 缠论引擎的唯一调用入口（输入桥梁 + 输出裁剪） |
| `chanlun_core.py` | 缠论引擎本体（原样搬运，不改口径） |
| `chanlun_chart.py` | 缠论结构 → 图表数据（原样搬运） |
| `chanlun_screen.py` | 缠论多周期选股判据与快照 |
| `_boot_l2.py` | sys.path 唯一设置点 |

**不在本层的**：`filelock` / `appendlog` / `timeutil` / `atomic_json` / `envfile` 在 `common/`——它们与业务无关，多层共用，不属于"计算"。

---

## 四、怎么算

### 4.1 公式只有一份

**`indicators.py` 是公式的唯一 owner。**

```python
ema(values, n)                  # 指数移动平均
ladder(highs, lows)             # 蓝梯 + 黄梯，六条线
cd_signals(closes, highs, lows) # CD 抄底 / 卖出
return_over_n(closes, n)        # N 日涨跌
distance_from_high(closes, n)   # 距 N 日高点
```

**别的文件只许调用，不许重写。**
`test_layering.TestOneFormulaOnePlace` 守着这条。

### 4.2 一根 Bar 算一次

`scan.scan_one()` 是**唯一的计算点**：

```python
def scan_one(symbol, level):
    bars = load_bars(symbol, level)        # 读 L1
    lad = indicators.ladder(highs, lows)   # 梯子算一次
    cd  = indicators.cd_signals(closes, highs, lows)  # CD 算一次
    fact = compute_fact(..., lad=lad, cd=cd)   # 两者都进 Fact
    signals = detect_signals(..., lad=lad, cd=cd)  # 复用，不再算
    return fact, signals
```

**梯子和 CD 各算一次，都进 Fact。之后谁都不许再算。**

验收：`grep "indicators.ladder\|indicators.cd_signals"` 只应命中 `scan.py`。

**读和算是分开的两个文件**：
- `bars.py` 管 IO（读文件、转格式、丢未收盘 Bar、周线聚合）
- `scan.py` 管计算（调公式、组 Fact、出 Signal）

混在一起的代价：改一个公式要翻过几百行的读文件逻辑，
而且"哪里在碰磁盘"说不清楚。

历史回填用 `scan_history()`：同样是算一次整段，取每一根。

### 4.3 Fact 是什么

```python
@dataclass
class Fact:
    symbol: str
    level: str
    asOf: str          # 这根 Bar 的收盘时刻
    close/open/high/low: float
    blueUpper/blueLower/blueMid: float      # 蓝梯
    yellowUpper/yellowLower/yellowMid: float # 黄梯
    position: int      # 2 站上 / 1 带内 / 0 跌破
    blueOverYellow: bool
    bars: int          # 参与计算的根数
    cdBuy: bool        # 这根 Bar 上有 CD 买点
    cdSell: bool       # 这根 Bar 上有 CD 卖点
    chg20/chg60: float        # 20 / 60 日涨跌 %
    distHigh: float           # 距 250 日高点 %
    pct250: float             # 自身 250 日价格分位
    distBlueUpper: float      # 距参考沿 %（站上=上沿，其余=下沿；正=在沿上方）
```

**没有 `rev`、没有 `calcRev`**——公式就那一套，没有"新算法"，不需要版本。

**没有 `ageDays`**——那是"相对今天"的派生量，不是 Bar 的事实。

### 4.4 CD 是 Bar 的属性

`cdBuy` 说的是**这根 Bar 上有没有 CD**，不是"最近几天"。

要问"5 日内有没有 CD"，数最后 N 行：

```python
any(f.cdBuy for f in facts[-N:])
```

**不要另存一个 `cdBuyIn5d` 字段**——那是查询结果，不是事实。

### 4.5 可选指标有开关

**默认只开交易线在用的 5 个，其余关闭。**

```python
# metrics.py
ENABLED = {"chg20", "chg60", "distHigh", "pct250", "distBlueUpper"}
```

打开更多（或临时全开）：

```bash
L2_METRICS=chg20,chg60,ma200SlopeZ python ...
```

**关掉的指标不写进事实表的行里**——不是写 null。

```
字段不存在 = 指标关着，本来就没算
字段是 null = 算了但算不出（数据不够）
```

两者语义不同，处理方式也不同：前者打开开关重算，后者要补数据。
混在一起，读的人分不清"没算"和"算不出"。

### 4.6 多周期共振不在 L2

多周期共振（“几个周期在说同一件事”）归 L3：L2 只产每个周期自己的 `Fact`，
不在计算层拼跨周期结论。看实现去 `trading_system/executor.py`。

---

## 五、怎么存

### 5.1 一张表，一行 = 一根 Bar 的全部事实

```
output/facts/{level}/{symbol}.jsonl
```

```json
{"asOf": "2026-12-04T16:00:00-05:00",
 "close": 728.08, "open": 734.11, "high": 736.2, "low": 725.665,
 "blueUpper": 743.501, "blueLower": 731.9017, "blueMid": 737.7014,
 "yellowUpper": 753.1666, "yellowLower": 744.3292, "yellowMid": 748.7479,
 "position": 0, "blueOverYellow": false, "bars": 747,
 "cdBuy": false, "cdSell": false,
 "chg20": -0.67, "chg60": -3.69, "distHigh": -6.55,
 "pct250": 44.4, "distBlueUpper": -2.07}
```

**为什么一张表**：梯子和 CD 是**同一根 Bar 的两个属性**，来自同一次计算。
拆成两张表就是把一条记录劈成两半，查的时候还要拼回去——拼错没人看得出来。

**以后加任何指标，就往这一行加字段（可选指标登记在 `metrics.ALL`，不进 `CORE_FIELDS`）。** 不建新表、不改结构。
字段只定义在 `Fact`（`l2_out.py`），`CORE_FIELDS` 从它派生。
只有已收盘 Bar 进最终事实表；只追加更大 `asOf`，同/旧位置整批拒绝。
老表缺 core 字段或启用中的无条件可选指标时，`scan.fill()` 报缺（`schema_old`），
不改写、不在运行时重建；schema 升级如确需处理，离开运行时作为一次性离线治理单独决定。

### 5.2 为什么按 symbol 分文件

读总是按标的读（"SPY 的历史"）。按 symbol 一个文件 → 查一只票只读一个文件。

按 level 存一个大文件 → 查一只票要扫全表。

### 5.3 不提供数据查询

`l2_out.py` 是事实表唯一读写入口：唯一公开写入口 `append_facts(facts)` 只收 `Fact`
批次（`scan.fill()` 整批算完后一次调用；`append_facts` 从盘上读旧表，整批校验通过
才逐文件原子写入平铺事实表）；行表写/合并是私有实现，没有 `replace`/`rebuild`、
没有公开的行表写入口。读者用 `read_fact_rows(level, symbol)` /
`facts_path(level, symbol)`。正常系统每天一次批处理，不建代目录、指针或请求钉代。
`facts_state()` 只用于自检缺口：缺字段/短历史残表/周线旧行由 `scan.fill()` 进 `gap`
报缺，不自动重建。

**L2 不提供 `load_*`。** 读是读者的事——谁要用谁自己读文件。

L2 提供读接口就是在替上层决定"该怎么查"，
而"该怎么查"取决于上层要什么，L2 不知道。

### 5.4 同一根 Bar 只写一次

增量只算事实表最新 `asOf` 之后的新 Bar；同 `asOf` 跳过，不重算、不覆盖。
唯一写入口 `append_facts()` 对同/旧 `asOf` 整批拒绝，旧行保持原样。

**事实是已经发生过的东西，同一根 Bar 不可能有两个状态。**
没有这条约束，同一天跑两次就会写两行同样的数据——
那不是"追加历史"，那是把同一件事记了两遍。

### 5.5 历史回填

`scan_history(symbol, level)` 把全部历史 Bar 算成 Fact 列表。

**不是逐根重算**：`ladder()` 和 `cd_signals()` 本来就返回与 bars 等长的序列。
算一次整段，取每一根即可。

实测：SPY 658 条 Fact，0.03 秒；81 只全量回填 53345 行，3.1 秒，约 23MB。

## 六、输入：从哪来

`l2_in.py` 是**总输入口**，L2 读外部世界只能经它：

```python
kline_doc(symbol, level)      # 读一只票一个周期的原始 K 线
kline_symbols(level)          # L1 在某个周期有哪些标的
kline_exists(symbol, level)   # L1 有没有
adapter_dir(name)             # L1 某个适配器的目录
```

**L2 不自己拼 `l1-base/` 路径，不自己 `open()` K 线文件。**

---

## 七、边界：一律报出来，不猜

L2 遇到算不了的情况，**只做一件事：报出来**。

| 情况 | L2 做什么 |
|---|---|
| K 线文件不存在 | 返回 `gap = "no_file"` |
| 只有 1 根 Bar | 返回 `gap = "low_bars:1"` |
| 数据是残缺 Bar | `load_bars` 丢掉它（`drop_unclosed`） |
| 文件损坏 | 返回 `gap = "unreadable"` |

**不猜、不兜底、不自动修、不用代理值。**

`gap` 由调用方（L3）决定怎么处理——那是 L3 的事。

---

## 八、红线（由测试守着）

| 红线 | 守着它的测试 |
|---|---|
| 公式只有一份 | `test_layering.TestOneFormulaOnePlace` |
| 不 import L3 | `test_layering.TestL2DoesNotKnowL3` |
| 不自己拼 L1 路径 | `test_layering.TestL2ReadsOnlyThroughL2In` |
| 零正则 | `test_rules_enforced.TestNoRegex` |
| 不硬编码路径 | `test_rules_enforced.TestNoHardcodedPaths` |
| 不造假数据 | `test_rules_enforced.TestNoFakeData` |

---

## 九、一句话

**Bar 进来，事实出去。算一次，存永久。**
