# 计划：常驻告警规则（用户自定义 · CD + 黄蓝梯子 · 不碰账本）

> 2026-12-08 立。来源：用户要"盘中 CD + 黄蓝梯子推送"，逐步扩展成
> "用户自己写规则、任意周期任意指标组合、任意时间、自己定频率、错过要补发且落盘"。
> 定论：**告警是独立常驻服务，不挂 OpenD，不碰账本。规则在配置文件里，
> 每条规则自带调度；服务只负责"到点跑一遍、该补就补、推完落盘"。**

---

## 一、本质：告警不是判定

告警回答的是"**要不要通知用户**"，不是"要不要交易"。
它在盘中用 live、盘后用 REST，但**永远不进账本、不进事件流、不进判定**。
这一点由结构保证：告警服务只读 `live_state` / `ctx.facts()`，
不写任何东西到 `decide` / `executor` / `ledger` / `read_model` / `fact_index`。

CD 和黄蓝梯子不再是写死的规则，而是规则里能引用的**字段**：
`cdBuy` / `cdSell` / `position` / `blueOverYellow`——全是事实表里已有的字段。
用户用它们任意组合不同周期，比如"4h 站上 + 2h 站上 + 30m 跌破 + 30m CD买"。

---

## 二、架构

```
告警服务（独立常驻 timer，60 秒 tick，与 OpenD 开关无关）
  │
  ├─ 每个 tick 读 config/alerts.json（每次重读，改配置立即生效）
  │
  ├─ 对每条规则：schedule 到点了吗？
  │    ├─ interval: 距 state 里的 lastRun ≥ N 秒？→ 到点
  │    └─ at HH:MM: 今天这个时刻过了、且今天还没跑过？→ 到点（含补发）
  │
  ├─ 到点 → 取数：每只收藏票 × 规则涉及的周期
  │           live_state 有该 (sym,lv) 的 Fact → 用 live
  │           没有 → ctx.facts() 的 REST 末行转 Fact
  │     （求值器不关心数据来自盘中还是盘后）
  │
  ├─ 求值：match=all/any + conditions 逐条比较
  │     → 命中且连续 stable 轮都命中 → 生成通知
  │
  ├─ 去重：key 已在 state 里 → 跳过；否则推
  │
  ├─ 推：Mac osascript 原生通知 + 可选 Telegram
  │
  └─ 落盘：state/alerts.json（lastRun / 去重 key / 防抖计数），原子写
```

**和 OpenD 的唯一交集**：读一下 `live_state.snapshot()`——有 live 就用，没有就用 REST。
OpenD 开关、轮询线程、adapter 一个字都不用改。

---

## 三、规则格式

`config/alerts.json`（不进 git 或进 git 都行，无密钥）：

```json
{
  "rules": [
    {
      "name": "盘中5分钟共振CD",
      "enabled": true,
      "schedule": {"interval": 300},
      "stable": 3,
      "match": "all",
      "conditions": [
        {"level": "4h",  "field": "position",      "op": "==", "value": 2},
        {"level": "2h",  "field": "position",      "op": "==", "value": 2},
        {"level": "30m", "field": "position",      "op": "==", "value": 0},
        {"level": "30m", "field": "cdBuy",         "op": "==", "value": true}
      ]
    },
    {
      "name": "盘后日报",
      "enabled": true,
      "schedule": {"at": "16:30"},
      "stable": 1,
      "match": "any",
      "conditions": [
        {"level": "daily", "field": "cdBuy",     "op": "==", "value": true},
        {"level": "daily", "field": "position",  "op": "==", "value": 0}
      ]
    }
  ]
}
```

**字段约束**（防呆，不开放任意字段）：
- `level`：必须是 `periods` 认识的周期名
- `field`：只开放 `position` / `blueOverYellow` / `cdBuy` / `cdSell` / `close` / `chg` / `chg20` / `chg60`
- `op`：只开放 `==` / `!=` / `>` / `<` / `>=` / `<=`
- `value`：数字或 bool，跟 `field` 类型一致
- `match`：`all` 或 `any`，**一层，不嵌套**（复杂组合写多条规则）
- `stable`：连续命中几轮才推，写死在规则里；不进设置页
- `schedule`：`{"interval": 秒}` 或 `{"at": "HH:MM"}`，**二选一**，美东时区

