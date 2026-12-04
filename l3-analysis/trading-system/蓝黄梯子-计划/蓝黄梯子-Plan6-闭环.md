# Plan 6 · 闭环（写入口 + 推送 + 审计）

> 收掉阶段 4 的尾巴和阶段 5 的最后一块。**这一阶段做完，系统能自己转起来。**
> 闸门 G-6：人写的事件和机器人写的事件，格式、幂等、价格口径完全一致

## 零、为什么先做这个，不先做分钟级

Plan0 把阶段 6 定为"分钟级铺开"。**顺序换一下。**

| | 闭环（本 Plan） | 分钟级（顺延 Plan7） |
|---|---|---|
| 缺了会怎样 | 只能在终端跑，手机上不能开工/移出 | 只能看日线，看不到盘中 |
| 依赖 | 无（数据够、规则够） | L1 要拉 122 只 × 3 周期，约 12 分钟一轮 |
| 现在最缺 | **这个** | 那个 |

入场状态：

| 事实 | 现值 |
|---|---|
| 机器人写入口 | ✅ `executor.py --write` 已开，2026-12-04 写 0 条 |
| 人写入口 | ❌ 页面没有按钮 |
| 账本 | 0 字节 |
| 推送 | ❌ 消息只进 `messages.jsonl`，出不去 |
| G-3 影子 | **已跳过**（用户决定：错了 `reset.py` 重来） |

## 一、先定形状

### 1.0 先回答一个问题：`open` 是"确认决策"还是"人可以任意开"

**这一条不定，下面的字段表全是瞎猜。**

| 选项 | 后果 |
|---|---|
| A 人可任意开 | `concept / resonance / cdDate` 可能为空 → 机器人那份总有、人这份总没有 → **G-6a ②"字段集合完全相同"永远不可能过**，只能退化成"账本必需字段相同，展示字段允许缺"，而"缺的那几个算不算必需"会一直吵 |
| **B 确认已有决策（采用）** | `POST open` = "我确认机器人已经给出的这条 open"，不是"我要开一只票"。**没有 `action=open` 的 Decision 就 422 `no_signal`** |

**采用 B**，三条理由：

1. **人机同一个入口**（架构 4.1 总则）：机器人和人写的是同一条事件的两种 `source`，不是两种语义。
2. **`price / concept / resonance / cdDate` 全部有唯一来源**——就是 Decision 和观察池，不用"取不到就留空"。
3. **页面不会变成绕过 CD 的后门**：额度、同概念、不在池、无信号，这四条是 `decide` 判的，人点按钮时不能给他开后门。

**代价要说清**：人不能"补录一笔机器人没给信号的仓"。
真要这个能力，就走 `source=manual` 的**另一种事件**，并在账本上标灰——**那是新需求，不在 Plan6**。
现在先让 `writer.py` 的 CLI 顶住（它本来就允许手填 price，属于"开发者手段"，不是产品路径）。

### 1.1 `open`：请求两个字段，其余全部从 Decision / 参数搬

```json
POST /api/events
{"type":"open","symbol":"US.QQQ","level":"daily"}
```

**⚠️ 字段名定死为 `type`，不是 `action`。**（12-05 修正，原稿两部分不一致）
- 事件流里的字段就叫 `type`（`events.py`），架构 4.3 的 `POST /api/events` 示例也是 `type`。
- `action` 在代码里已经另有含义：`Decision.action`（open/close/skip），是**判定结果**，不是事件类型。
- 两个都收 = 前端永远猜不对该传哪个。**只收 `type`，传 `action` 一律 422 `schema_invalid`。**

**先 `build()`，再在 `decisions` 里找 `(symbol, level)` 的 `action=open`。找不到 → 422 `no_signal`。**

