# PLAN · 盘中 live 数据转 Fact（落地版）

> 状态：**待确认，未动代码。**
> 只解决一件事：盘中拿到实时数据后，怎么安全地变成 Fact 形状的展示数据，而不污染事实表。
> 现有 K 线主源是 **Futu REST**；本计划不改它。

---

## 一、硬约束

| 约束 | 结果 |
|---|---|
| `Fact.asOf` 是这根 bar 的收盘时刻 | live 不能直接写进 `output/facts/*.jsonl` |
| `append_facts()` 按 `asOf` 幂等 | 半根 bar 写进去后，收盘值不会覆盖它 |
| 只有收盘 bar 能进 facts | live 只做 `LiveFact`，留在内存/读模型 |
| 股票清单当前用 `watchlist.json` | symbols 只从 `ctx.watch_symbols` 取（底层 `concepts.all_members()` 去重）；L1 只被动接收，不自己读清单 |
| 开关是运行时状态，不是配置 | 页面按钮写 `state/live.json`；`config/live.json` 不放 `enabled` |
| 公式只有一份 | live 的梯子/CD 必须调 L2 的 `indicators`；L3 也不许拿 live price 现算位置/距离 |
| REST K 线链路不动 | `POST /api/fetch`、`scan.fill()`、`decide()`、账本都不改 |

一句话：**Fact 是收盘事实；LiveFact 是 Fact 形状的盘中投影；两者只共用字段，不共用存储。**

---

## 二、数据源选择

### 2.1 先不锁死供应商

L1 只暴露一个统一接口：

```python
fetch_quotes(symbols) -> {
    "quotes": {symbol: QuoteSnapshot},
    "gaps": {symbol: reason},
}
```

无论底层是腾讯、Yahoo 还是 OpenD，L2/L3 只认 `QuoteSnapshot`。换源只改 L1 适配器，不动 Fact 转换。
统一入口落在 `l1-base/datasources/live.py`：`symbols` 由调用方传入，L1 不读 `watchlist.json`。

### 2.2 当前候选

| 源 | 盘中现价 | 额外依赖 | 结论 |
|---|---|---|---|
| Futu REST | 只有历史 K 线，没有实时快照 | 无 | **不能做 live** |
| 腾讯 `qt.gtimg.cn` 快照 | 有现价/昨收/开高低/量 | 无凭据 | **只做现价叠加**（Phase 0 实测后可用） |
| 腾讯 `ifzq.gtimg.cn` mkline | 有 m1/m5/m15/m30/m60 分钟 K 线 | 无凭据 | **美股个股不支持（2026-12-06 实测）**：正确格式（`param=代码,周期,,N&_var=x`）下沪深 `sh600020,m30` 返回 `code:0` + 完整数据，美股 `usAAPL` / `usAAPL.OQ` 均 `param error`。本计划不做 Phase 3 的数据源假设 |
| Yahoo chart | 实时性弱，主要是收盘价 | 无凭据 | 只作兜底，不主用 |
| OpenD | 推送级实时 | 需常驻 + 登录 + 订阅额度 | 不在本计划；留给 5m 路线 |

### 2.3 频率结论

- 默认 **15 秒**，不按 1–3 秒设计。
- 腾讯是公共 HTTP 接口，没有 SLA；美股报价也未必逐笔。
- 1–3 秒需求走 OpenD 推送，不在腾讯上硬扛。
- 最终间隔由 Phase 0 盘中实测决定，计划里不拍脑袋。

---

## 三、三层数据契约

### 3.1 QuoteSnapshot（L1 输出）

```json
{
  "symbol": "US.AAPL",
  "source": "tencent",
  "ts": "2026-12-04T16:00:01-05:00",
  "last": 345.87,
  "prevClose": 346.85,
  "open": 349.76,
  "high": 350.92,
  "low": 344.27,
  "volume": 34402411,
  "currency": "USD"
}
```

规则：

- GBK 解码；按 `v_usAAPL=` 的 key 解析，不按请求顺序 zip。
- `US.AAPL → usAAPL`；特殊符号走显式映射。
- `ts` 是美东时间，转成带偏移的 ISO8601。
- 缺 `last` / `ts` / `last <= 0` → 进 `gaps`，不生成 snapshot。

### 3.2 LiveBar（L2 输入）

