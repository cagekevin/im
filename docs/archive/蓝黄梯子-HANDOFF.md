# HANDOFF · 蓝黄梯子交易系统

> 写于 2026-12-05。给接手的人/Agent。
> **一句话现状：日线单周期、人工手动触发，这一条线能跑；PRD 里其余的功能全都没写代码。**

以前那份 `mockup/handoff/HANDOFF.md` 已删（指向已删的 `gemini-v1.html`，章节号全错）。
实现依据只有三份：`蓝黄梯子-PRD.md`（契约）、`蓝黄梯子-架构设计.md`（形状）、本文（缺口）。

---

## 一、现在能跑什么（不要高估）

| 能力 | 证据 |
|---|---|
| 日线全量 123 只 → Fact | `scan.py`，产出 `output/trading/2026-12/facts-*.jsonl` |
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

## 二、现在的架构（2026-12-05，唯一版本）

**这一节只描述现在的样子。** 历史错误、修过什么、曾经放在哪，一律不写在这里——
看 Plan7。这里写的东西必须能拿 grep 或命令验证。

只讲交易系统这条线。`process.py` / `build_site_data.py` / `report.py` / `run_request.py` /
`snapshot.py` / `day.py` / `check_group_fairness.py` 都不在这条线上。

### 2.1 三层各回答一个问题

| 层 | 它只回答 | 它凭什么回答 | 它**不能**做什么 |
|---|---|---|---|
| **L1** | **我有什么？** | 外部数据源 + `l1-base/data/kline/{level}/*.json` 目录事实 | 不知道"你要什么"，不加工 |
| **L2** | **按公式算出来是多少？** | L1 的元数据 + 调用方传进来的参数 | **不读配置、不下判断、不决定要哪些周期** |
| **L3** | **我要什么？该不该？** | L2 的 Fact/Signal + L1 的能力事实 + 自己的配置 | 不猜"有没有"——那是 L1 回答的 |

**配置 = 意图 = 只能在 L3。** 因为"我要看哪些票、哪些周期、本金多少、同概念最多几笔"
每一条都是"我要"，不是"是什么"。L2 一旦自己去读配置，判断权就偷偷下沉了一层。

### 2.2 目录就是分层（整理后）

```
l3-analysis/trading_system/
├── decide.py        ← L3 唯一的代码：意图 / 对账 / verdict / 五步判定
├── config/          ← L3 的意图：intent / symbols / symbol_types / discipline / ui
├── docs/            ← 全部文档（本文件也在里面）
├── mockup/          ← 参照实现，不是契约
├── state/           ← events.jsonl（唯一真相）+ messages.jsonl
└── snapshots/       ← 每日静态快照

l2-processing/       ← L2 + 执行层 + 呈现层
l1-base/             ← L1：只拉数据
l1-base/data/kline/          ← L1 的元数据
```

**L3 的代码就一个文件 `decide.py`，26 KB。** 它不在 `l2-processing/` 里了（Plan7 P7-d 搬的）。
用 `sys.path.insert` 指过去再 `import decide`，**没有 `__init__.py`**——不需要把它做成包。

### 2.3 数据流（一条链）

```
外部源 → l1-base/ → l1-base/data/kline/{level}/US.XXX.json     【L1：原样元数据】
                            │
                            ▼
                  scan.py + indicators.py               【L2：只算数】
                  Bar → Fact / Signal（丢未收盘根）
                  weekly 缺失时从日线聚合（_aggregate_weekly）
                            │
                            ▼
        l3-analysis/trading_system/decide.py             【L3：唯一判断出口】
        · intent()        读"我要什么"
        · check_coverage() 对账：我要的 ∩ L1 有的
        · open_verdict / remove_verdict
        · decide()        五步判定 → Decision
                            │
                            ▼
        executor.py 编排 → writer.append()              【执行：只写不判】
                            │                            锁 + 幂等 + fsync
                            ▼
                  state/events.jsonl  ← 唯一真相（只追加）
                            │
              ┌─────────────┴──────────────┐
              ▼                            ▼
       notify.py（只入库）          read_model.py（页面唯一组装点）
       state/messages.jsonl                │
                                    server/app.py（5 GET + 1 POST）
                                           │
                                    server/web/（只渲染）
                                    server/snapshot_page.py
```

