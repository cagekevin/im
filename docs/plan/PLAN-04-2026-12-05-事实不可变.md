# 计划：事实不可变 + 不重复计算

> 2026-12-05 立。
> 前几版都在解决"怎么重算更快"，方向错了。正确的问题是：**为什么要重算？**

---

## 一、本质

**每一根历史 Bar 的状态，是已经发生过的事实。**

2026-12-01 那根日线，它的梯子在哪、有没有 CD——
**那天就定死了**，今天算、明天算、十年后算，都是同一个答案。

**梯子和 CD 是同一类东西：L2 算出来的客观数据。**
没有判断、没有意图、没有版本。

```
一根 Bar 的事实 = {
    价格:  close, open, high, low
    蓝梯:  blueUpper, blueLower, blueMid
    黄梯:  yellowUpper, yellowLower, yellowMid
    位置:  position, blueOverYellow
    CD:    cdBuy, cdSell
}
```

**这些值一次算出，永久保存，永不修改。**

---

## 二、重复计算在哪（实测）

### 2.1 请求级重复（最大）

```
页面请求 → executor.build() → scan_all() → 81 只 × 读 K 线 → 算梯子 + CD
```

**每次刷新重算一遍。** 实测 `build('daily')` 0.68 秒，`build_levels()` 1.26 秒。
而价格一天只变一次。

### 2.2 公式级重复

| 位置 | 问题 |
|---|---|
| `scan.scan_one` | 梯子算一次传两处（**已复用**） |
| `scan.detect_signals` | CD 在这里算，`compute_fact` 拿不到 → Fact 里没有 CD |
| `read_model._concepts` | 从 `signals` 反推 CD（第二数据源） |
| `read_model.stock` | 重算梯子 + CD（第三数据源，画图用） |
| `process.py` | 复盘线自己算梯子 + CD（第四数据源） |
| `executor.build_levels` | 曾对每只票每周期重算 CD 来数共振 |

**同一个公式被调了 5 处，结果必然分叉。**

---

## 三、设计

### 3.1 算一次：`scan_one` 里算全

```python
def scan_one(symbol, level):
    bars = load_bars(...)
    lad = indicators.ladder(highs, lows)      # 梯子算一次
    cd  = indicators.cd_signals(closes, ...)  # CD 也算一次
    fact = build_fact(bars, lad, cd)          # 两者都写进 Fact
    return fact
```

**梯子和 CD 各算一次，都进 Fact。之后谁都不许再算。**

### 3.2 存一次：按 symbol 累积落盘

```
output/facts/{level}/{symbol}.jsonl
  2026-12-01  {close, blueUpper, ..., cdBuy: true}
  2026-12-02  {close, blueUpper, ..., cdBuy: false}
  ...
```

**一根 Bar 一行，只追加。** 新的一天加一行，历史不动。

### 3.3 查一次：所有派生量从 Fact 数

| 问题 | 怎么答 | 成本 |
|---|---|---|
| 今天有 CD 吗 | `facts[-1].cdBuy` | O(1) |
| 5 日内有 CD 吗 | `any(f.cdBuy for f in facts[-N:])` | O(N) |
| 共振几级 | 跨 level 数窗口命中 | O(level×N) |
| 站上/带内/跌破 | `facts[-1].position` | O(1) |
| 穿出了吗 | 最后两行 position 变化 | O(1) |
| 蓝梯上沿 | `facts[-1].blueUpper` | O(1) |

**全是内存数数组。不读价格、不跑公式。**

### 3.4 页面读盘，不触发计算

```
页面请求 → 读 output/facts/**/*.jsonl → 组装 → 渲染
```

**页面不调 `executor.build()`。**

---

## 四、要删的（10 样）