```json
{
  "symbol": "US.AAPL",
  "level": "daily",
  "barAsOf": "2026-12-04T16:00:00-05:00",
  "observedAt": "2026-12-04T10:15:00-05:00",
  "open": 349.76,
  "high": 350.92,
  "low": 344.27,
  "close": 345.87,
  "volume": 34402411,
  "approximate": true,
  "source": "tencent"
}
```

规则：

- `barAsOf` 是这根 bar 的最终收盘时刻。日线恒为当日 16:00 ET，**不是 quote 时间**
  （盘中 10:15 的 quote，`barAsOf` 仍是当天 16:00）。
- `observedAt` 才是 quote 的时间；页面显示"截至"用它，图上定位用 `barAsOf`。
- 盘中拼出的 daily bar 是 partial，必须 `approximate=true`；只有收盘后那根才算完整。

按周期：

| 周期 | 能否从 quote 直接生成 | 处理 |
|---|---|---|
| daily | 能 | 可生成 `LiveFact` |
| 30m/60m/2h/4h | 不能从 quote 快照生成；腾讯 mkline 有 m30/m60 但美股支持未验证，且没有 2h/4h | Phase 1 只做“现价 vs 最近收盘梯子”叠加，不伪造 OHLC；分钟 K 线源验证之前不谈这些周期的 provisional |
| 5m | 不能 | 不在本计划；mkline 有 m5 但美股支持未验证，以后只允许 provisional |

### 3.3 LiveFact（L2 输出，不落盘）

```python
@dataclass(frozen=True)
class LiveFact:
    fact: Fact              # 与收盘 Fact 同形
    barAsOf: str            # 这根 bar 最终收盘时刻
    observedAt: str         # quote 时间
    source: str
    quality: str = "provisional"
    approximate: bool = True   # 盘中拼出的 bar 默认是 partial
```

- `fact.asOf = barAsOf`，保持 Fact 语义。
- 页面显示“截至”用 `observedAt`，图上定位用 `barAsOf`。
- **永远不传给 `append_facts()`。**

---

## 四、Fact 字段映射

转换函数只做三件事：拼 bars、调 `indicators`、调 `scan.compute_fact()`。

| Fact 字段 | 来源 / 计算 |
|---|---|
| `symbol` / `level` | 请求参数 |
| `asOf` | `live_bar.barAsOf` |
| `open/high/low/close` | `live_bar` 的 OHLC |
| `blueUpper/blueLower/blueMid` | `indicators.ladder(closed_bars + live_bar)` |
| `yellowUpper/yellowLower/yellowMid` | 同上 |
| `position` | `compute_fact` 用 live close 与蓝梯比较 |
| `blueOverYellow` | `compute_fact` |
| `bars` | 已收盘根数 + 1 |
| `cdBuy/cdSell` | `indicators.cd_signals(closes, highs, lows)` |
| `chg` | `return_over_n(closes, 1)`，**不是腾讯 `change_pct`** |
| `chg20/chg60/distHigh/pct250` | `optional_metrics()`，尾部窗口含 live close |
| `distBlueUpper` | `compute_fact` |

### 关键口径

1. **`chg` 不是 `change_pct`。**
   - 腾讯 `change_pct` = 相对昨收。
   - Fact `chg` = 相对前一根 bar 收盘。
   - 日线接近，30m 完全不同；直接抄会写错。
2. **梯子/CD 只在 L2 算。**
   - L3 不 import `indicators`。
3. **`bars` 是“参与计算的根数”。**
   - 已收盘根数 + live bar；短历史按现有 `MIN_BARS` 规则。
4. **可选指标尊重现有开关。**
   - 关掉的不写字段；开着但算不出写 `null`。

---

## 五、模块与函数（计划，不写代码）

