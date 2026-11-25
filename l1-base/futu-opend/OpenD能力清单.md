# OpenD 能力清单（只了解，未实施）

> 2026-11-25 实测探测。OpenD 行情/交易登录均 True。
> 这份是"粮食在哪"的地图——知道能拿什么，需要时再决定接不接（按 ADR-0002：不预先写死在代码里）。
> 目前**已接入 L1** 的只有：实时快照（get_market_snapshot → quote 主源）。
> 2026-11-25 第二/三轮探测：把能力地图里的接口基本真调了一遍——能拿到的都拿到真数据，拿不到的搞清了原因（参数/订阅/不支持）。**能力已了解清楚。**

## 一、已实测能拿到真数据的

| 能力 | 接口 | 实测结果 |
|---|---|---|
| 实时快照 | `get_market_snapshot` | 11 标的价/量/额，已入链 |
| **新闻搜索** | `get_search_news(keyword, max_count)` | ✅ 标题/来源/时间/URL/相关标的——可替代 Google News RSS，且带 `related_securities` 结构化字段 |
| **FedWatch 目标利率概率** | `get_fed_watch_target_rate()` | ✅ 2026-12-09 会议 96.4% 概率降至 4.00-4.25%——市场定价的降息预期，直接可查 |
| 期权到期日 | `get_option_expiration_date(code)` | ✅ 多周期（周/月），2026-11-25 起 |
| 期权链 | `get_option_chain(code)` | ✅ AAPL 1226 个合约 |
| 期权波动率 | `get_option_volatility(期权代码)` | ✅ 隐含/历史波动率、波动率溢价、分析文字（注意：不是四 Greeks） |
| 经济日历 | `get_economic_calendar(...)` | ⚠️ 返回**四元组**（不是二元组），importance 参数需试对；实测这次 ret=-1 |
| **期权策略分析/Greeks** | `get_option_strategy_analysis([leg])` | ✅ **delta、theta**、盈亏平衡点、盈利概率、最大盈亏。⚠️ **没有 gamma** |
| 资金流 | `get_capital_flow(code, period_type)` | ✅ 超大单/大单/中单/小单/主力细分流入流出 |
| 空头持仓 | `get_short_interest(code)` | ✅ shares_short/short_percent/days_to_cover（⚠️多元组返回） |
| **FedWatch点阵图** | `get_fed_watch_dot_plot()` | ✅ 12行 year/rate/vote_count/is_median/median_rate，2026中位4.125% |
| **经济日历** | `get_economic_calendar(begin,end)` | ✅ 50行 title/country/star/**previous/consensus/actual**（预期差！），四元组 |
| **财报日历** | `get_earnings_calendar(Market.US)` | ✅ 17行 eps_predict/revenue_predict/ebit_predict/**iv** |
| 宏观指标列表 | `get_macro_indicator_list("US")` | ✅ 24个，含PPI同比/PCE同比，带 indicator_id |
| **分析师一致预期** | `get_research_analyst_consensus(code)` | ✅ highest/average/lowest/rating/buy/hold/sell（dict） |
| 评级概述 | `get_research_rating_summary(code)` | ✅ 机构级评级（摩根大通等），dict |
| **财务指标** | `get_financials_statements(code,statement_type=4)` | ✅ 毛利率/营业利润率/EBIT/净利率（structure_list+report_list，dict） |
| 营收构成 | `get_financials_revenue_breakdown(code)` | ✅ breakdown_list（dict） |
| 估值详情 | `get_valuation_detail(code,valuation_type=1)` | ✅ trend/market_distribution/profit_growth_rate（dict） |
| 板块列表/成分 | `get_plate_list/get_plate_stock` | ✅ 美股行业145个；半导体板块23只（验证杠杆坑） |
| 产业链 | `get_industrial_chain_list("US")` | ✅ 20条，带relation_security_list |
| **ARK持仓** | `get_ark_fund_holding()` | ✅ shares_change/weight_change（增减仓） |
| 机构列表 | `get_institution_list(Market.US)` | ✅ position_value_change/position_count_change |
| 榜单 | `get_hot_list/get_top_movers_rank/get_us_pre_market_rank/get_us_after_hours_rank` | ✅ 热议/涨跌/盘前/盘后，返回带columns的DataFrame |
| 分红日历 | `get_dividend_calendar(date)` | ⚠️ 必须传 date 参数（不传报缺参） |
| 历史K线额度 | `get_history_kl_quota()` | ✅ 总额300、按标的扣减（查一只扣1）。实测 used=1(US.GOOG 11-23拉的)、remain=299。|
| 市场状态 | `get_market_state(codes)` | ✅ code/stock_name/market_state |
| 期权/财务/技术异动 | `get_*_unusual(code)` | ✅ dict（time_range/content），需传 code |
| 轮动排名 | `get_period_change_rank(Market.US)` | ✅ 6461行带 columns |
| **晨星研报** | `get_research_morningstar_report(code)` | ✅ 5星评级/fair_value/**护城河**/uncertainty |
| **财报价格反应** | `get_financials_earnings_price_move(code)` | ✅ 110行，财报日前后逐日股价路径（day_offset） |
| 盈利价格历史 | `get_financials_earnings_price_history(code)` | ✅ 600行，带预测波动率 |
| 资金分布 | `get_capital_distribution(code)` | ✅ 超大/大/中/小单流入流出 |
| 内部人交易 | `get_insider_trade_list(code)` | ✅ 姓名/职务/交易股数/类型 |
| 股东概览 | `get_shareholders_overview(code)` | ✅ main_holder/holder_type（传统投资经理54%） |
| 分红/拆股 | `get_corporate_actions_dividends/splits` | ✅ 每股派息/除权日；拆股历史 |
| 公司简介 | `get_company_profile(code)` | ✅ 17个字段 |
| 所属板块 | `get_owner_plate([code])` | ✅ 33个板块（含"明星科技股""养老基金持仓"） |

