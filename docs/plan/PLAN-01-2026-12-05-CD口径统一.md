# 计划：CD buy 的口径统一

> 2026-12-05 立。
> 起因：从 CD buy 出发梳理，发现代码里有**四条消费线，用了两种口径**，
> 而且同名不同义。

---

## 一、现状：四条线，两种口径

从 `cd_buy` 出发，代码里有四处消费：

| # | 线 | 位置 | 口径 | 数据源 |
|---|---|---|---|---|
| 1 | **入池** | `executor.py:82` `new_cd_signals()` | 最后一根 | `signals` |
| 2 | **多周期共振** | `executor.py:378` | **5 日窗口** | `Fact.cdBuyIn5d` |
| 3 | **页面简表** | `read_model.py:256` | 最后一根 | `signals` |
| 4 | **概念共振** | `read_model.py:160` | 最后一根 | `signals` |

**实测差异**（2026-12-05 当天）：

```
signals 反推（线 1/3/4）: 1 只  ['US.EBIZ']
Fact.cdBuyIn5d（线 2）  : 3 只  ['US.AWAY', 'US.EBIZ', 'US.PLmain']
不一致: US.AWAY、US.PLmain
```

**同一个页面上，简表说“EBIZ 有 CD”，共振表却认为 AWAY 和 PLmain 也有。**

---

## 二、根因：同名不同义

`cdBuy` 在代码里有三种含义：

| 位置 | 含义 | 类型 |
|---|---|---|
| `scan.py:70` `Fact.cdBuyIn5d` | 5 个交易日内有没有 | `bool \| None` |
| `read_model.py:256` `cdBuy` | 今天有没有 | `1 / 0` |
| `read_model.py:505` `cdBuy` | **全部历史** CD 时间戳列表 | `list[str]` |

**同一个名字，三种语义。** 这是 bug 的源头，不是实现细节。

---

## 三、目标：只有两种语义，各自唯一

| 语义 | 定义 | 数据从哪来 | 谁用 |
|---|---|---|---|
| **事件** | 这一根 Bar 上有 CD | `signals` 里 `kind=cd_buy` | 入池 |
| **状态** | 最近 5 个交易日内有 CD | `Fact.cdBuyIn5d` | 多周期共振、页面简表、概念共振 |

### 3.1 为什么入池必须用"事件"

CD 是"今天新出现"才入池。

如果用窗口，同一段下跌会被连续 5 天判"有 CD"，
每天入池一次 → `watch_add` 重复 → 生命周期乱。

**入池是事件驱动，不能改。**

### 3.2 为什么其余三处必须用"状态"

PRD 5.6 原文：
> 概念 × 子类 × 级别 → **窗口内出 CD 的成员数** / 有数据的成员数

多周期共振（用户口径）：
> 多个周期同时出信号 = 信号更强

两者问的都是"**现在这个周期在不在抄底**"，那是状态。

CD 平均 65 根才出现一次（实测日线中位数 25 根，均值 65 根）。
只看最后一根 → 92% 的情况被漏掉（实测：最后一根 2 只，5 日内 14 只，差 7 倍）。

---

## 四、命名统一

三处 `cdBuy` 全部改名，消除歧义：

| 现名 | 新名 | 含义 | 类型 |
|---|---|---|---|
| `Fact.cdBuyIn5d` | `Fact.cdBuyInWindow` | 窗口内有 CD | `bool \| None` |
| `Fact.cdSellIn5d` | `Fact.cdSellInWindow` | 同上 | `bool \| None` |
| `read_model` 简表 `cdBuy` | `cdBuyToday` | 今天有 CD | `bool` |
| `read_model` 详情 `cdBuy` | `cdBuyHistory` | 历史全部 CD 时间戳 | `list[str]` |

**为什么 `cdBuyIn5d` 改成 `cdBuyInWindow`**：
"5d" 是根数换算后的结果，不是固定 5 根（日线 5 根、30m 65 根、周线 1 根）。
叫 `InWindow` 更准确，具体根数由 `periods.bars_per_5_days(level)` 决定。

---

## 五、三态：算不出 ≠ 没有

`Fact.cdBuyInWindow` 必须是三态：

```
true   窗口内有 CD
false  窗口内没有 CD
null   算不出（预热不足、窗口不完整）
```