| 层 | 文件 | 职责 |
|---|---|---|
| L1 | `l1-base/datasources/live.py` | 统一入口 `fetch_quotes(symbols)`；只被动接收 symbols，不读清单 |
| L1 | `l1-base/datasources/<source>_live.py` | 源格式 → `QuoteSnapshot`；CLI / 纯解析函数可单测 |
| L2 | `l2-compute/live.py` | `LiveBar` / `LiveFact` / `live_fact()` / `live_overlay()`；纯计算、不读盘、不写盘 |
| L2 | `l2-compute/timeutil.py` | `is_regular_hours(ts)`：美东常规时段判断；底层 `et_tz()` + `zoneinfo`，不含节假日日历 |
| L3 | `trading_system/live_switch.py` | `state/live.json` 的唯一 owner；只有 `enabled: bool`，形态照 `scheduler.py` |
| L3 | `trading_system/server/live_quote.py` | 后台轮询、内存缓存、交易时段、退避；symbols 从 `RoundContext().watch_symbols` 取 |
| L3 | `server/app.py` | `GET /api/live`、`GET/POST /api/live/switch`；把 live 显式传给读模型 |
| L3 | `server/read_model.py` | `Quote.live` 可选字段；`quote()` 收 `live_by_sym`，不自己读缓存 |
| 前端 | `server/web/app.js` | 拉 `/api/live`、显示盘中价 / asOf / 延迟；页面按钮切 `/api/live/switch` |
| 前端 | `server/web/style.css` | live 徽标 + 开关按钮样式 |
| 配置 | `trading_system/config/live.json` | 静态参数：`intervalSec / staleSec / source`（不放 `enabled`） |
| 状态 | `trading_system/state/live.json` | 只有 `{enabled}`；不进 git |

### `live_fact()` 边界

```python
def live_fact(closed_bars, live_bar, observed_at, source, approximate=True) -> LiveFact:
    # 1. 只接受收盘 bars + 一根 live bar
    # 2. 调 indicators.ladder / cd_signals
    # 3. 调 scan.compute_fact(..., i=len(bars)-1)
    # 4. 包成 LiveFact 返回
    # 5. 不调用 append_facts，不写文件
```

`live_overlay(latest_fact, price)` 同在 L2：用最近收盘 Fact 的梯沿 + live price
算 `position` / `distBlueUpper`，返回纯 dict。L3 只取结果，不用 price 现算位置或距离。

**必须按周期各算一次。** `position` 是判断依据：daily 的梯沿判出来的"站上/带内/跌破"
放到 30m 页签上就是错误的位置，用户照它做决定会亏钱。每个有 Fact 的周期用它自己
`latest_fact` 的梯沿 + 同一个 live price 各算一次，结果放进 `Quote.periods[lv].live`。
`chgPct` 是全局的（相对昨收），只在 `Quote.live` 放一份。

---

## 六、刷新与缓存

| 项 | 设计 |
|---|---|
| 外部轮询 | 默认 15 秒，Phase 0 实测后可调；最小 10 秒 |
| 时段 | 只在美东常规交易时段 09:30–16:00；判定时调 `timeutil.is_regular_hours()`，不在 L3 写钟点 |
| symbols | 当前取自 `ctx.watch_symbols`（`watchlist.json` 去重）；后台线程跨请求，启动时取一次，`watchlist.json` mtime 变化才重取，不直接读 json |
| 批量 | 按实际成员数（当前 166，以清单为准）分批请求；单批大小由 Phase 0 实测 URL 长度决定 |
| 进程 | L3 内一个后台线程；`live_switch.is_enabled()` 为 false 就**不启动轮询**，为 true 就按节奏轮询 |
| 前端 | 2–3 秒读 `/api/live` 内存缓存，不直接打腾讯；页面按钮切 `/api/live/switch` |
| 退避 | 403/429/超时 → 60 秒；连续 3 次 `ts` 不变 → 30 秒；6 次 → 60 秒 |
| 过期 | `staleSec`（`config/live.json`，默认 30，Phase 0 实测后调）未更新标“行情延迟”；收盘标“已收盘” |
| 开关 | `state/live.json` 的 `enabled`：开 = 轮询，关 = 不轮询。cache 保留原样，不清；关期间自然变 stale |

---

## 七、API 契约

### `GET /api/live`

```json
{
  "asOf": "2026-12-04T16:00:01-05:00",
  "marketOpen": true,
  "source": "tencent",
  "stale": false,
  "quotes": {
    "US.AAPL": {
      "symbol": "US.AAPL",
      "ts": "2026-12-04T16:00:01-05:00",
      "last": 345.87,
      "prevClose": 346.85,
      "open": 349.76,
      "high": 350.92,
      "low": 344.27,
      "volume": 34402411,
      "chgPct": -0.28,
      "quality": "live"
    }
  },
  "gaps": {"US.XXX": "no_quote"}
}
```

