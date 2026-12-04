# Plan 2 · 记得住（事件流与 writer）

> 阶段 2 / 工期 2–3 天 / 产出 `writer.py` + 改造 `events.py`
> 前置：阶段 1 闸门 G-1 已通过（2026-12-04，SPY/QQQ/AIQ 梯子值对得上，SPY CD 0/31 自证通过）

## 零、四条约束

| # | 约束 | 落到这一阶段 |
|---|---|---|
| **分层** | `writer` / `events` 都是 L2 的"记账"能力，不是判断 | 不许出现"该开仓"；只负责把发生的事记准 |
| **真相** | **`events.jsonl` 是唯一真相**，状态永远由它推导 | 不许存 `watchlist.json` / `positions.json` 这类"状态快照" |
| **职责** | writer 只做写入（锁/幂等/原子）；derive 只做重放 | writer 不推导、derive 不写入 |
| **形状** | 六种事件类型 + 字段严格按架构 3.6 | 加类型先改文档 |

## 一、这一阶段只做一件事

```
事件 → [writer] → events.jsonl → [derive] → 观察池 / 持仓 / 账本
```

**不判断、不接口、不界面。** 做完之后系统"记得住"，但还不会做决定。

## 二、必须先做的改造：事件类型（Plan 0 的 G1）

`events.py` 现在是 `VALID_TYPES = ("cd","remove","open","close")`，与文档不符，且缺两种。

| 旧 | 新 | 说明 |
|---|---|---|
| `cd` | **`watch_add`** | 进观察池。`source` 区分 `cd`（自动）/ `user`（手动） |
| `remove` | **`watch_remove`** | 出池，**必须带 reason** |
| `open` | `open` | 开仓，新增 `tradeId` / `qty` / `amount` |
| `close` | `close` | 平仓，新增 `tradeId` / `pnl` + 冻结统计 |
| — | **`review`** | 复盘勾选 |
| — | **`skipped`** | 放弃留痕 |

**改的代价几乎为零**：`append_event` 只有 `events.py` 自己的 CLI 在用，`events.jsonl` 是 0 字节。

## 三、writer 的三件事

```python
writer.append(event) -> {"appended": 1, "deduped": False, "eventId": "..."}
```

### 3.1 文件锁

| 项 | 做法 |
|---|---|
| 锁文件 | `state/.events.lock` |
| 方式 | `fcntl.flock(LOCK_EX)`，进程崩溃自动释放 |
| 拿不到 | **阻塞等待**（不跳过）。写事件是瞬时的，等几十毫秒没关系 |
| 作用域 | 只覆盖"幂等检查 + 追加"这一小段，不覆盖整个 tick |

### 3.2 按类型幂等（不是一套通用键）

| type | 幂等键 | 重复时 |
|---|---|---|
| `watch_add` | `(date, symbol, level)` | 跳过 |
| `watch_remove` | `(date, symbol, level)` | 跳过 |
| `open` | `(tradeId)` | 跳过 |
| `close` | `(tradeId)` | 跳过 |
| `review` | `(tradeId, rule)` | 跳过 |
| `skipped` | `(date, symbol, level, asOf)` | 跳过（同一次 tick 内不重复） |

**没有任何类型允许覆盖旧行。** 要"最后状态"就在 `derive` 里取最新。

### 3.3 原子追加

```python
f.write(json.dumps(event, ensure_ascii=False) + "\n")
f.flush()
os.fsync(f.fileno())
```

事件流是**追加**，不涉及重写，所以不需要 `os.replace`——但必须 `fsync`，否则断电会丢最后几条。

## 四、derive 的四个推导（全部按 tradeId）

| 状态 | 推导规则 |
|---|---|
| **观察池** | 有 `watch_add` 且之后无 `watch_remove` 的 `(symbol, level)`；同日多次按最后一条 |
| **持仓** | 有 `open` 且无同 `tradeId` 的 `close` |
| **账本** | 每个 `tradeId` 的 open + close 配对，收益/持有天用 close 里冻结的值 |
| **当日放弃** | `skipped` 按 `(date,symbol,level)` 取 `asOf` 最大的一条 |

**为什么必须按 tradeId**：`(symbol, level)` 在"平仓后新 CD 再开"时会撞。同一天 `US.QQQ daily` 平掉一笔又开一笔，是两笔交易，不是一笔。

## 五、验收（三个测试，必须全过）

### T1 · 重放一致

```
写 4 条：watch_add(QQQ) → open(QQQ) → close(QQQ) → watch_add(SPY)
derive 结果必须等于手算：
  观察池 = QQQ + SPY
  持仓   = 空
  账本   = 1 笔（QQQ，已平）
  当日放弃 = 空
```

### T2 · 幂等

```
同一 (date,type,symbol,level) 连写 3 次 → 文件只多 1 行，后两次返回 deduped=true
同一 tradeId 的两个 close → 只保留第一个
```

### T3 · 同日多笔（最容易错的一条）

```
同一天操作：
  open  QQQ daily (tradeId=QQQ-daily-1204-1)
  close QQQ daily
  open  QQQ daily (tradeId=QQQ-daily-1204-2)   ← 新 CD 触发的第二笔
derive 必须得到：持仓 1 笔（seq-2），账本 1 笔（seq-1）
如果得到"持仓 0 笔"或"账本 2 笔"，说明还在用 (symbol,level) 配对
```

### T4 · 三条 skipped 取最新

```
同一天 3 条 skipped（asOf 10:03 / 10:33 / 11:03）
derive 只返回 11:03 那条
```

## 六、本阶段明确不做

| 不做 | 什么时候 |
|---|---|
| 判断该不该开仓 | 阶段 3 |
| HTTP 接口 | 阶段 4 |
| 从 `scan.py` 自动写 `watch_add` | 阶段 3（scan 只算，谁触发入池是 decide 的事） |
| 删旧链路 | 全部阶段跑完（已定） |

## 七、做完的标志

- [ ] `VALID_TYPES` 变成六种，`events.py` CLI 能用新命令
- [ ] `writer.append()` 带锁、按类型幂等、fsync
- [ ] `derive()` 按 tradeId 配对
- [ ] T1–T4 四个测试全过
- [ ] `events.jsonl` 里没有一条"覆盖"痕迹（只追加）
- [ ] 代码里没有任何一处 `open(events_path, "a")` 绕过 writer