| 字段 | 从哪来 | 与机器人是否同源 |
|---|---|---|
| `date` | `filledAt` 的美东日期 | 是（同一行 `timeutil.today()`） |
| `type/symbol/level` | 请求体 | — |
| `price` | **Decision.price**（= 该级别最新已收盘 Bar 的 close） | 是（`executor.open_event`） |
| `qty` | `round(params["positionSize"] / price, 6)` | 是（同一行公式） |
| `amount` | `params["positionSize"]` | 是 |
| **`reason` / `detail`** | **Decision.reason / detail** | 是（账本上「为什么买」） |
| `cdDate` | 观察池该 `(symbol, level)` 的 `cdDate` | 是 |
| **`watchDays`** | `days_between(cdDate, today)` | 是 |
| `fee` | `money.buy(params)` | 是 |
| `asOf` | 该级别 Fact 的 `asOf` | 是 |
| **`filledAt`** | 服务器当前时间（原稿叫 `observedAt`，见下） | 是（同一 tick 内一致） |
| `signalAt` | **Decision.signalAt** | 是 |
| `lagMin` | `_lag_min(signalAt, filledAt)` | 是（同一函数） |
| **`rank` / `quotaRemain`** | **Decision.rank / quotaRemain** | 是（「为什么轮到它」） |
| `resonance` | **Decision.resonance** | 是 |
| `concept` | **Decision.concept** | 是 |
| `tradeId` | `writer` 按 `(symbol, level, signalAt)` 复用或 `seq+1` | 是 |
| **`runId`** | `build()` 的 `runId` | 是（「哪一轮写的」） |
| `source` | `user` | **这是唯一允许不同的字段** |

**`observedAt` 改名 `filledAt`（12-05）。** PRD 4.4 的契约名就是 `filledAt`；
`observedAt` 在 Fact / Signal 里另有所指（系统看到这根 K 线）。
同一 tick 内数值相同，但**语义不同、owner 不同**，事件上只留一个名字。
读老事件按 `filledAt → observedAt → recordedAt` 依次回退，不编当前时间。

**做法上只有一条硬要求：把 `executor.py:336-349` 那段 open 事件组装抽成 `executor.open_event(d, b, state, params, source, observed_at)`，机器人和人都调它。**
不抽出来、"照着抄一遍字段"——三个月后一定分叉，而且分叉那天不会有任何报错。

**前端传 `price` 直接 422。** 否则账本多了一个"想记多少记多少"的入口，事后看不出来——事件里只有一个 price，没人知道它从哪来。

**拒绝条件，全部在写之前判——但只许判一次，判在 `decide` 里：**

| # | 条件 | 谁判 | 返回 |
|---|---|---|---|
| 1 | 不在观察池 | **`decide`**（`not_in_pool`） | 422 `not_in_pool` |
| 2 | 已有同 `(symbol, level)` 持仓 | **`decide`**（`already_open`） | 422 `already_open` |
| 3 | 该级别无数据 / 落后 | **`decide`**（`expired` / 该票不在 facts） | 422 `not_ingested` / `stale_data` |
| 4 | 超过额度 | **`decide`**（`quota_insufficient`） | 422 `quota_insufficient` |
| 5 | 同概念已满 | **`decide`**（`concept_limit`） | 422 `concept_limit` |
| 6 | 本轮入池已开过一笔 | **`decide`**（`lifecycle_used`） | 422 `lifecycle_used` |
| 7 | 请求体带 `price` / 用 `action` 代替 `type` | 请求校验 | 422 `schema_invalid` |

**映射规则只有一句：`build()` 出来这个 `(symbol, level)` 的 Decision 不是 `action=open`，就 422 并直接回它自己的 `reason`（`no_signal` 只在完全没有这条 Decision 时用）。**

**为什么不许在 API 里重写"未平仓市值 ≤ 额度"和"同概念 ≤ 2"：**
那两条现在住在 `decide.py:180-294`，有排序、有 `per_concept`、有 `quota_remain`。
抄一份到 API，等于**两个实现判同一件事**——违反 `rules/所有权.md` 第 14 条。
分叉的那天不会报错，只会出现"机器人说不能开、页面说能开"，然后你信了页面。