- 不返回 facts / 账本 / 判定。
- 缺口标的不编价格。
- `/api/live` 是 live 数据的**唯一生产者**；`Quote.live` 只是它按 `Quote` 形状做的投影，
  由 `app.py` 显式传 `live_by_sym` 给 `quote()`，`quote()` 不自己读缓存。
- `chgPct` 口径固定为“相对昨收”（腾讯口径），与 Fact 的 `chg`（相对前一根 bar）区分；
  两者不同名不同义，前端不得互换。

### `GET /api/live/switch` 与 `POST /api/live/switch`

- GET 返回 `{enabled}`。
- POST body `{enabled: bool}` → `live_switch.set_enabled()` 写 `state/live.json`。开 = 开始轮询，关 = 停止轮询；缓存原样保留。
- 前端按钮只调这个口，不直接碰 `state/live.json`。

---

## 八、L3 读模型接入

- `Quote` 增加可选 `live`；只有**今日**接口附。
- 历史归档 / 静态快照**不传 live**，避免把今天的价格写进历史页。

**全局一份**（任何周期都一样的现价信息）— `Quote.live`：

```json
{
  "price": 345.87,
  "chgPct": -0.28,
  "asOf": "2026-12-04T16:00:01-05:00",
  "quality": "live",
  "source": "tencent",
  "stale": false
}
```

- `Quote.live.asOf` 是 `observedAt`（页面"截至"），不是 `barAsOf`。

**按周期各一份**（判断依据，不能共用）— `Quote.periods[lv].live`：

```json
{
  "daily": {
    "asOf": "...", "close": 344.2, "blueUpper": 346, "blueLower": 342,
    "position": 1, "distBlueUpper": -1.2,
    "live": {
      "position": 2,
      "distBlueUpper": -0.4
    }
  },
  "30m": {
    "asOf": "...", "close": 345.1, "blueUpper": 344, "blueLower": 341,
    "position": 2, "distBlueUpper": 0.5,
    "live": {
      "position": 1,
      "distBlueUpper": -0.3
    }
  }
}
```

- 每个周期的 `live` 只用**该周期**最近收盘 Fact 的梯沿 + live price 算（L2 `live_overlay`），
  L3 只取结果、不现算、不重算历史。**不许把 daily 的 `position` 填到 30m 页签。**
- 前端按当前页签取 `Quote.periods[lv].live.position` / `.distBlueUpper`，不用顶层值。
- 某周期没有 Fact → 该周期不出 `live`，前端回退到收盘值并说明。
- live 不进 `fact_index`、`window_hits()`、CD 5 日窗口、`decide()`、账本。

### 与官方 Fact 对账

| 条件 | 行为 |
|---|---|
| `latest_closed_fact.asOf >= live.barAsOf` | 丢弃 live，显示官方 Fact |
| `now >= live.barAsOf` 但官方 Fact 未写入 | 标 `pending_close`，不再当“实时” |
| 其他 | 显示 live，标“盘中” |

---

## 九、落地步骤

### Phase 0：源验证（不改系统）

- 盘中跑只读 probe 10–15 分钟，记录：HTTP 状态、耗时、返回条数、每个标的 `ts` 变化间隔、限流迹象。
- 按 `ctx.watch_symbols` 的实际成员数（当前 166，以清单为准）分批测批量请求大小与稳定性。
- **决策门**：15 秒是否合理；若频繁 403/429，停止该源，改走 OpenD 计划；若更新间隔更慢，按源节奏退避。

### Phase 1：报价叠加（最小可用）

1. L1 `QuoteSnapshot` 归一化 + 纯解析测试。
2. L2 `timeutil.is_regular_hours()` + 单测（DST 边界、周末、盘中/盘后）。
3. L3 `live_switch.py` + `GET/POST /api/live/switch` + 页面按钮。
4. L3 `live_quote.py` 后台轮询 + `/api/live`。
5. `Quote.live` 接入今日读模型。
6. 个股详情抬头 + 左侧列表显示盘中价 / 涨跌 / `asOf`。

**验收**

- `/api/live` 返回监控标的；缺口进 `gaps`。
- 页面按钮：点一下开轮询、再点一下关轮询；不重启。
- 页面显示盘中价和“截至”；官方收盘价仍在。
- 多周期页签：每个页签的 position / distBlueUpper 用**该周期**梯沿算；切到 30m 不会看到 daily 的位置。
- 收盘/周末显示“已收盘”，不空刷。
- 断网/429 显示“行情延迟”，服务不崩。
- 历史页、静态快照不出现 live。
- `l2-compute` 全测试通过；facts / ledger 无新增写入。

