# HANDOFF · 蓝黄梯子交易系统

> 写于 2026-12-05。给接手的人/Agent。
> **一句话现状：日线单周期、人工手动触发，这一条线能跑；PRD 里其余的功能全都没写代码。**

以前那份 `mockup/handoff/HANDOFF.md` 已删（指向已删的 `gemini-v1.html`，章节号全错）。
实现依据只有三份：`蓝黄梯子-PRD.md`（契约）、`蓝黄梯子-架构设计.md`（形状）、本文（缺口）。

---

## 一、现在能跑什么（不要高估）

| 能力 | 证据 |
|---|---|
| 日线全量 123 只 → Fact | `scan.py`，产出 `output/2026-12/facts-*.jsonl` |
| 梯子（蓝 EMA24/23 · 黄 EMA89/90）+ CD | `indicators.py`，唯一公式来源 |
| 判定五步（先平后开、额度、概念上限、生命周期） | `decide.py` |
| 事件流 + 幂等 + 锁 | `writer.py` → `state/events.jsonl` |
| 页面三视图：观察台 / 账本 / 标的详情 | `server/web/` |
| 写入口：模拟开仓 / 人工移出 | `POST /api/events`（P6-a） |
| 每日快照 HTML | `server/snapshot_page.py` |
| 消息生成（只入库，不推送） | `notify.py` → `state/messages.jsonl` |

**没跑过的**：真账本 0 字节。这套代码从来没产生过一条真实事件，所以页面全是空态——
不是坏了，是没数据流过。第一件事就是让它跑一轮。

---

## 二、架构：这条线的模块和依赖

只讲交易系统这条线。`process.py` / `build_site_data.py` / `report.py` / `run_request.py` /
`snapshot.py` / `day.py` / `check_group_fairness.py` 都不在这条线上，不用管。

### 2.1 数据流（一条链，不允许分叉）

```
data/kline/{level}/US.XXX.json          L1 原始 K 线，只读
            │
            ▼
        scan.py ──────── Bar → Fact / Signal（丢最后一根未完成 Bar）
            │              Fact：梯子值、位置、涨跌、回撤、百分位
            │              Signal：cd_buy / cd_sell / cross_up / break_down
            ▼
        store.py ─────── Fact 按天落盘 output/YYYY-MM/facts-YYYY-MM-DD.jsonl
            │
            ▼
      events.derive() ── 读 state/events.jsonl → 观察池 / 持仓 / 账本 / 异常
            │
            ▼
       decide.py ─────── Fact + Signal + 状态 → Decision（open/close/skip）
            │
            ▼
      executor.py ────── 编排：scan → derive → decide；把 Decision 组装成事件
            │
            ▼
       writer.py ─────── 唯一写入口：锁 + 幂等 + fsync → state/events.jsonl
            │
            ├──▶ notify.py ──── Decision/Anomaly → state/messages.jsonl（不推送）
            │
            └──▶ read_model.py ─ 再 build 一次 → 页面要的 JSON
                        │
                        ├──▶ server/app.py ── HTTP 五个 GET + 一个 POST
                        │            │
                        │            ▼
                        │      server/web/ ── 前端三视图
                        │
                        └──▶ server/snapshot_page.py ── snapshots/YYYY-MM-DD.html
```

### 2.2 模块清单