**盘中点日线怎么办（不拒绝，但要说清）：**
上午 10 点点日线，最新已收盘是昨天 16:00，`lagMin ≈ 1020`。按 PRD 4.3 这就是对的——数据什么时候更新，就按那一刻的价成交。

**但回显里必须带 `signalAt` 和 `lagMin`**，页面上写"按 12-03 16:00 收盘价 739.18 成交，滞后 17 小时"。不写，人以为按实时价成交。

### 1.2 本阶段只做两个动作

| 动作 | 事件 | 必填 | 谁填 |
|---|---|---|---|
| 模拟开仓 | `open` | symbol / level | 见 1.1 |
| 人工移出 | `watch_remove` | symbol / level / **reason** | reason 空字符串 → 422 |

**`watch_remove` 也必须先 `build()` 查观察池（12-05 补）：**

现在它不做这件事，于是一只**不在池里**的票也能成功追加一条 `watch_remove`——
`derive` 时这条事件匹配不到任何 `watch_add`，状态一个字节都没变，
**但页面回了 200，人以为移出了。** 这是"写进黑洞"的第二种形态，比 `review` 那条更坏：
`review` 至少不声称自己改了状态。

| 情况 | 返回 |
|---|---|
| 在池 → 正常移出 | 200 + appended:1 |
| 不在池 | **422 `not_in_pool`** |
| 不在池，但历史上已移出过（同 dedupKey 命中） | 200 + `deduped:true`（说明"早就不在了"，不是错误） |

`reason` 是**唯一证据**：为什么放弃，三个月后只能靠这句话回忆。空字符串不许过。

**`review`（保存复盘）本阶段不做。**

原因：`events.derive` 不处理 `review`，`read_model` 不返回，页面也没有任何地方显示它。
**只写不读 = 写进黑洞。** 要么同时做展示，要么先别开这个按钮。
另外 `review` 的幂等键是 `(tradeId, rule)`，同一笔同一规则第二次保存会静默去重，`note` 改了也进不去——
这个语义要么定成"一次定稿"，要么加 `revision`，两件事都得先想清楚。

**没有"删除"和"撤销"。** 移出写 `watch_remove`，不是删 `watch_add`；开错了只能 `reset.py` 重来。

### 1.2.1 写入期断言落在哪（P6-c 与 P6-a 的分界）

P6-c 才写断言，但**断言的位置现在就要定**，否则 P6-a 写完还要搬一次。

| 断言 | 放在哪 | 为什么不在 API |
|---|---|---|
| 额度 / 同概念 / 池内 / 持仓 / 过期 | **`decide`**（已有） | API 调它、executor 调它，两边同一份答案 |
| 事件格式（必填字段、类型、level 合法） | **`events.make` / `writer.append`** | 唯一写入口，任何调用方都绕不过 |
| `close` 必须有配对 `open`；`tradeId` 必须已存在 | **`writer.append`** | 反过来（在读模型里查）就是"写进去了再报异常" |
| "人写的 open 与机器人写的逐字段相同" | **`executor.open_event` 是唯一组装点**（见 1.1） | 不是断言，是结构：只有一个函数能产出 open 事件 |

**所以 P6-c 只补两处**：`writer.append` 的格式闸（现在是"信任调用方"），
和 `audit.py` 这个一次性体检工具。**不要在 API 层新加判断。**

### 1.3 回显：说清写没写、写的哪根 Bar

```json
{"ok":true,"appended":1,"deduped":false,
 "eventId":"evt-20261204-160500-abc123",
 "tradeId":"US.QQQ-daily-2026-12-04-1",
 "price":672.16,"signalAt":"2026-12-03T16:00:00-05:00","lagMin":1020}
```

| 情况 | 返回 | 页面 |
|---|---|---|
| 成功 | 200 + appended:1 | 刷新，提示"已记 1 笔 · 按 12-03 16:00 收盘价" |
| 幂等命中 | 200 + deduped:true | 提示"已经记过了"（不是错误） |
| 字段不合法 | 422 `schema_invalid` | 高亮字段 |
| 业务条件不满足 | 422 + 七条之一的原因码 | 显示人话（"不在观察池"） |