**作用域**：规则作用于**所有收藏票**（`starredSymbols`），不写死代码。
`useOpenD` 只决定该票盘中能不能拿到 live 数据，跟"要不要告警"无关。

---

## 四、调度与补发（用户明确要求）

服务 60 秒 tick 一次，但**不是每轮都求值**——先查 schedule：

**`interval` 规则**：
- 距 state 里 `lastRun` ≥ N 秒 → 到点求值
- 服务重启后 `lastRun` 从文件读，不会立刻重推

**`at` 规则（含补发）**：
- 「今天 HH:MM」对应的美东时刻 ≤ 现在，且 state 里这条规则的 `lastRun` < 今天 HH:MM
  → **到点，立即求值并推送**（哪怕现在是 17:00、计划是 16:30——补发）
- 推完把 `lastRun` 写成**实际运行时刻**，下次 tick 不再触发
- 落盘保证：重启、关机错过都不丢，"今天没跑过"从文件一眼看出
- 一天只补一次，不会每小时补

**配置改动**：规则条件改了但 `name` 没改 → 去重 key 拼进配置文件 mtime，
改配置后允许重推一次（新规则 semantics 不同）。

---

## 五、去重与防抖

`state/alerts.json`：

```json
{
  "version": 1,
  "rules": {
    "盘中5分钟共振CD": {
      "lastRun": "2026-12-08T16:30:12-05:00",
      "seen": {"US.X|4h@2026-12-08T16:00|...": true},
      "ladder": {"US.Y|30m": {"state": [2, true], "stable": 3}},
      "configMtime": 1733628000
    }
  }
}
```

- `seen`：去重 key = `(规则名, symbol, 各条件涉及周期的最新 bar_ts, 配置 mtime)`。
  数据没更新 → key 不变 → 不重推；新 Bar 或改配置 → key 变 → 可推
- `ladder`：梯子的上次状态 + 连续计数。状态变了才计数，连续 `stable` 轮一致才推；
  抖动变回旧状态 → 计数归零重新来
- 保留最近 N 天，N 写死 7，不进设置页
- 写用原子写（tmp + fsync + replace，跟 `scheduler.set_enabled` 同款）

---

## 六、通知内容

两条通道都发：

- **Mac 原生**：`osascript -e 'display notification "..." with title "盘中预览 · <规则名>"'`
  用户已验证同类打包可用（`Info.plist` 无沙盒键）
- **Telegram**：复用 `notify_telegram.send(text, cfg)`（`notify_telegram.py:130`），
  缺配置跳过、不报错

文案**必须**写明：
- 规则名 + 命中的具体条件（哪个票、哪个周期、什么状态）
- "盘中预览，收盘确认后才算信号"——哪怕是盘后 `at` 规则，
  也写"基于已收盘事实"以区分
- **不写**"开仓/平仓建议"——告警不回答交易问题

---

## 七、三问

| 问 | 答案 |
|---|---|
| 归谁 | 新模块 `server/alert_service.py`（告警域唯一 owner）+ `config/alerts.json`（规则）+ `state/alerts.json`（状态） |
| 走哪条路 | 不新增 API、不新增设置页。独立 timer 常驻，读 live_state / ctx.facts()，不挂 OpenD |
| 什么形态 | 加 1 个模块 + 2 个文件（规则模板 + 状态）；`app.py` 启动时拉起 timer；不改现有函数签名 |

---

## 八、前置核实（已做）

