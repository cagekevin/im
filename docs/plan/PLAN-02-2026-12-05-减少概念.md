# 计划：减少概念，不是增加概念

> 2026-12-05 立。
> 前几版计划一直在**新增概念**（`cdBuyIn5d`、`cdBuyToday`、`cdBuyHistory`、
> 三态、异常分类），越写越复杂。这一版反着来：**只保留一个概念。**

---

## 一、CD 就是一个事实

```
某天这根 Bar 上有 CD —— 有，或者没有。
```

没有"窗口 CD"、"今日 CD"、"历史 CD"。**只有 CD。**

存一次，之后全是查询。

---

## 二、要删掉的东西

### 2.1 删 `cdBuyIn5d` / `cdSellIn5d`

这是我自己造的字段。它把"查询结果"存成了字段。

**删掉。** 需要时数一下最后 N 行。

### 2.2 删页面简表的 `cdBuy: 1/0`

它从 `signals` 反推，是第二个数据源。

**删掉。** 改成读 `Fact.cdBuy`。

### 2.3 删详情页的 `cdBuy: [时间戳列表]`

这是第三个数据源（全历史重算）。

**删掉。** 需要历史标记时，从落盘的 Fact 里筛。

### 2.4 删 `resonance.py`

这个模块只做一件事：数几个周期命中。**三行代码的事，不值得一个模块。**

**删掉。** 逻辑放回 `executor`。

### 2.5 删三态

我上一版设计的 `true / false / null`。

**先删。** 数据不够时 CD 就是 `false`——因为"这根 Bar 上没算出 CD"是事实。
至于"为什么没算出"，那是异常清单的事，不是 Fact 字段的事。

**Fact 只回答"有没有"，不回答"为什么没有"。**

---

## 三、最终只有这些

### 3.1 `Fact` 加一个字段

```python
cdBuy: bool = False      # 这根 Bar 上有 CD 买点
cdSell: bool = False     # 这根 Bar 上有 CD 卖点
```

**就两个布尔值。没有三态，没有窗口，没有今天/历史。**

### 3.2 所有消费点

| 地方 | 怎么用 |
|---|---|
| 入池 | `facts[-1].cdBuy` |
| 多周期共振 | `any(f.cdBuy for f in facts[-N:])`，N = `bars_per_5_days(level)` |
| 页面简表 | `facts[-1].cdBuy` |
| 概念共振 | `sum(1 for f in member_facts if any(x.cdBuy for x in f[-N:]))` |
| 详情页 CD 标记 | 从落盘 Fact 筛 `cdBuy=true` 的 `asOf` |

**五个地方，同一个数据源，同一种算法。**

---

## 四、要改的代码（就三处）

### 4.1 `scan.py`

```python
# detect_signals 里已经有：
cd = indicators.cd_signals(closes, highs, lows)

# 加两行，写进 Fact
fact.cdBuy = bool(cd["buy"][-1])
fact.cdSell = bool(cd["sell"][-1])
```

删掉 `cdBuyIn5d` / `cdSellIn5d` 的产出和回填。

### 4.2 `read_model.py`

```python
# _brief()：删掉从 signals 反推
"cdBuy": bool(f.cdBuy),        # 直接读 Fact

# _concepts()：删掉从 signals 反推
buyHits = sum(1 for f in member_facts if any(x.cdBuy for x in f[-N:]))
```

### 4.3 `executor.py`

```python
# 共振：删掉读 cdBuyIn5d，改成数 Fact
for lv in levels:
    facts_lv = [f for f in per_level[lv]["facts"] if f.symbol == sym]
    if any(f.cdBuy for f in facts_lv[-N:]):
        hit_levels.append(lv)
```

---

## 五、异常怎么处理（不新增概念）

数据不够时：

- `Fact.cdBuy = False`（**这根 Bar 上确实没算出 CD**）
- 异常清单里多一条 `warmup_insufficient`（**为什么没算出**）

**Fact 回答"有没有"，异常回答"为什么没有"。两件事分开，不混在一个字段里。**

页面显示：
```
简表：cdBuy = false
异常：US.NEW 只有 20 根，CD 需 150 根 → 这个 false 不可信
```

人看到异常就知道那个 `false` 要打折扣。**不需要给字段加第三种状态。**

---

## 六、验收：概念变少了

| 之前 | 之后 |
|---|---|
| `cdBuyIn5d` / `cdBuyToday` / `cdBuyHistory` | **`cdBuy`** |
| 三态 `true/false/null` | **两态 `true/false`** |
| `resonance.py` 一个模块 | **删掉，逻辑回 executor** |
| 4 个消费点各算各的 | **5 个消费点同一个算法** |

**判断标准：grep `cdBuy` 只能看到 `Fact.cdBuy` 和 `f.cdBuy`，不该有别的名字。**

---

## 七、不做的事

| 不做 | 为什么 |
|---|---|
| 加 `cdBuyInWindow` | 那是查询结果，不该存成字段 |
| 给 `cdBuy` 加 `null` | Fact 只回答"有没有"，"为什么没有"归异常 |
| 建 `resonance.py` | 三行代码不值得一个模块 |
| 加 `cdBuyToday` / `cdBuyHistory` | 同一个概念三个名字，就是 bug 源头 |

---

## 八、一句话

**`Fact` 存 `cdBuy`（布尔），其余全是查询。**

之前那堆复杂，都是因为在"存"和"查"之间反复横跳。