**⚠️ "同信号重复点" 和 "已有持仓还要开" 是两件不同的事（12-05 修正）。**

原稿 G-6a ③ 写"第二次点击 422 `already_open`"，§1.3 写"幂等命中 200 `deduped`"——
两条对同一动作给出相反结果，**取决于先查哪一步**。这不是文字矛盾，是会把实现带偏的设计洞。

按 `dedupKey` 的语义拆开：

| 场景 | 判据 | 返回 | 为什么 |
|---|---|---|---|
| 同一根 Bar 连点两次 | 请求算出的 `(symbol, level, signalAt)` 与该票**已有 open 事件**完全相同 | **200 `deduped:true`** | 这是**同一个信号**被提交了两遍。本质是网络重试，不是新决策。返回 422 会让页面报一个不存在的错 |
| 推进一根 Bar 后再点 | `signalAt` 是新的，但该 `(symbol, level)` 已有持仓 | **422 `already_open`** | 这是**新信号**想叠仓。不拦就是叠仓 |
| 该票入池已开过一笔，后来平了，新穿出 | 走 `decide` → `lifecycle_used` | 422 `lifecycle_used` | PRD 5.2.2：一次入池只开一次 |

**所以顺序必须是：先算 `(symbol, level, signalAt)` 去撞已有 open 事件（撞上就 200 deduped），再走 `build()` 找 Decision 做业务判定。**
反过来的话，同一次点击的第二发会先撞 `already_open` 拿到 422——**而它其实什么都没多写**，页面就会显示一个假的失败。

这条和 G-6a ③ 是同一件事的两面，验收必须**分开测这两个场景**，不能只测"连点两次"：
只测连点两次，通过的是"同 tradeId 复用"，证明不了"已持仓拦截"真的在挡。

**`lock_busy` 503 从契约里删掉。**
`writer.append` 用的是阻塞 `flock(LOCK_EX)`，锁被占时请求会一直等，**永远不会返回 503**。
契约里写着 503 而实现返回不了，就是撒谎。真要并发保护，等上云再说。

### 1.4 推送：状态机 + 补发

**每条消息的当前状态 = 它最新一条 `delivery` 的状态；没有 delivery 视为 `pending`。**

```
push 扫全部消息 → 最新状态 ∈ {pending, failed} → 重试
顺序：先写 pending → 发 HTTP → 成功写 sent / 失败写 failed
```

**这个顺序不能反。** 先发后记，进程在"发完、没记"之间崩掉，下次会当它没发过——重复推。
先记后发，崩了会留一个 `pending`，下次重试——最坏重复一次，不会漏。

**谁触发 `push`（12-05 补，不写清楚功能就停在代码里）：**

| 触发方 | 怎么调 | 用途 |
|---|---|---|
| **tick（主路径）** | `executor --write` 之后，同一进程里紧接着 `notify.generate(b)` → `push.run()` | 盘中出新消息就推 |
| **CLI（补发）** | `python push.py --retry` | 上次失败了、或进程崩在 pending，手动补 |

**`push.py` 的定位：`notify.py` 的 `run()` 已经在做"生成"，`push.py` 只做"投递"，不做生成。**
把两件事混在一个命令里，补发时会顺手重新生成一批消息——那是第二条生成链路。

**顺序链（架构 7.5 那个 tick，补全最后两段）：**
```
scan → decide → executor(写事件) → notify.generate(b)（复用同一份 b） → push.run()
```
`push.run()` 依赖 `notify.generate()` 已经跑完（它扫的是 `messages.jsonl`）。
**不许改成 push 自己先生成再发**——那就是绕开了"复用同一份 b"那条铁律。

| 项 | 定 |
|---|---|
| payload | `{"id","kind","symbol","level","severity","title","body","createdAt"}` |
| 认证 | `Authorization: Bearer <token>`，token 只从环境变量读，**不落盘、不进日志** |
| 超时 | 10 秒 |
| 错误记录 | 截断 200 字符，**写文件前先把 token 替换成 `***`** |
| 渠道数 | 只做一个 webhook，不引第三方 SDK |
| 无消息时 | 不写任何 delivery 行、不建文件，明确输出"0 条待投递" |