| 模块 | 干什么 | **不干什么** | 被谁调用 |
|---|---|---|---|
| `constants.py` | 级别 `LEVELS`、中文名 `LEVEL_CN`、四指数 `INDICES` | 不含任何逻辑 | 几乎所有人 |
| `timeutil.py` | 美东时区、`now_iso`、`days_between`、`lag_min`、`age_days` | 不判断"多旧算过期" | scan / events / executor |
| `money.py` | 佣金：买 1 元、卖 1 元 | 不决定"要不要因为费而不开" | executor / read_model |
| `paths.py` | 所有路径（K 线、Fact、事件、消息、快照） | 不建目录业务，不读文件 | 所有人 |
| `concepts.py` | 概念 → 成员、按子类分组 | 不算命中率 | decide / read_model |
| `indicators.py` | 梯子 EMA(24/23)、EMA(89/90)、CD 公式 | 不判断信号、不比上下沿 | scan |
| `scan.py` | 读 Bar → Fact / Signal；扫描范围 | 不做判定、不写盘 | executor / read_model |
| `store.py` | Fact 按天落盘与读取，按 `(symbol,level,asOf,calcRev)` 取最新 | 不重算 | executor / read_model |
| `events.py` | 事件流校验 + `derive()` 推导状态 + `_pair`/`_buy_side` 账本行 | 不写盘、不判定 | executor / read_model |
| `decide.py` | 五步判定，输出 `Decision`（唯一判断权） | 不写盘、不读文件、不取当前时间 | executor / app |
| `executor.py` | 编排一轮：scan→derive→decide；`open_event()` 组装 open 事件 | 不自己判断、不自己开文件写 | CLI / app |
| `writer.py` | **唯一写入口**：锁 + 幂等键 + 原子追加 | 不推导状态、不下判断 | executor / app / CLI |
| `notify.py` | Decision/Anomaly → Message 入库 | **不推送**、不自己 build（tick 传同一个 b） | executor（应）/ CLI |
| `reset.py` | 清空判断产物（事件/消息/快照），保留 Fact 与 K 线 | 不碰数据产物 | 人 |
| `server/read_model.py` | **页面唯一组装点**：一次 `build()` 产出 `/api/daily` 的全部字段 | 不再 scan/decide 一遍；不写盘 | app / snapshot_page |
| `server/app.py` | HTTP 路由：5 个 GET + `POST /api/events` | 不含判断、不拼数据、不自算 | 浏览器 |
| `server/snapshot_page.py` | 读模型冻结成单文件 HTML | 不重算历史、不覆盖历史日 | 人 / cron |
| `server/web/` | 渲染：`app.js` 拼 DOM、`chart.js` 画蜡烛、`style.css` 卡片化 | **不算 EMA/CD/额度、不判断能不能开** | 浏览器 |

### 2.3 依赖方向（三条硬规则）

1. **叶子不能反向依赖**：`timeutil` / `constants` / `money` / `paths` 不 import 项目内其他模块。
   `snapshot_page.py` 之所以放在 `server/` 而不是 `l2-processing/` 根目录，就是因为它 import `read_model`。
2. **判断只有一个出口**：只有 `decide.py` 能产出"开/平/跳过"。`scan` 只算数、`read_model` 只搬、前端只渲染。
3. **写只有一个入口**：只有 `writer.append()` 能落 `events.jsonl`。CLI、页面、机器人三条路都走它。

**现状：这三条都没被破坏。** 没有循环依赖，没有第二个写入口，前端没有自己算。

### 2.4 现在架构哪里不对

| # | 问题 | 说明 |
|---|---|---|
| 1 | **`decide.py` 做判断，却住在 `l2-processing/`** | `rules/三层架构.md` 说「L1/L2 碰判断就是 bug」，而 `decide.py` 文件头自称「L3 规则判定」。**目录名和层名打架**。代码本身没问题，是命名和分层文档需要对齐：要么把判定单独放进 `l3-analysis/`，要么承认"交易系统的 L3 就是 `l2-processing/decide.py`"并改文档 |
| 2 | **没有 tick 入口，"机器人自动跑"不存在** | 架构 7.5 写了 `09:25 prepare / 每根K线 tick / 16:05 full`，但 `server/app.py` 里**没有 `/api/run/tick`、`/api/run/full`、`/api/jobs`**。`executor.run()` 只是 CLI。所谓"机器人"现在要人手敲命令，**没有任何东西会自己醒** |
| 3 | **`executor.build()` 一次算全部，每次请求都重跑** | `read_model.daily()` 每次调用都跑一遍全量扫描（123 只）。页面点一次按钮、刷新一次，就是一轮全扫。当前 P95 还能接受，但接上 tick 后会和定时任务抢 |
| 4 | **`open_event()` 住在 `executor.py`** | 它是"事件形状"的 owner，理论上更该在 `events.py`。现在放在 executor 是因为它需要 `build()` 的上下文（params / fact_index / watchlist）。这是有意的取舍，但要知道：**改事件字段必须改 executor** |
| 5 | **配置写在 L2 的地盘、能力写在代码里**（2026-12-05 修） | `constants.LEVELS` 曾替 L1 声明"我有五个周期"，而磁盘上 weekly 是空目录；`symbols.json` 曾放在 `data/`（L1 地盘）。已改为：**能力靠 `paths.l1_levels()` 探测；意图（要哪些周期/标的/本金/纪律）只在 `l3-analysis/trading-system/config/`；L2 只接收参数，不读配置** |
| 6 | **`decide.py` 曾住在 `l2-processing/`** | L3 发意图，但代码住在"加工层"目录。已搬到 `l3-analysis/trading-system/decide.py`（Plan7 P7-d），5 处 import 加了 L3 路径。**没有 `__init__.py`——用 sys.path 直接 import，不需要把它做成包** |

