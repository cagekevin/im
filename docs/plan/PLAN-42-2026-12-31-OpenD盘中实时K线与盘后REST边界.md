# PLAN-42 · 盘中交易计划及 OpenD 与 REST 边界

2026-12-31 建立 / 2027-01-02 修订 ｜ 状态：**基础链路及单票剧本注册表已实施；正式交易时段推送延迟待验收**

目标：减少开盘信息过载；盘前确定剧本、观察位、失效和目标 R，盘中看图，不重复问 AI、验算或自动判定。2027-01-02 用户明确取消旧 Discord 盘中告警；富途价格闹钟由既有 AI 盘前流程处理，页面无闹钟管理。

## 1. 业务闭环与所有权

- Watchlist (`config/watchlist.json`) 是标的唯一来源；注册表 `config/trade_plans.json` 由 L3 `trade_plans.py` 持有，每条为 `{symbol: {enabled, playbook}}`。Agent 是生产者，不维护当前剧本副本。每票一份完整剧本（1–4 个走势假设 `scenes`）；`enabled` 是单票盘中关注意图，不能逐场景启停。
- `publish`：更新该票完整剧本，保留关注状态；新票默认未关注且必须属于 Watchlist。`enable`：只能启用已登记剧本的 Watchlist 股票。`disable`：仅移出关注，保留剧本。`clear`：删除该票完整注册记录及关注；移出 Watchlist 最后一处概念成员时同步删除整票；重新加入 Watchlist 不恢复旧剧本。旧 JSON 仅历史归档，不参与运行时。
- 迁移现有 17 份、47 个场景。按用户最新要求清掉不在 Watchlist 的 US.QS、US.SOXX，当前注册 15 份、43 场景；已开启的 US.QQQ 保留。原始日期、触发语句、结构价、目标和赔率证明保留，作者显式风险金额差值为缓冲；不猜缺失参考入场，不为数值模糊的观察场景赋予多空方向。区间目标保留两端，不造一条中点。原历史 JSON 归档备查（非当前数据）。
- 原有三页不变，第四页左侧只显示关注股票；从已登记但未关注的股票添加，支持移出及清空整票。右侧复用现有 K 线、原指标与缩放联动；增加 5m 保留 30m/60m/2h/4h/daily/weekly，切场景仅更换该场景的图线和观察带；切周期保留当前场景。原赔率证明和触发说明可查看，不增加独立操作面板。
- 无自动背驰/失效/删剧本/买卖判断/自动下单/自动闹钟；Discord 出图等非告警功能继续可用。AI 核实剧本后通过现有发布入口，用同一 `playbook` 数据出图，按已有富途闹钟 SOP 设置价格提醒。

## 2. 数据流：OpenD 只为实时显示

```
全 Watchlist ─ 60s 市场快照 ─────────── quote_state
启用的注册股票 ── 常驻 SDK 订阅 QUOTE 与 K ─┘
                    最近 60 根 seed + 盘中 push
                                 ↓
    正式历史预热 ─ L2 scan.live_facts ─ live_state ─┐
REST 正式数据 ─ 正式 facts ────合并显示 ──────┴→ K线 + 剧本价位/R
                          └→ 正式研究、筛选、账本
```

- `app._opend_subscription_plan` 仅启用且在 Watchlist 的注册股票，订阅原六周期 + 5m + 逐票既有 extraPeriods + QUOTE，按 `(symbol, subtype)` 去重；切视图不改变订阅，退出关注后按 SDK 持有期释放。删除旧收藏 `useOpenD`、旧告警专用周期配置、告警求值/状态/规则/设置、旧盘中 REST 盯盘脚本；既有 60s 广覆盖报价及收藏 extraPeriods 继续保留。
- L1 `adapter.py` 单常驻 SDK worker（stdin 动态需求，JSON lines 状态与行情）。按需 `subscribe(..., subscribe_push=True, session=Session.RTH)`，新 pair `get_cur_kline(code,60,ktype,AuType.QFQ)` seed，后续 `CurKlineHandlerBase` / `StockQuoteHandlerBase` 推送。同 bar 更新时间不造新 bar；不调用 `request_history_kline`，不增加历史额度依赖；退订满足 SDK 最短持有时间、错误/断线显式报告。
- 正式 REST 负责历史完整性，尤其新增 5m 仅对关注计划票盘后额外准备；不扩大全市场默认周期/筛选范围。L2 以正式历史与真实重叠 seed 预热计算临时 Facts，最多 370 根。无正式 5m 时显示实际 60 根；若下午首次连接 60 根不足覆盖全日则报缺，不补造 K 线。`live_state` 同 asOf 正式优先，仅接正式末根之后临时事实；不落盘、不污染正式事实、账本或复制 AI 的 facts card。
- `quote_state.merge` 按行情时间合并快慢报价；新 worker 约 5s 同步需求、3s 批量发布，前台计划页约 15s 刷新，目标正常条件 + 实际有行情变化时端到端 ≤30s，非市场保证。休市/无数据/错误/不实时明确展示。无需因五分钟 K 线未收盘等待五分钟刷新。