| 结论 | 依据 |
|---|---|
| `scan_one` 传 bars 返回 `(fact, signals, gap)`，fact 带全部梯子字段 | `scan.py:117`、`l2_out.py:94-95` |
| `_opend_tick()` 的 `_signals` 现在丢弃，告警可另取 | `app.py:591` |
| `live_state.snapshot()` 是整体换 reference，读无锁 | `live_state.py:13-22` |
| `read_model.starred_symbols()` 是收藏清单唯一读取 | `read_model.py:395` |
| `ctx.facts()` 恒 REST，`display_facts()` 是显示出口 | `data_ctx.py:201,227` |
| `notify_telegram.send(text, cfg)` 可独立调用，缺配置跳过 | `notify_telegram.py:130,196` |
| `state/` 有 atom-write 先例（`scheduler.json`） | 目录列表、`scheduler.set_enabled` |
| Mac 打包无沙盒键，osascript 可用（用户已验证同类打包） | `Info.plist` 全文 |

---

## 九、实施步骤

| 步 | 文件 | 改动 |
|---|---|---|
| 1 | `config/alerts.example.json` | 规则模板（两个示例：盘中 interval、盘后 at） |
| 2 | `server/alert_service.py` | 新建：读规则 → schedule 判断（含补发）→ 取数（live/REST）→ 求值 → 去重/防抖 → 推送 → 原子落盘 |
| 3 | `server/paths_l3.py` | 加 `alerts_config_path()` / `alerts_state_path()`（跟其他路径一个模具） |
| 4 | `server/app.py` | 启动时拉起告警 timer（daemon），跟 OpenD timer 并列、互不依赖 |
| 5 | 测试 | `l2-compute/tests/test_alert_service.py`：① `all`/`any` 求值正确 ② interval 未到不跑 ③ `at` 错过补发 ④ 补发只一次 ⑤ 改配置 mtime 允许重推 ⑥ 抖动不推、连续 stable 才推 ⑦ 去重 key 数据未变不推 ⑧ 落盘原子写 + 重启读回 ⑨ 通知含"预览"字样、无"开仓/平仓" ⑩ osascript 失败不抛 ⑪ Telegram 缺配置跳过 ⑫ 不改账本（events 前后不变） |

**不改**：`decide.py` / `executor.py` / `ledger/` / `read_model.py` / `notify_telegram.py` /
`live_state.py` / `app.py` 的 OpenD 相关逻辑。

---

## 十、验收

- 写一条 `interval: 60` 的 CD 规则，盘中开收藏票 → 一分钟内 Mac 弹通知
- 写一条 `at: "16:30"` 规则，17:00 启动服务 → 立即补发一次，之后不重发
- 关机跨过 16:30，第二天开机 → 补发昨天那次（若"今天"已过则补当天）
- 状态文件能看到 `lastRun` / `seen` / `configMtime`，重启后读回
- 同一根 Bar + 同一规则不重复推；新 Bar 出现后可再推
- 梯子贴线抖动不推；连续 3 轮一致才推
- 通知文案含"预览"、无交易建议
- osascript 失败只记日志，告警服务不崩、其他规则照跑
- `/api/run` 前后 facts / events 不变——告警没碰账本

---

## 十一、不做的事

| 不做 | 为什么 |
|---|---|
| 告警进账本 / 进事件流 | 告警回答"通知不通知"，不是"交易不交易" |
| 改 `quote()["cd"]` / `FactView.window_hits` | 页面 CD 和事件流必须对得上（`PLAN-显示事实单一出口` 规则 3） |
| 通知里写"开仓/平仓建议" | 预览不是判定，用户自己决定 |
| 嵌套 AND/OR 布尔树 | 一层 `match` + 多条规则够用，嵌套就是第二套表达式语言 |
| eval / 用户写 Python 公式 | 安全和分叉双重风险（`CONVENTIONS.md` 二） |
| 设置页 UI | 配置文件就够，改完即生效（`CONVENTIONS.md` 四） |
| 为 CD 和梯子各建一个模块 | 同一个告警域，共用求值和通道，分两个就是分叉 |

---

## 十二、一句话

**告警是常驻的独立域：规则用户写、调度用户定、错过要补发、状态必落盘；
它只读事实、只发通知，账本和判定完全不知道它存在——结构上就不可能把预览混进真相。**