### 1.5 消息读取与已读

```
GET  /api/messages?unread=1&limit=50&before=msg-20261204-160500-01
POST /api/messages/read   {"ids":["msg-...","msg-..."]}
```

```json
{"unread":3,
 "messages":[{...}],
 "nextCursor":"msg-20261203-160500-03",
 "hasMore":true}
```

- **必须带 `delivery`**，否则 G-6b 的"页面能看到 failed"无法验收
- 标已读 = 追加 `{"type":"read","id":...}`；**已读再标不追加**（同 id 已有 read 行就跳过）
- **消息只增不减，必须能翻到底**：光有 `limit` 不算分页。
  ```json
  {"unread":3,
   "messages":[{"id":"msg-...","kind":"open","symbol":"US.QQQ","level":"daily",
                "severity":"action","title":"QQQ 日线 开仓","body":"...",
                "createdAt":"...","read":false,
                "delivery":{"state":"failed","attempt":1,"error":"HTTP 401"}}],
   "nextCursor":"msg-20261203-160500-03", "hasMore":true}
  ```
  规则：
  - 倒序，`limit` 默认 50、上限 200
  - 传 `before=<id>` 取该 id **之前**（更旧）的一段；不传就是最新一段
  - 响应必须带 `nextCursor`（本页最后一条的 id）和 `hasMore`，
    **`hasMore:false` 才允许说"到底了"**
  - 为什么不用 `offset`：消息是只追加的，翻页期间新写入会让 offset 整体偏移，
    第 2 页会重复第 1 页的内容。cursor 按 id 走没这个问题
  - 验收：造 120 条 → 三页（50/50/20），`hasMore` 依次是 true/true/false，
    **三页 id 不重叠、并集 = 120**

## 二、三段交付

| 段 | 内容 | 闸门 |
|---|---|---|
| **P6-a** | 写入口：`open` + `watch_remove` + 页面按钮 | **G-6a** ◐ 代码完成（2026-12-05），待真机点一遍 |
| **P6-b** | 推送：`GET /api/messages` + 已读 + webhook + 补发 | **G-6b** |
| **P6-c** | 写入期断言 + 一次性审计脚本 | **G-6c** |

### P6-a 已交付（2026-12-05）

| 改动 | 文件 | 说明 |
|---|---|---|
| `executor.open_event(b, d, source)` | `executor.py` | **唯一组装点**。机器人 `source="auto"`、页面 `source="user"` 共用它 |
| `POST /api/events` | `server/app.py` | 只收 `type/symbol/level`(+`reason`)；带 `price`、用 `action` → 422 |
| 观察池操作列 | `web/app.js` | `canOpen` 为真才给"模拟开仓"；"人工移出"强制填原因 |
| `canOpen` 字段 | `server/read_model.py` | 页面只看布尔值，**不认原因码**——多认一个就是两套真相 |
| `writer.append` 回显 `tradeId` | `writer.py` | 不返回它，调用方只能再读一遍文件去猜 |
| 24 项测试 | `tests/test_events_api.py` | 人机同形 / 后门 / 同 Bar dedup vs 推进 Bar 422 / 移出 / 账本可解释 |
| 变异检查 | `tests/mutation_check.py` | 10 条实现逐条改坏，对应测试必须红 |

**顺手抓出两个"数字对不上但不报错"的旧 bug：**

| # | 问题 | 后果 | 修法 |
|---|---|---|---|
| 1 | `events.derive` 的持仓不带 `fee` | `read_model._account` 的 `openFee` **恒为 0**，`decide` 算现金也漏掉买入佣金 → 现金每笔虚高 1 元，账本页显示"佣金 0" | 持仓带上 `fee`（老事件没有 → 0，不补算） |
| 2 | `open_event` 里 `signalAt` 有回退、`lagMin` 没有 | `Decision.signalAt` 为空时出现"有 signalAt、lagMin=null"的自相矛盾 | 两者用同一个 `signal_at` |