## 二、接口存在、本轮未逐个验（能力地图，需用时再验）

**期权类**：`get_option_quote`（需 OptionStrategyLeg，直接传 code 报错）、`get_option_strategy_analysis`（策略希腊字母，需正确的 leg 构造）、`get_option_market_statistic`（成交量/持仓量）、`get_option_event`、`get_option_rank`、`get_option_screener`、`get_option_expiration_date`、`get_option_exercise_probability`（行权概率）、`get_option_underlying_his_volatility`（历史波动率）

**资金流/机构**：`get_capital_flow`（个股资金流入流出）、`get_capital_distribution`、`get_institution_holding_list`、`get_institution_distribution`、`get_short_interest`（空头持仓）、`get_short_selling_rank`、`get_holding_change_list`

**基本面/研报**：`get_financials_statements`（财务报表）、`get_financials_revenue_breakdown`（营收构成）、`get_valuation_detail`（估值含历史分位）、`get_research_analyst_consensus`（分析师一致预期）、`get_research_rating_summary`、`get_research_morningstar_report`

**宏观/事件**：`get_fed_watch_dot_plot`（点阵图）、`get_economic_calendar`、`get_earnings_calendar`（财报日历）、`get_dividend_calendar`、`get_macro_indicator_list/history`

**市场微观**：`get_order_book`（摆盘）、`get_broker_queue`（经纪队列）、`get_rt_ticker`（逐笔）、`get_market_state`、`get_capital_distribution`、`get_hot_list`（热议榜）、`get_top_movers_rank`、`get_us_pre/after_hours_rank`（盘前盘后）

**板块/产业链**：`get_plate_list`、`get_plate_stock`、`get_industrial_chain_list/detail/by_plate`（产业链）、`get_owner_plate`、`get_heat_map_data`（热力图）

**ARK/另类**：`get_ark_fund_holding`（ARK 持仓）、`get_ark_active_transaction`、`get_ark_stock_dynamic`

## 二·五、历史 K 线额度（硬约束 · 查之前必须问用户）

