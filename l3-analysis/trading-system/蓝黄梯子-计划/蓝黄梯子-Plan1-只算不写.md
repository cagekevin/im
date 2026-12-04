# Plan 1 · 只算不写

> 阶段 1 / 工期 2 天 / 产出 `services/scan.py` + CLI
> 前置：Plan 0 通过（差距清单已确认）

## 零、四条约束（先立规矩，再写代码）

写 `scan.py` 之前先把这四条钉在墙上。**违反任何一条，这个阶段就算白做。**

### 0.1 分层：scan 是 L2，只算数，不下结论

| 允许 | 禁止 |
|---|---|
| 算梯子值、算位置、判"这根 K 线是否穿出" | 出现"建议买入""该开仓""值得关注" |
| 输出数值和布尔 | 输出任何带价值判断的字段 |

`scan.py` 里出现"应该"两个字，就是越界。

### 0.2 真相：谁拥有真相，谁才能讲话

| 事实 | 真相在哪 | scan 能做什么 |
|---|---|---|
| **价格 / OHLC** | L1 `data/kline/{level}/` | 只读，**不改、不补、不修正** |
| **谁在持仓、谁在观察池** | `events.jsonl` | **本阶段完全不读**（那是阶段 2/3 的事） |
| **参数**（阈值、本金） | `config/params.json` | 本阶段**不读**：Fact/Signal 不需要参数 |
| **结论**（该开不开） | L3 | scan 无权产生 |

**推论**：Fact / Signal 是**派生数据**，随时可以重算。所以本阶段**不落盘**——落了也是可丢弃的缓存，不能当真相。

### 0.3 职责：只做一段，别顺手干别的

```
Bar → [scan] → Fact + Signal → (停)
```

| scan 不做什么 | 谁做 |
|---|---|
| 读/写事件 | 阶段 2 的 writer |
| 判断能否开仓 | 阶段 3 的 decide |
| 画图 / 出接口 | 阶段 4 |
| 改 `paths.py` 里别人的函数 | **谁都不做**。旧的 `l1_kline_jsonl()` 有 4 个调用方，动它会打断 mockup 数据生成 |

**唯一允许动 `paths.py` 的方式：新增函数，不改旧函数。**

### 0.4 形状：照文档抄，不自己发明

`Fact` / `Signal` 的字段严格对齐 `蓝黄梯子-架构设计.md` 3.3 / 3.4。

| 规则 | 说明 |
|---|---|
| 要加字段 | 先改文档，再改代码 |
| 字段名 | 用文档里的名字（`blueUpper` 不是 `upper`） |
| 时间 | 一律 ISO8601 带时区，不存裸日期字符串 |

**形状不对齐的后果**：阶段 4 画图时前端拿不到 `prevLevelValue`，就再也复核不了"是不是真穿出"。

---

## 一、这一阶段只做一件事

```
Bar（原始 K 线） → Fact（梯子等数值） + Signal（穿出/跌破/CD）
```

**不写事件、不写快照、不做 API、不碰数据库。**

跑完你手里应该只有一句话的答案：

```
今天 123 只里，X 只穿出上沿，Y 只跌破下沿，Z 只出 CD 抄底
```

## 二、先修三个前置（Plan 0 的差距）

| # | 修什么 | 怎么修 | 影响面 |
|---|---|---|---|
| **G2** | `paths.l1_raw_kline(symbol)` 写死 `daily` | 改成 `l1_kline(symbol, level)`，旧函数保留并标记废弃 | `scan.py` 要用 |
| **G3** | `paths.l1_kline_jsonl()` 指向不存在的目录 | 删掉该函数（或加注释"未使用"），只走 `data/kline/{level}/` | 无调用方即可删 |
| **G5** | `AGENTS.md` 说 "L2 待建" | 改成 "L2 已有：indicators/events/paths/process（2324 行），待建的是 scan/decide" | 防止下一个 AI 信错 |

**G1（事件类型改名）不在本阶段做**——阶段 1 不碰事件。

## 三、数据结构（先定形状，再写函数）

放 `l2-processing/scan.py`，用 `dataclass`（不用 Pydantic，L2 不该依赖 web 框架）。

```python
@dataclass
class Fact:
    symbol: str
    level: str
    asOf: str          # 该 Bar 的收盘时刻，ISO8601 带时区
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
    position: int      # 2 上 / 1 带内 / 0 下
    blueOverYellow: bool
    bars: int          # 参与计算的根数
    rev: int = 1

@dataclass
class Signal:
    symbol: str
    level: str
    asOf: str
    kind: str          # cd_buy | cd_sell | cross_up | break_down
    prevClose: float
    curClose: float
    prevLevelValue: float   # 昨上沿/昨下沿
    curLevelValue: float    # 今上沿/今下沿
    observedAt: str
```