**2.5 已修：周期表 / 纪律文案 / 状态词不再写死在代码里（2026-12-05）**

原来是三处硬编码：`constants.py` 的 `LEVELS`/`LEVEL_CN`、`app.js` 再抄一份周期表、`app.js` 的 `RULES` 六条纪律。
现在全部落到 `rules/config/`，**后端读、API 下发、前端只渲染**：

| 配置 | owner | 谁读 | 下发 |
|---|---|---|---|
| `levels.json` | 周期枚举 + 收盘规整 + 默认周期 | `constants.py` | `/api/health` 的 `levels` / `defaultLevel` |
| `discipline.json` | 六条纪律的**文案** | `constants.py` | `/api/health` 的 `discipline` |
| `ui.json` | action / position 的中文名 | `constants.py` | `/api/health` 的 `ui` |

验证方式（真做过）：临时往 `levels.json` 插一个 `60m`，
`constants.LEVELS` / `scan.LEVELS` / `events.VALID_LEVELS` / CLI 的 `choices` / 前端按钮**全部跟着变，零改代码**。

`scan.py` 原来的 `if level == "daily": ... elif level == "weekly":` 也删了，
改成读配置的 `snapCloseToEt`。

**注意：** `read_model.py` 里还有 8 处 `"daily"`，那些**不是漏配**，是 PRD 5.1 的规则
（破位数、概念、简表都只看日线）。改它们要动规则，不是动配置。

---

## 三、没写的代码（这就是全部欠账）

### A. 判定逻辑：写了字段，没写算法

#### A-1 多级别共振级 —— **代码不存在**

| 项 | 内容 |
|---|---|
| PRD | 5.5：周→日→4h→2h→30m 逐级向下，**命中即+1，断一层就停**；只统计同方向 CD |
| 现状 | `decide.py:46` 的 `resonance: int = 1` 永远从观察池抄一个值，而观察池那个值来自 `watch_add`，永远是 1。**没有任何地方算过共振级** |
| 连带 | `decide.py:290` 的 `detail="CD %s · 共振 %s 级"` 永远打印"共振 1 级"；排序主键 `sort_key` 按共振级降序，等于所有票同级、排序退化成 CD 日期 |
| 缺什么 | ① 跨周期的 `resonance(symbol, signals_by_level)` 函数（owner 待定）——现在共振级是"算不出"，不再兜成 1 级；② `watch_add` 要带上算出来的共振级。<br>**周线聚合已修**（Plan7 P7-g）：L1 没给时 `scan._aggregate_weekly()` 从日线聚合，`source` 标 `derived:weekly<-daily` |
| 算做完 | 造一个"周✓日✓4h✗"的标的，共振级必须 = 2 且链路能显示断了哪一层 |

#### A-2 概念共振的 5 日窗口 —— **只算了当日一根**

| 项 | 内容 |
|---|---|
| PRD | 5.6：窗口 = 该级别 5 个交易日的**根数**（周1/日5/4h10/2h20/30m65） |
| 现状 | `read_model.py:125` 注释直说"命中数只代表**今天这一根 Bar**"，前端因此诚实地叫"今日 CD"而不是"共振" |
| 缺什么 | 按级别回溯 N 根 Bar 数 CD 命中。`signals` 目前只保留当天扫出来的，历史信号得从 `output/*/signals-*.jsonl` 回读或重扫 |
| 算做完 | 造一个 5 天内 3 只出 CD 的概念，占比算 3/成员数，不是只算今天 |

#### A-3 纪律自查 6 条 —— **一条判定都没写**