| 删什么 | 为什么 |
|---|---|
| `rev` / `calcRev` | 没有新算法，不需要版本 |
| `cdBuyIn5d` / `cdSellIn5d` | 查询结果，不该存成字段 |
| 三态 `true/false/null` | 只有"有"和"没有" |
| `resonance.py` | 三行代码，不值得一个模块 |
| 按天落盘 `facts-YYYY-MM-DD.jsonl` | 改成按 symbol 累积 |
| `l2_out.load_facts(date)` | 改成 `load_facts(symbol, level)` |
| `read_model._concepts` 从 signals 反推 | 第二数据源 |
| `read_model.stock` 重算梯子/CD | 第三数据源 |
| `process.py` 自己算梯子/CD | 第四数据源 |
| `executor.build_levels` 重算 CD | 第五数据源 |

---

## 五、要改的（4 处）

### 5.1 `Fact` 只留事实字段

```python
@dataclass
class Fact:
    symbol: str
    level: str
    asOf: str
    close: float
    open: float
    high: float
    low: float
    blueUpper: float
    blueLower: float
    blueMid: float
    yellowUpper: float
    yellowLower: float
    yellowMid: float
    position: int
    blueOverYellow: bool
    bars: int
    cdBuy: bool = False       # 这根 Bar 上有 CD 买点
    cdSell: bool = False      # 这根 Bar 上有 CD 卖点
    chg20: float = None
    chg60: float = None
    distHigh: float = None
    pct250: float = None
    distBlueUpper: float = None
```

**没有 `rev`，没有 `ageDays`**（`ageDays` 是"相对今天"的派生量，不是 Bar 的事实）。

### 5.2 落盘按 symbol

```
output/facts/{level}/{symbol}.jsonl
```

写：追加一行。
读：整个文件读进来。

### 5.3 所有消费点读同一个 Fact

```python
# 入池
facts[-1].cdBuy

# 多周期共振
any(f.cdBuy for f in facts[-N:])

# 页面简表
facts[-1].cdBuy

# 概念共振
sum(1 for f in member_facts if any(x.cdBuy for x in f[-N:]))

# 详情页 CD 标记
[f.asOf for f in facts if f.cdBuy]

# 画图
[f.blueUpper for f in facts]
```

**六个地方，同一个数据源。**

### 5.4 复盘线也读同一份

`process.py` 不再自己算梯子/CD，改读 `output/facts/`。

---

## 六、效率

### 6.1 现在

```
页面请求: 0.68 秒（81 只 × 读 K 线 × 算公式）
共振统计: 额外 1.26 秒（3 周期全扫）
```

### 6.2 改后

```
页面请求: 读 81 个 jsonl（每个 ~747 行）→ 组装
          ≈ 几十毫秒
```

**一次读盘，所有问题都答了。**

### 6.3 日更

```
读 US.SPY.jsonl 最后 150 行（CD 预热）
  → 算今天这一根
  → 追加一行
```

**81 只 × 算 1 根 = 几秒。**

---

## 七、首次回填

**每只票的历史 Bar 全部算一遍、落一次盘。**

81 只 × 747 根 ≈ 6 万行，约 30MB。

**只做一次。** 之后每天只追加 81 行。

---

## 八、不做的事

| 不做 | 为什么 |
|---|---|
| 给派生量建缓存 | 会过期，且分叉后不知道该信哪个 |
| 页面里保留"现算兜底" | 两套路径必然分叉 |
| 给 Fact 加版本号 | 没有新算法 |
| 把窗口结果存成字段 | 那是查询 |
| 建 `resonance.py` | 三行代码 |
| 自动修数据（去重/继承/重算） | 那是替人做决定 |

---

## 九、验收：五个可观察的事实

1. **页面刷新不再让 CPU 抖动** —— 没在重算
2. **同一份落盘数据，两次查询结果完全一致** —— 纯查询
3. **删掉落盘数据，页面明确报"还没算"** —— 没有偷偷现算
4. **`grep -r "calcRev"` 为空** —— 版本概念彻底删掉
5. **`grep -rn "indicators.ladder\|indicators.cd_signals"` 只在 `scan.py` 出现**
   —— 公式只有一个调用点

---

## 十、一句话

**每根 Bar 的事实算一次、存永久；所有问题从事实里数。**

梯子和 CD 都是 L2 的客观数据，已经发生过的事不可能再改变。