## 3. 单票数据与 R

- `playbook.asOf` 保留日期或带时区时间；`scenes` 必含 rank/dir/title/`why`/`price_levels`（`why` 是作者 1–3 句白话“为什么选这个位置、依据与证伪”，网页悬停卡只展示它）：一个价位一条 `{price,roles,zone?,label?,note?,high?,proof?,good?}`，`roles` 取 `zone_low/zone_high/entry/stop/target/level`（同价多角色写进同一条 roles，不再分 observation/entry/stop/targets/chart_levels 五套字段；观察区上下沿成对并带 zone 序号）；可选原文 trigger、stop_buffer、oco、probTag、note；作者的报告元数据同一 playbook 保存给出图。原作者赔率证明保留；价位不从运行时文本猜。观察类/入场或有效止损缺失时 R 不适用。
- L2 `trade_math.plan_rr` 为唯一方向公式，由原 Agent 公式移来。读取时由 `project()` 以原参考入场、固定失效、固定目标和明确缓冲现算 planR/nominalR（区间两端各有值），盘中再把同一公式的 entry 替换为当前有效报价得到 remainingR；派生 R 不存进注册表。无实时价时剩余 R 不伪装成实时，未知缓冲标名义，价格到/越过目标不伪装正向空间。仅展示，不验策略或发信号；实际成交、盈亏另归账本。

## 4. 接口与前后端

HTTP 路由数量不增：

| 接口 | 变更 |
|---|---|
| `POST /api/settings` | `section=trade_plans` 的 `publish/enable/disable/clear`；同一原子文件锁；旧 `alerts/opend` 专用设置删除，`notify` 非告警通知仍可配置。 |
| `GET /api/overview?view=plans` | `rows` 为关注股票行情；`registered` 为 Watchlist 内全部已登记剧本的 `{symbol,asOf}[]`；同已有 `levels/levelLabels`。 |
| `GET /api/stock/{symbol}?view=plans` | 原行情/图表及 playbook（日期/场景与 R）/liveStatus；正常 view 与复制正式 facts card 不变。 |
| `GET /playbook/{symbol}` | 个股页剧本 Tab 栏「完整剧本 ↗」链接：按注册表原文现场渲染电脑端完整剧本 HTML（不含 K 线图）；`playbook_doc.build_html` 唯一 owner，离线出图脚本复用并内嵌图表。 |
| `POST /api/concepts` | Watchlist 成员删完时删除其整票注册剧本；从一个概念移出但仍在别的概念时保留。 |
| `GET /api/opend` / `POST /api/fetch` | 原 OpenD start/stop 与状态；不新增行情接口。 |

三问：owner 已由 `paths_l3`、`trade_plans`、`data_ctx`、`read_model`、`app`、`live_state`、`quote_state`、L2 `scan`/`trade_math`、L1 `adapter` 分工；通道复用既有 settings、overview、stock 与 OpenD start/stop；形态仅单票注册记录及既有读模型，不建第二份剧本清单、场景关注开关或通知路径。

## 5. 实机与验收

- 本地 `.codebuddy/skills/futu/futuapi` 指南、SDK 已核对，不联网研究。2027-01-02 周末用 US.SPY 样本：空闲订阅额度 300；5m/2h/4h/周线/QUOTE 均成功；四种 K 请求 370 实际均返回 60 根；持有 63 秒成功退订。真实未收盘 push 延迟、断线/半日边界待交易时段验收。
- 现有 QQQ 注册剧本已用真实读模型验证，两场景与原日线数据可读取；5m 目前无正式事实，休市不造数据。15 份当前注册剧本、43 场景；1 票已启用，8 pair（七周期 + QUOTE）。无历史 K 线抓取或实际提醒操作。测试只在隔离状态路径中运行。
- 旧告警测试随功能删除；保留订阅、正式优先、单票生命周期、现价 R、报价时间、历史缺失、Watchlist 移除和原网站/账本回归。实际服务重启和次交易日真实更新仍待用户环境验收。