**第三次审计（12-05，用户看账本后）：账本连"为什么买"都没有。**

原来 `open` 事件只有 `price / qty / amount`，账本一行看不出凭什么买、什么信号、哪一轮写的。
补齐后每个字段都有 owner：

| 补的字段 | 回答 | owner |
|---|---|---|
| `reason` `detail` | 凭什么买 | `Decision` → `executor.open_event` |
| `watchDays` | CD 后等了几天 | `timeutil.days_between` |
| `filledAt` | 什么时候买（改名自 `observedAt`） | `build()` 的 `observed_at` |
| `runId` | 哪一轮写的 | `build()` 的 `runId` |
| `rank` `quotaRemain` | 为什么轮到它先买 | `Decision` |
| `buyReasonText` `closeReasonText` | 码 → 人话 | `read_model._with_text`（**只翻一次**） |

`events._buy_side()` 是持仓和账本共用的那一段，两边不许各解释一遍。

**同轮还修了 `timeutil.lag_min / age_days`**：纯日期（naive）和带偏移（aware）相减会
`TypeError`，把整条推导打崩。现在算不出就返回 `None`，**不猜一个时区补上**。

实测（`TRADING_STATE_DIR=/tmp/p6a`，真账本仍 0 字节）：

```
POST open  US.BOTZ → 200 appended:1  tradeId=US.BOTZ-daily-2026-12-04-1
                     price 31.44 signalAt 2026-12-03T16:00 lagMin 1156 fee 1.0
同 Bar 再点       → 200 deduped:true  账本仍 2 行（watch_add + open）
带 price          → 422 schema_invalid
用 action         → 422 schema_invalid
移出空原因        → 422 schema_invalid
移出不在池的票    → 422 not_in_pool   事件流不增
移出后再点        → 200 deduped       事件流仍 3 行
移出后            → 观察池 0、持仓仍在、openFee 1.0、cash 89999
```

⚠️ **只做了接口层验证**（curl + 93 项单测），**浏览器里点按钮没跑过**。
`window.prompt` 在手机上是什么样、按钮在 375px 卡片里挤不挤，要你在真机上过一遍。

### 测试审计（12-05，用户："你把代码抄一遍然后说写了测试"）

**三条被测出来是自证的，已处理：**

| 原测试 | 毛病 | 处理 |
|---|---|---|
| `test_keys_and_values_identical_apart_from_source` | 两边都调 `open_event` 比 keys —— **同一个函数，永远相等** | 删。改成两端**完整路径**各落一行比：`executor.run(write=True)` vs `POST /api/events` |
| `test_route_uses_the_same_builder` | 拿函数产物比路由产物，路由本来就叫那个函数 | 并进上一条（比落盘的两行，不比函数调用） |
| `test_account_adds_up` | 持仓 fee=0，断言 `cash == capital-cost-realized` —— **定义式，恒真**，恰好盖住"fee 没进 cash"那个真 bug | 持仓带 fee，等式改成含佣金，漏算/算重都会红 |

**补的一条，能抓"价格来源"错**：`test_price_comes_from_the_decision` ——
造 `Decision.price=12.34` 而 `fact.close=99.99`，事件必须跟 Decision 走。

**变异检查 `tests/mutation_check.py`（10 条全红）：**

```
✅ 价格被重算成 fact.close          ✅ 账本丢掉买入理由
✅ 持仓丢掉买入理由                 ✅ lagMin 不回退
✅ 移出不在池不再拒绝               ✅ already_open 一律当 deduped
✅ 移出不检查原因                   ✅ 写入口接受 price
✅ derive 丢掉持仓 fee              ✅ 账户不算持仓佣金
恢复后全量：全绿
```