**理由**：新上市股票只有 20 根历史，CD 预热需 150 根。
喂 20 根给 MACD 类公式，算出来是**错的**，不是"没有"。

把 `null` 当 `false`，就是把"不知道"说成"没有"——最难查的一类谎。

### 5.1 三态怎么参与共振

```python
if fact.cdBuyInWindow is None:
    unresolved.append(lv)      # 不算"没命中"，算"这个周期算不出"
elif fact.cdBuyInWindow:
    hit_levels.append(lv)

resonance = len(hit_levels)
if unresolved:
    resonance = None           # 算不出，不是 0 级
```

---

## 六、分阶段

### P1 · 命名统一（无行为变化）

**做什么**
- `Fact.cdBuyIn5d` → `Fact.cdBuyInWindow`
- `read_model` 简表 `cdBuy` → `cdBuyToday`
- `read_model` 详情 `cdBuy` → `cdBuyHistory`

**验收**
- 全仓库 grep 不到 `cdBuyIn5d`
- 测试全绿（行为没变，只是改名）

---

### P2 · 页面简表改用窗口（线 3）

**做什么**
- `read_model._brief()` 的 `cdBuyToday` 保留（今天有没有）
- **新增** `cdBuyInWindow`，从 `Fact` 读
- 前端简表显示窗口值，`cdBuyToday` 只用于"今天新入池"标记

**为什么**
简表是给人扫一眼的。人想看的是"这只票现在在不在抄底"，不是"今天这一根恰好有没有"。

**验收**
- 页面简表显示的 CD 标记数 = `Fact.cdBuyInWindow=true` 的标的数
- 与多周期共振用的数据同源（不会出现"简表说有、共振说没有"）

---

### P3 · 概念共振改用窗口（线 4）

**做什么**
- `read_model._concepts()` 的 `buyHits` 改成数 `Fact.cdBuyInWindow`
- 分母 `haveData` 保持不变（有 Fact 的成员数）
- 新增 `unresolved`：窗口算不出的成员数

**为什么**
PRD 5.6 原文就是"窗口内出 CD 的成员数"。

**验收**
- 概念共振的 `buyHits` 与"手工数 Fact.cdBuyInWindow=true 的成员"一致
- 有成员算不出时，`unresolved > 0`，页面显示"数据不足"

---

### P4 · 三态落地

**做什么**
- `detect_signals` 判断预热是否足够
- 不够 → `cdBuyInWindow = None` + 登记 `warmup_insufficient` 异常
- 窗口行数不足 → `None` + `window_incomplete` 异常

**验收**
- 造一只只有 20 根历史的新票，`cdBuyInWindow` 是 `None` 不是 `False`
- 页面显示"CD 算不出"，不是"无 CD"

---

## 七、不做的事

| 不做 | 为什么 |
|---|---|
| 入池改成窗口 | 同一段下跌会连续 5 天入池，生命周期乱 |
| 保留两个同名的 `cdBuy` | 同名不同义是 bug 源头 |
| 把 `null` 当 `false` | 把"不知道"说成"没有" |
| 页面里保留"现算兜底" | 两套路径必然分叉 |

---

## 八、验收：四个可观察的事实

1. **页面简表和多周期共振，对同一只票的 CD 判断一致**
   （现在不一致：简表 1 只，共振 3 只）

2. **概念共振的 `buyHits` = 手工数 `Fact.cdBuyInWindow=true` 的成员数**

3. **造一只只有 20 根历史的新票，页面显示"CD 算不出"**
   （不是"无 CD"）

4. **全仓库 grep `cdBuy`，只剩三个明确的名字**
   `cdBuyToday` / `cdBuyInWindow` / `cdBuyHistory`

---

## 九、待确认

**1. 页面简表显示哪个？**

- A 只显示 `cdBuyInWindow`（5 日内有没有）
- B 两个都显示（窗口 + 今天）
- C 只显示 `cdBuyToday`

我倾向 **A**：人扫简表想看"现在在不在抄底"。`cdBuyToday` 单独做成"今天新入池"的小标记。

**2. 概念共振的窗口，用哪个周期？**

现在 `_concepts()` 里写死 `level: "daily"`。如果要多周期，概念共振表会变成 `概念 × 子类 × 级别`（PRD 5.6 就是这么写的）。

- A 保持只有 daily
- B 按 `intent.wantLevels` 展开

我倾向 **B**，但这会让表变大。你定。