> **查一只股票的 K线会永久占用 1 个额度，上限 300，按"每只股票一个"扣。**
> 规则（来自用户实操经验）：今天用掉某只股票的额度，要**下个月的今天**才恢复——大约一个月的轮回。
> ⚠️ 官方文档 `get_history_kl_quota` 只说"当前周期已下载多少只 / 剩余多少"，明细带 `request_time`，**未明确写周期天数**；"一个月轮回"是用户经验，不是文档原文（按 ADR-0003 如实标注）。

**实测数据（2026-11-25）**：总额 300、已用 1（`US.GOOG` @ 2026-11-23 22:23）、剩余 299。

**这解释了架构分工**：OpenD 查 K线要扣这 300 的额度 → 所以 **K线交给 REST（不占额度）**，OpenD 只抓实时/其他。REST 通道生产的 K线不碰这个额度。

**关键澄清（2026-11-25 实测）**：额度是**按标的首次占用**——查 `US.GOOG`（已占额度）前后 used 都是 1，**重复查已占标的不再扣**。只有查**新标的**才消耗 1 个额度。

**铁律**：
1. **查新标的的 K线 → 先问用户**（消耗不可立即恢复的额度）。
2. **查已占额度的标的（如 GOOG）→ 可以随便查**，不额外扣。
3. 优先用 REST 或已落盘数据；确要查新标的，先 `get_history_kl_quota()` 报剩余给用户。

## 三、关键坑（文档已提 + 实测印证）

1. **返回结构不统一**：大多数二元组 `(ret, data)`，但 `get_economic_calendar` 是**四元组**、`request_history_kline` 是**三元组**（带 page_req_key）——用之前先看返回结构。
2. **期权接口要 OptionStrategyLeg**：`get_option_quote`/`get_option_strategy_analysis` 传字符串 code 会报错，要构造 leg 对象（`OptionType` 枚举不是 `BUY`，需查正确值）。
3. **`get_option_volatility` 只接受期权代码**，传正股报"只支持期权代码"。
4. **Greeks 结论（已验通）**：`get_option_strategy_analysis` 给 **delta + theta**（+ 盈利概率/盈亏平衡点），用 `OptionStrategyLeg(code, action=StrategyLegAction.BUY, quantity=1)` 构造。**没有 gamma、vega、rho**——OpenD 当前 SDK 不提供这四个里的三个。`get_option_volatility` 给的是 IV/HV/波动率溢价，不是 Greeks。
5. **action 枚举是 `StrategyLegAction.BUY/SELL`**（不是 OptionType——那个是 CALL/PUT）。
6. **新闻两个坑**：① `related_securities` 实测全空——"新闻→标的"映射靠关键词自己判断；② **旧闻混入**——搜"谷歌 GOOG"返回 8 条里 3 条是 2022-2023 年的（目标价130、广告疲软），必须按 `publish_time` 过滤，不能当今天的新闻用。
7. **摆盘/经纪队列要先订阅**：`get_order_book`/`get_broker_queue` 直接调报"请先订阅 OrderBook/Broker 数据"，需先 `ctx.subscribe()`。
8. **返回结构三种都有**：二元组最多；`get_economic_calendar` 四元组；`get_short_interest` 也是多元组。探测时先通用解包。
9. **榜单类返回大 DataFrame**：盘前/盘后榜 18287 行，别无脑全拉，注意 count/filter 参数。
10. **研报/财务类返回 dict**（不是 DataFrame）：一致预期/财务指标/估值详情都是嵌套 dict，取字段要按 key 挖。


## 四、和 Shepherd 框架的关联（判断价值，不是实施）

- **FedWatch 概率** → 框架里反复说"猜美联储没用、但要看市场定价"——这个接口直接给出市场定价的降息概率，正是框架要的东西。
- **期权波动率/未平仓** → "肥尾里找不对称"那套，IV/HV 溢价能佐证情绪极端。
- **新闻搜索** → 现在的"分级 Big News"靠 Google News 标题，OpenD 新闻带来源和关联标的，质量更高。
- **资金流/机构持仓/空头** → "找反方、找证据""别人情绪极端时反过来"这些招式的数据源。

> 一句话：**OpenD 不只是快照，它是一个完整的数据宝库；已入链的只有快照，其余按需要再接（ADR-0002 让正确路径好走——不预先堆代码）。**