**诚实说明**：这轮只逐条审了 P6-a 新增的 24 条 + 有实证问题的 `test_account_adds_up`。
老的 test_engine / test_notify / test_snapshot 里还有约 60 条**没逐条验**，
不装"全审过了"。以后新写的关键测试都要先过 `mutation_check.py`。

### G-6a · 人机同格式

```
① 页面写一笔 open：事件里必须有 price/tradeId/signalAt/filledAt/lagMin/source=user
② 机器人写一笔 open：**字段集合完全相同**，且唯一允许值不同的是 source
   做法：两边各调一次 executor.open_event(b, d, source)，比较
     · set(human) == set(robot)            ← 字段名一个不多一个不少
     · human[k] == robot[k] for k != source ← 值也逐个相等
   ⚠️ 写成"对称差 == {source}"是错的：source 这个**键**两边都有，差的只是它的**值**。
      只数"两边都有"，多一个少一个字段都看不出来。
③ 重复提交（两个场景必须分开测，见 §1.3）：
   ③-a 同一根 Bar 连点两次 → 第二次 200 deduped:true，事件仍 1 行
   ③-b 推进一根 Bar 后再点 → 422 already_open，事件仍 1 行
④ 请求体带 price → 422；用 action 代替 type → 422 schema_invalid
⑤ 不在池 / 已持仓 / 无数据 / 落后 / 超额度 / 同概念满 → 各自 422，原因码与 decide 一致
⑥ 移出不填 reason → 422；移出一只不在池的票 → 422 not_in_pool（不是静默 200）
⑦ 说清 lagMin：盘中点日线，回显要带"按 X 收盘价成交，滞后 N 分钟"
⑧ 前端没有第二个判据：grep 一遍，页面里不许出现 quota / concept_limit / already_open
   这类词——它只能渲染后端给的 action 和 reason
```

### G-6b · 推送与补发

```
① 同一天跑 3 次 → 只收到 1 条
② 令牌填错 → 追加 delivery(state=failed, error 含 401)
   → GET /api/messages 能看到 failed（带 attempt 和 error）
③ 修好令牌再跑 → attempt=2, state=sent，不产生第二条 message
④ 断网 → error 里是"连接失败"，不是空字符串
⑤ 故意在"写 pending 之后、发请求之前"打断 → 下次重试，允许重复一次（至少一次语义）
⑥ delivery 的 error 里不许出现 token
```

### G-6b-2 · 分页能翻到底

```
造 120 条消息 → 逐页拉
① 第 1 页 limit=50：50 条，hasMore=true，nextCursor=第 50 条的 id
② 带 before=nextCursor 拉第 2 页：50 条，hasMore=true
③ 第 3 页：20 条，hasMore=false
④ 三页 id 两两不重叠，并集 = 120（少一条就是丢消息，重一条就是翻页错位）
⑤ 拉页期间追加 5 条新消息 → 旧的三页 id 集合不变（cursor 不受新写入影响）
```

### G-6c · 断言 + 审计

**先立一条：空账本跑出来是"未验证"，不是"通过"。**
今天账本 0 字节，七条检查一条输入都没有。全绿只能说明"没数据"，说明不了"没问题"。

```
① 写入期断言（executor 每条 open/close 落盘前复核）：
   故意把 params 的额度表改成 [2.0, ...] → 拒写，错误里说清违反哪条
   故意让 decide 返回一张已持仓的票去开 → 拒写
   故意造一个没有 open 的 close → writer 拒绝（不是记 anomaly 了事）
② 一次审计脚本 audit.py：
   造一份"故意写错"的临时账本，六条逐条必须红：
     超额开仓 / 同概念第 3 笔 / 重叠持仓 / 池外开仓 / 落后价开仓 / 孤儿 close
   再跑一份干净账本 → 全绿
   空账本 → 输出「未验证」，不许输出「通过」
③ 三条口径（写错就会误报）：
   - 额度：按**开仓当时**的未平仓市值，不是拿最新价重算（否则涨了会把合法开仓判红）
   - 同概念：只数**未平仓**的
   - 落后：按**同级别**的最新 Bar 比，30 分钟不拿日线比
④ 审计脚本必须自己说明它查不了什么：
   规则本身错了（止损点算错、CD 公式和通达信不一致）全都自洽，不会报红
⑤ **写入期断言的额度/概念判断必须复用 `decide`，不许另写一套**
   验收方式：故意把 `decide` 里的额度判定改坏（比如 `quota` 一直返回 0），
   断言必须跟着变红。如果改坏 decide 后断言仍绿，说明它在自己算——立刻停手
```