| 项 | 内容 |
|---|---|
| PRD | 3.3：1 破位就走 / 2 不扛单 / 3 不超额度 / 4 4/4 破位不开新仓 / 5 同级别闭环 可自动；6 不卖弱换强 需人工 |
| 现状 | `server/web/app.js:512` 的 `RULES` 是**写死的字符串表**，第四列永远渲染"待逐笔判定"。后端没有任何判定函数 |
| 缺什么 | 一个 `discipline(ledger, events, facts)`：<br>① 平仓日 == 该级别跌破日<br>② 跌破日到平仓日的天数 == 0<br>③ 每笔开仓时刻「未平仓市值 ≤ 本金×额度比例」<br>④ 4/4 破位当天无 open 事件<br>⑤ 开仓 level == 平仓参考 level<br>⑥ 人工勾选（写 `review` 事件） |
| 算做完 | 造 6 笔违规账本，6 条各自红；干净账本全绿。**现在这个测试造不出来，因为判定函数不存在** |

#### A-4 行为复盘 `review` —— **只认类型，读写都没有**

| 项 | 内容 |
|---|---|
| PRD | 3.2 行为复盘、3.3 纪律第 6 条，都要求写进 `events.jsonl`，`type=review`，带 `tradeId` |
| 现状 | `events.py:32` 把 `review` 放进 `VALID_TYPES`，`writer.py:42` 有幂等键 `(tradeId, rule)`，**但 `read_model` 和前端零引用**（grep 结果 0）。`POST /api/events` 也不收 `review` |
| 缺什么 | ① 接口放开 `review`；② `derive()` 把 review 挂到对应 tradeId；③ 详情页/账本页显示；④ 幂等语义定死（同一笔同一规则改备注能不能更新——现在的键会静默去重） |

### B. 页面：后端有半截，前端没入口

#### B-1 多周期切换 —— **按钮不存在**

| 项 | 内容 |
|---|---|
| PRD | 3.2：5 个周期可多选并排（1 满屏 / 2 上下 / 4 四宫格） |
| 现状 | `app.js:689` 的 `renderStock(symbol, level)` **函数签名支持 level**，`GET /api/stock/{sym}?levels=` 也支持，但页面**没有任何周期按钮**，永远只传 daily |
| 缺什么 | 周期 chip + `?level=` 同步到 URL + 并排布局 + 每张图独立 X 轴 |
| 前置 | 见 D-1，2h/4h/30m 现在只有 2/2/5 只标的，切过去大多"未接入" |

#### B-2 历史日期快照 —— **前端没有日期选择器**

| 项 | 内容 |
|---|---|
| PRD | 3.2：切到历史某天（只读，不重算未来） |
| 现状 | `GET /api/daily?date=` 后端实现了（`read_model.daily(date)`，缺档返回 `not_archived`），**前端 fetch 从不带 date** |
| 缺什么 | 日期选择器 + 切到历史时图截断到该日 + 明确写"数据截止 YYYY-MM-DD" |

#### B-3 图表十字线 / hover OHLC —— **没写**

| 项 | 内容 |
|---|---|
| PRD | 3.2.2：竖向十字线跟手，显示该根 K 线时间 + OHLC；CD / 穿出标记 hover 显示日期与方向 |
| 现状 | `chart.js` 只画蜡烛 + 梯子 + 标记点，无交互 |
| 缺什么 | 十字线层、命中检测、tooltip |

#### B-4 手动更新数据按钮 —— **接口和按钮都没有**

| 项 | 内容 |
|---|---|
| PRD | 3.1.1：按钮 → `POST /api/run/full` 立即返回 jobId → 轮询 `/api/jobs/{id}` 显示 `进行中 312/903` |
| 现状 | `server/app.py` **两个端点都不存在**，页面无按钮。数据只能命令行手动拉 |
| 缺什么 | 后台任务 + 内存 job 字典 + 进度端点 + 按钮状态机（空闲/排队/进行中/完成/失败） |

#### B-5 移动端多周期 —— **没写**

| 项 | 内容 |
|---|---|
| PRD | 3.4：手机上一次一张 + 横滑切周期，不做 2/4 宫格 |
| 现状 | 没有周期切换，所以也没有"手机上退化成一次一张"这件事 |
| 缺什么 | 依赖 B-1 先做完 |

### C. 接口 / 渠道：完全没有

#### C-1 消息读取 —— `GET /api/messages` 不存在

| 项 | 内容 |
|---|---|
| PRD | 3.7 + 验收 14 |
| 现状 | `notify.py` 把消息写进 `state/messages.jsonl`，**没有任何读接口**，页面看不到一条消息 |
| 缺什么 | `GET /api/messages?unread=1&limit=50&before=<id>`，返回 `delivery` 状态、`nextCursor`、`hasMore`；`POST /api/messages/read`（已读是追加一行，不改旧行）；翻页必须能翻到底，不能只有 limit |
| 关联 | 前端还没有"消息"入口 |