**为什么 `Signal` 要带 `prevClose` / `prevLevelValue`**：否则事后无法复核"是不是真从下方穿上来"，只能信结论。

## 四、函数（五个，全是纯函数）

```python
def load_bars(symbol, level) -> list[dict]
    # 从 data/kline/{level}/{symbol}.json 读 bars
    # 丢弃最后一根未完成的（如果 time_key 对应时刻还没收盘）

def compute_fact(symbol, level, bars) -> Fact
    # indicators.ladder(highs, lows) → 四个值
    # position = 2/1/0，blueOverYellow = blueMid > yellowMid
    # asOf 取最后一根的收盘时刻（带时区）

def detect_signals(bars, fact) -> list[Signal]
    # cross_up: 昨收 <= 昨上沿 且 今收 > 今上沿
    # break_down: 昨收 >= 昨下沿 且 今收 < 今下沿
    # cd_buy / cd_sell: indicators.cd_signals 返回 True 的最后一根

def scan_one(symbol, level) -> (Fact, list[Signal])
def scan_all(level, symbols=None) -> (list[Fact], list[Signal])
```

**纯函数意味着**：不读全局状态、不写文件、不调时间（`now` 由调用方传入）。这样才能被单测固定住。

## 五、CLI（本阶段唯一的"界面"）

```bash
python l2-processing/scan.py --level daily
python l2-processing/scan.py --level daily --symbols US.SPY,US.QQQ
python l2-processing/scan.py --level daily --json > out.json
```

默认输出（人看）：

```
级别 daily · 数据截止 2026-12-03 16:00 ET
扫描 123 只（有数据 123）

穿出上沿   : 3 只   US.QQQ(672.16>675.94❌) ...
跌破下沿   : 11 只  US.ARBK ...
CD 抄底    : 2 只   US.IONQ(2026-11-27) ...
CD 卖出    : 31 只  ...

缺口: 30m/2h/4h 未参与（本阶段只跑日线）
```

**必须打印"缺口"那一行**——这是项目铁律：缺口如实留痕。

## 六、验收（唯一标准：对得上）

挑 3 只票，把**四个梯子值**和**CD 日期**拿去和通达信/Futu 客户端对：

| 标的 | 为什么选它 |
|---|---|
| `US.SPY` | 大盘，量最大，数据最干净 |
| `US.QQQ` | 同样主流，但有拆股历史，能暴露复权问题 |
| `US.AIQ` | 小票/ETF，数据可能有异常，能暴露边界 |

对账表（填完才算过）：

```
标的     级别   日期        blueUpper  blueLower  yellowUpper  yellowLower   CD买(最近)   CD卖(最近)
US.SPY  daily  2026-12-03   ____       ____       ____         ____           ____        ____
US.QQQ  daily  2026-12-03   ____       ____       ____         ____           ____        ____
US.AIQ  daily  2026-12-03   ____       ____       ____         ____           ____        ____
```

| 项 | 容差 |
|---|---|
| 四个梯子值 | **±0.01**（浮点误差级） |
| CD 日期 | **必须完全一致**（公式复杂，差一天就是实现错） |
| 穿出/跌破判定 | 必须完全一致 |

**CD 日期对不上 → 先修公式，不往下走。** 不要"先跑起来再说"——阶段 1 存在的意义就是把公式钉死。

## 七、本阶段明确不做

| 不做 | 什么时候做 |
|---|---|
| 写 `events.jsonl` | 阶段 2 |
| 建 HTTP 服务 | 阶段 4 |
| 画图 | 阶段 4 |
| 跑 30m/2h/4h | 阶段 6（数据只有 5 只，跑了也是空） |
| 改事件类型名 | 阶段 2（和 writer 一起改，避免改两遍） |
| 输出到 `l2-processing/output/` | 阶段 4 接页面时再定格式 |

## 八、两个已知风险

| 风险 | 应对 |
|---|---|
| **CD 公式对不上**（公式有 20+ 个中间变量） | 逐变量打印（`AAA`/`BBB`/`CCC`/`JJJ`），和通达信同一天的中间值逐个比。别整体猜 |
| **复权口径不一致**（Futu 前复权 vs 通达信） | 先用 `autype=0` 原始价对一遍，排除复权干扰；再单独验复权 |

## 九、做完的标志

- [ ] `python scan.py --level daily` 能跑完 123 只，不报错
- [ ] 输出里有"穿出/跌破/CD/缺口"四项统计
- [ ] 3 只票的对账表填满，梯子值误差 < 0.01
- [ ] CD 日期完全一致
- [ ] 代码里没有一行 `open(..., "a")`