**audit.py 是一次性工具，不做日常。**
每天跑一遍巡检是浪费：通过了只说明"代码没写错"（本来就该成立），没通过时错已经写进账本、改不了。
**能拦住错误的只有写入期断言。**

## 三、五条硬约束

| # | 约束 | 本阶段最容易破的地方 |
|---|---|---|
| 1 | 新概念先登记 owner | `push.py` / `audit.py` 是新模块，先登记 |
| 2 | 每个端点写空态和失败态 | 写入口只写 200 的形状，422 时页面崩 |
| 3 | "以后处理"必须落 anomaly 或债务单 | — |
| 4 | 测试写"它可能怎么错" | 写入口最容易只测"点一下能写进去" |
| 5 | 代码与文档同轮改 | 加端点就改契约表 |

## 四、不做

| 不做 | 为什么 |
|---|---|
| `review`（保存复盘） | 只写不读，写进黑洞 |
| 撤销 / 删除事件 | 只追加。写错就 `reset.py` |
| 多用户 / 登录 | 单人（但要看 §六） |
| 推送多渠道 | 先一个 |
| SSE 实时刷新 | 一天看几次，刷新页面够用 |
| 分钟级数据 | Plan7 |

## 五、做完的标志

- [x] 页面能写 `open` / `watch_remove`，字段与机器人逐字段相同（keys 相同，只有 `source` 的值不同）
- [x] 前端传 price → 422；用 `action` 代替 `type` → 422；不在池 / 已持仓 / 无数据 / 落后 / 超额度 → 各自 422
- [x] 同 Bar 连点两次 → 200 deduped，账本 1 行
- [x] 推进一根 Bar 后再点同一只票 → 422 already_open，账本仍 1 行
- [x] 不填 reason 移出 → 422；移出不在池的票 → 422 not_in_pool
- [ ] 浏览器里真点一遍（含 375px 卡片里的按钮布局）——**代码层过了，真机没过**
- [ ] 消息分页：120 条翻三页，id 不重叠、并集 120、`hasMore` 末页为 false（P6-b）
- [ ] 回显带 `signalAt` + `lagMin`，页面写明"按哪根 Bar 成交"
- [ ] `GET /api/messages` 带 `delivery`，失败可见
- [ ] 标已读是追加，重复标不追加
- [ ] 令牌填错 → failed 可见；修好 → attempt=2 补发；error 里无 token
- [ ] 写入期断言：改错 params 后拒写
- [ ] `audit.py` 造六条错全红，干净账本全绿，**空账本报"未验证"**
- [ ] `reset.py --yes` 之后页面显示空态而不是报错

## 六、安全（局域网访问）

**`POST /api/events` 一旦绑 `0.0.0.0`，同一个 Wi-Fi 下任何人都能往你账本里写事件。**

所以：

| 场景 | 做法 |
|---|---|
| 本机看 | `127.0.0.1:8765`（现在就是） |
| 手机看（只读） | 允许；但写入口仍然只接受本机 |
| 手机要写 | 加共享令牌（`X-Auth` 头），或走隧道（Cloudflare Tunnel / tailscale） |

**不加登录，但写接口必须有一个"只有你知道"的东西。** 否则一次误配置就把账本暴露给整层楼。

## 七、一个提醒

本阶段做完，账本开始有真实内容。此后任何"改规则"都会让新旧事件混在一起——
旧的按旧规则，新的按新规则，而账本里看不出来。

真要改规则，`reset.py` 重来比"混着跑"干净。这是这套系统的代价，也是它的诚实。