#### C-2 推送 —— `push.py` 不存在

| 项 | 内容 |
|---|---|
| PRD | 验收 14：出新信号能收到；重复跑不重复推 |
| 现状 | 消息只停留在本地文件，出不去。`notify.py` 文件头写着"只入库，不推送" |
| 缺什么 | `push.py`：扫 `pending`/`failed` → **先写 pending 再发 HTTP** → 成功 `sent` / 失败 `failed`（错误截断 200 字、token 替 `***`）→ 补发 `attempt+1` 不产生第二条消息。地址与令牌只从环境变量读 |
| 触发 | tick 末尾 `notify.generate(b)` → `push.run()`，复用同一份 b |

### D. 数据链路：代码没写，不是没数据

#### D-1 周线聚合 —— `scan.py:179` 是个空壳

```python
if level == "weekly" and not os.path.exists(path):
    return [], "weekly_not_aggregated"
```

`data/kline/weekly/` 是空目录。**日线 123 只齐全，聚合代码一行没有**，于是周线永远拿不到。
A-1 的共振级第一层就是周线，所以共振级从根上算不出来。

补法：日线 → 周线（按自然周取 O/H/L/C，`ts` 取周内最后一根收盘时刻）。

#### D-2 2h/4h/30m 覆盖

现在磁盘上：`30m` 5 只（SPY/QQQ/DIA/IWM + 1）、`2h` 2 只、`4h` 2 只。
REST 通道是通的（`l1-base`），**没跑全量**。PRD 要 5 周期看全量，得先把这三档拉到 123 只。

### E. 快照页缺的区块

| PRD 3.5 要求 | 现状 |
|---|---|
| 待办（待移出的票、待填的复盘） | 缺 |
| 概念区块只留"集体抄底/集体卖出" | 现在是把有 CD 的都列出来 |
| 索引页趋势列（日期/破位/额度/可开/持仓/动作/盈亏） | 索引只有日期 + 链接 |

---

## 四、怎么跑

```bash
cd l2-processing

# 服务（默认 8765，PORT 可覆盖）
python3 server/app.py
PORT=8799 python3 server/app.py

# 扫描 → Fact/Signal（只算不写）
python3 scan.py --level daily --json

# 判定（默认 dry-run，加 --write 才落事件）
python3 executor.py --level daily
python3 executor.py --level daily --write

# 消息（只入库）
python3 notify.py

# 快照
python3 server/snapshot_page.py --date 2026-12-04

# 清空判断产物（保留 Fact 与 K 线）
python3 reset.py --yes
```

**写事件的唯一入口**：`writer.append()`。命令行 `python3 writer.py <type> <symbol> <level> ...`、
页面 `POST /api/events`、机器人 `executor.py --write`，三者走同一个函数。

---

## 五、红线（踩了会返工）

1. **PRD 是契约，mockup 只是参照实现。** 冲突时以 PRD 为准。`mockup/data.json` 是演示假数据，不许拿来兜底。
2. **判断只在 L3（`decide.py`）**。页面不许出现"能不能开"的判断，只看后端给的 `canOpen` / `action` / `reason`。
3. **一个概念一个 owner**（`rules/所有权.md`）。要新增概念先查表、先登记。
4. **事件只追加**。写错只能 `reset.py`，不许改旧行、不许删。
5. **数字必须先跑再写**。"9 条可开"这种话，跑完再填。
6. **不许拿"数据没铺开"当借口**。缺代码就说缺代码，缺数据就说缺数据，别混。

---

## 六、建议顺序

按"能让页面从空变成有东西"排：

1. **让它跑一轮真数据**：`scan → executor --write`，让 CD 入池、账本出第一笔真记录
2. **D-1 周线聚合 + A-1 共振级** —— 这是排序主键，现在是假的
3. **A-3 纪律自查** —— PRD 说"核心在纪律"，现在一条都验不了
4. **B-1 多周期切换**（依赖 D-2 补数据）
5. **A-2 概念 5 日窗口**
6. **C-1 消息读取 → C-2 推送**
7. **B-4 更新按钮 / B-2 历史日期 / B-3 十字线 / E 快照区块**