> **2026-12-05 层界修正**：上面这整块（decide / executor / notify / server/*）现在都在
> `l3-analysis/trading_system/`。页面展示的是 L3 判定，owner 是 L3；留在 L2 就要 `import decide`，
> 等于 L2 依赖 L3。**L2 生产代码不许 import L3。**

### 2.4 模块清单（当前真实路径）

| 模块 | 层 | 干什么 | **不干什么** |
|---|---|---|---|
| `paths.py` | 叶子(L2) | 所有路径；`l1_levels()` 探测 L1 能力 | 不读配置、不下判断 |
| `periods.py` | 叶子(L2) | 周期名的语法：几分钟、中文名、谁更长、5 日窗口几根 | 不回答"有没有数据" |
| `timeutil.py` | 叶子(L2) | 美东时区、`now_iso` / `days_between` / `lag_min` | 不判断"多旧算过期" |
| `constants.py` | 叶子(L2) | **只剩 `INDICES`**（四指数） | 不再有 `LEVELS` / `LEVEL_CN` |
| `money.py` | 叶子(L2) | 佣金：买 1 元、卖 1 元 | 不决定"要不要因为费不开" |
| `indicators.py` | L2 | 梯子 EMA(24/23)/(89/90)、CD 公式 | 不接收 period 参数、不判断 |
| `scan.py` | L2 | 读 Bar → Fact/Signal；扫描范围；周线聚合兜底 | 不做判定、不写盘、不读配置 |
| `concepts.py` | L2 | 概念 → 成员、按子类分组 | 不算命中率 |
| `events.py` | L2 | 事件校验 + `derive()` 推导 + 账本行 `_pair`/`_buy_side` | 不写盘、不下判断 |
| `writer.py` | L2 | **唯一写入口**：锁 + 幂等 + 原子追加 | 不推导状态、不下判断 |
| `reset.py` | L2 工具 | 清空判断产物，保留 Fact 与 K 线 | 不碰数据产物 |
| `decide.py` | **L3** | 意图配置读取、对账、verdict、五步判定 | **不写盘、不取当前时间** |
| `executor.py` | **L3** | 编排一轮；`open_event()` 组装事件 | 不自己判断、不直接开文件写 |
| `notify.py` | **L3** | Decision/Anomaly → Message 入库 | 不推送、不自己 build |
| `build_site_data.py` | **L3** | 把 L2 Fact 组装成页面数据 | 不算任何数、不判断 |
| `server/read_model.py` | **L3** | 一次 `build()` 产出 `/api/daily` 全部字段 | 不自己拼 scan+decide、不写盘 |
| `server/app.py` | **L3** | HTTP 路由；校验请求 → 调 verdict → 写/回 422 | **不含任何业务 if** |
| `server/store.py` | **L3** | Fact 按天落盘与读取 | 不重算 |
| `server/snapshot_page.py` | **L3** | 冻结单文件 HTML | 不重算历史、不覆盖历史日 |
| `server/web/` | **L3** | 渲染 DOM / 蜡烛 / 卡片 | 不算 EMA/CD/额度、不判断、不硬编码展示词 |

> 以上 L3 模块的真实路径前缀都是 `l3-analysis/trading_system/`；L2 模块前缀是 `l2-processing/`。
> `store.py` 已从 L2 移到 L3 的 `server/` 下（它 `import executor`，是 L3 内部落盘）。

### 2.5 四条硬规则（怎么验证）

| # | 规则 | 验证命令 |
|---|---|---|
| 1 | **能力靠探测，不写在代码或配置里** | `python3 -c "import paths; print(paths.l1_levels())"` —— 加一个 `l1-base/data/kline/60m/` 目录，不改代码就出现 |
| 2 | **意图只在 L3 的 config/，只有 `decide.py` 读** | `grep -rn "l3_config_dir\|intent_path\|watchlist_snapshot" l2-processing/` —— 除 `paths.py` 提供函数外无命中 |
| 3 | **判断只有一个出口，L2 不依赖 L3** | `grep -rn "import decide\|import executor\|import notify\|import read_model" l2-processing/ --include=*.py \| grep -v /tests/` 为空；`grep -nE "action ==\|in_pool" l3-analysis/trading_system/server/app.py` 为空 |
| 4 | **写只有一个入口** | `grep -rn "open(.*[\"']a" l3-analysis/trading_system/server server/web` —— 只允许命中 `writer.py`（在 L2） |

**现状：四条都通过。**

### 2.6 架构层面还没做的（**别删，这些确实没做**）

2.1–2.5 讲的是"已经对的部分"。这一节讲**架构上还没解决的结构问题**，
和第三章的"具体功能没写"角度不同——第三章列功能，这里列**结构缺口**。
2026-12-05 我重写本节时把其中三条和"已修的历史错误"一起删了，那是错的，已恢复。

#### 2.6.1 没有 tick 入口，"机器人自动跑"不存在

架构 7.5 写了运行时序：

```
09:25  POST /api/run/prepare
每根 K 线收盘后 3 分钟  POST /api/run/tick
16:05  POST /api/run/full
```

但 `l3-analysis/trading_system/server/app.py` 里**这三个端点一个都没有**，`executor.run()` 只是 CLI。
所谓"机器人"现在要人手敲命令，**没有任何东西会自己醒**。
这是架构缺口，不是功能细节：没有 tick，`notify.generate(b)` 复用同一份 b 那条铁律也没有触发点。

#### 2.6.2 L3 说要 3 个周期，执行只扫 `daily`

`config/intent.json` 的 `wantLevels = ["daily","30m","weekly"]`，
但 `app.py` 的 `level` 和 `executor.run()` 都写死 `"daily"`。

结果是：**对账能报"30m 覆盖 4/81"，但不会真的去扫那 4 只**。
意图和执行脱节。多周期执行是 D-2 的范围，没做。

#### 2.6.3 `build()` 每次请求都全量重跑

`read_model.daily()` → `executor.build()`，每次都扫全量 123 只。
页面点一次"模拟开仓"、刷新一次观察台，就是一轮全扫。

当前 P95 还能接受，但**接上 tick 后会和定时任务抢同一批文件和同一个时间窗**。
这不是"优化"，是结构问题：没有缓存层、没有 job 队列、没有"一轮结果给多个消费者"的机制。
架构 6.0 说"序列不缓存、每次现算"，但没说"每天重复同一次全量扫描"。

#### 2.6.4 `open_event()` 住在 `executor.py` 的取舍

它是"事件形状"的 owner，理论上更该在 `events.py`。
现在放在 executor 是因为它需要 `build()` 的上下文（params / fact_index / watchlist）。

**这是有意的取舍，不是 bug**，但要知道代价：**改事件字段必须改 executor.py**，
而且 `events.py` 看起来像事件 owner、实际上不是。接手的人容易改错地方。

#### 2.6.5 其余结构缺口（详见第三章）

| 缺口 | 现状 |
|---|---|
| 共振级算法 | 没写。现在只显示"算不出"，不假装 1 级 |
| 纪律 6 条判定 | 没写。页面是静态文案，判定函数不存在 |
| 消息读取与推送 | `notify` 只入库；`/api/messages` 不存在，`push.py` 不存在 |
| 历史日期前端入口 | `GET /api/daily?date=` 有，前端没有日期选择器 |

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

#### D-1 周线聚合 —— 已修（Plan7 P7-g）

`l1-base/data/kline/weekly/` 仍是空目录，但**这不再是"没有"**：
`scan._aggregate_weekly()` 会从日线按自然周聚合出 OHLC（156 根），
`/api/stock/{sym}?levels=weekly` 能出图，`source` 标 `derived:weekly<-daily`。

L1 侧 `l1-base/futu-rest/lib/periods.mjs` 其实支持 `weekly: {ktype: 3}`，只是没拉。
L1 拉不到 → L2 算，这是兜底链，不是缺陷。
**只有日线也没有时**才报 `aggregate_failed`，共振级显示"算不出"。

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
# 服务 / 判定 / 消息 / 快照 都在 L3（页面与编排归 L3）
python3 l3-analysis/trading_system/server/app.py          # 默认 8765
PORT=8799 python3 l3-analysis/trading_system/server/app.py
python3 l3-analysis/trading_system/executor.py --level daily        # dry-run
python3 l3-analysis/trading_system/executor.py --level daily --write
python3 l3-analysis/trading_system/notify.py
python3 l3-analysis/trading_system/server/snapshot_page.py --date 2026-12-04

# L2：扫描 / 重置（只算数、只管真相）
cd l2-processing
python3 scan.py --level daily --json
python3 reset.py --yes
```

**写事件的唯一入口**：`writer.append()`（L2）。页面 `POST /api/events`、机器人
`l3-analysis/trading_system/executor.py --write`，二者走同一个函数。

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