### Phase 2：daily LiveFact（可选）

1. L2 `live.py`：`live_fact()`。
2. 个股详情只对当前标的、daily 计算 provisional。
3. 官方 Fact 出现后自动切换。

**验收**

- 同一输入重复得到同一 `LiveFact`。
- `append_facts` 调用次数为 0。
- 30m 场景单测证明没有混用 `change_pct`。
- 收盘后页面切回官方 Fact，不闪回旧值。

### Phase 3：日内 provisional（条件执行）

**前置：分钟 K 线源已验证。当前未满足——腾讯 mkline 对美股个股的支持尚未验证
（`usAAPL` / `usAAPL.OQ` 实测 `param error`），OpenD 是另一条路线。此项在验证前不启动。**

- 当前 bar 只放内存；`time_key` 变化才提交上一根，写入口归 L1 适配器；L3 不直接写 K 线文件。
- 只有收盘 bar 能进 `scan.fill()` / facts。
- 页面最后一根画虚线，标“未收盘”。
- 分钟源不可靠就不做，只保留 Phase 1。

---

## 十、文件级清单

| 文件 | 改动 | 测试 |
|---|---|---|
| `l1-base/datasources/live.py` | 新增 | `fetch_quotes(symbols)` 统一入口；只收 symbols、不读清单 |
| `l1-base/datasources/<source>_live.py` | 新增 | 解析 GBK、批量乱序、缺字段、时间戳 |
| `l2-compute/live.py` | 新增 | `LiveFact` 字段、`chg` 口径、不落盘 |
| `l2-compute/tests/test_live.py` | 新增 | 上述单测 |
| `l2-compute/timeutil.py` | 修改 | 新增 `is_regular_hours()`；单测 DST / 周末 / 边界 |
| `l3-analysis/trading_system/live_switch.py` | 新增 | 开关读写；不存在/坏 JSON = 关；单测照 `scheduler` |
| `l3-analysis/trading_system/server/live_quote.py` | 新增 | 轮询前问开关、退避、缓存 |
| `server/app.py` | 修改 | `/api/live` + `GET/POST /api/live/switch` |
| `server/read_model.py` | 修改 | `Quote.live` 全局一份 + `Quote.periods[lv].live` 按周期各一份 |
| `server/web/app.js` | 修改 | 盘中价 / asOf / 延迟 + 开关按钮 |
| `server/web/style.css` | 修改 | live 徽标 + 按钮样式 |
| `trading_system/config/live.json` | 新增 | `intervalSec / staleSec / source`，不含 `enabled` |
| `trading_system/state/live.json` | 运行时生成 | 开关状态，不进 git |
| `governance/adr/ADR-0011-*.md` | 可选 | 记录两层数据决策 |

---

## 十一、回滚

- 页面点按钮关 — 停止轮询，缓存不动；点开 — 恢复轮询。
- `config/live.json` 只影响节奏，动它不会留下"关不掉"的开关。
- 开关不动 facts、账本、判定，不依赖重启。
- 不迁移数据、不改 facts、不改账本。
- live 代码路径即使报错，也不能影响收盘链路；`/api/live` 失败只影响展示。

---

## 十二、待确认

1. 数据源是否确定用腾讯，还是先做源无关适配器、Phase 0 后再定。
2. 默认 15 秒是否接受（最终以实测为准）。
3. Phase 1 展示范围：只做个股详情，还是同时做左侧列表。
4. Phase 2 是否现在就要 daily `LiveFact`，还是先只做现价叠加。
5. `live_switch` 是否复用 `scheduler.py` 的文件形态（已定：复用，但另起 owner，不合并）。
6. 是否新增 ADR-0011。

---

## 附：与现有 OpenD 5m 计划的关系

- 现有 `l3-analysis/docs/盘中5分钟监控-实施计划.md` 是 OpenD 5m 路线，本计划不替代它。
- 本计划先把“盘中看得到现价”做出来，不依赖 OpenD。
- 将来做 5m：当前 bar 只放内存，`time_key` 变化才提交上一根，只有收盘 bar 进 facts。
