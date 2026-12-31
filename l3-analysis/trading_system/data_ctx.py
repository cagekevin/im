"""一次请求 / 一轮构建的外部数据上下文。**交易线唯一碰盘的地方。**

## 解决什么问题

重复计算不是"某处多读了一次"，而是"任何地方都允许自己去读"。
谁要用数据谁就读，于是同一份文件一轮里被读 3 次、5 次；每次变慢就加一个
memo，下次又在别处长回来。用户的原话："你他妈要从根上去治疗它。"

这里把外部世界收成一个对象：**构造时读一次，之后只发数据。**
组装层（read_model / executor）只收 ctx——
拿不到 `store` / `l2_in` / `concepts` 的引用，就不可能在背后再读一遍。

## 为什么这不是缓存

    缓存   调用方照旧调 read_facts(level, sym)，函数内部决定读不读。
           → 重复调用照样发生，只是变快；新增消费者要重新判断"该不该复用"。
    上下文 调用方**必须**收下这个对象才有数据。
           → 重复调用不存在；新增消费者不需要知道任何关于复用的事。

## 生命周期

一次请求 / 一轮构建。请求结束就丢弃。
跨请求的解析缓存仍在 `store` 里（按 mtime 失效），但**只有这里能调它**——
这条由 `tests/test_layering.py::TestDataComesFromOnePlace` 守着。

## 读什么、什么时候读

全部**惰性**：没人要就不读。但一旦读过就只读这一次，形状是"事实"，
在这一轮里不会再变（事实表只追加、事件流只追加）。
"""
import _boot_trading  # noqa: E402,F401  sys.path 只在这里设一次
import settings

import json                # noqa: E402
import os                  # noqa: E402

import concepts            # noqa: E402
import decide              # noqa: E402
import events              # noqa: E402
import l2_in               # noqa: E402
import l2_out              # noqa: E402
import paths_l3 as paths   # noqa: E402
import periods             # noqa: E402
import scanner_expr        # noqa: E402
import store               # noqa: E402
import timeutil            # noqa: E402


class RoundContext(object):
    """一轮的数据。同一个对象发给所有组装函数，谁都不许自己再读盘。"""

    def __init__(self, date=None, with_quotes=False):
        self.date = date
        self.observed_at = timeutil.now_iso()
        self.today = date or self.observed_at[:10]
        # 默认不取快照：判定/写路径（executor / tick）根本不用，取了是白干。
        # 只有显示入口（read_model._ctx / app 的 API）显式传 with_quotes=True。
        # 一次请求只取一次快照：轮询线程在渲染中途换快照会让同一页两个价。
        if with_quotes:
            import quote_state
            self._quote_snap = quote_state.snapshot()
        else:
            self._quote_snap = {}
        # 一轮一个 runId：3 个周期各取一次时钟，就会在同一轮里出 3 个 runId，
        # 事后分不清哪些事件是同一次运行写的。
        self.runId = "run-%s-%s" % (
            self.observed_at[:10].replace("-", ""),
            self.observed_at[11:19].replace(":", ""))

        self._events = None
        self._state = None
        self._params = None
        self._version = None
        self._watchlist_raw = None
        self._build = None

        self._facts = {}        # {(level, symbol): [row, ...]}
        self._fact_syms = {}    # {level: [symbol, ...]} 事实表目录
        self._names = {}        # {(level, symbol): 名称}
        self._hits = {}         # {(level, symbol): (has_buy, has_sell)}
        self._fact_levels = None
        self._index = None
        self._by_symbol_index = None     # (id(fact_index), {sym: {lv: Fact}})
        self._by_concept = None
        self._by_sub = None
        self._market_health = None
        self._market_health_loaded = False
        self._rs = None
        self._rs_loaded = False
        self._rs_map = None
        self._cd_breadth = None
        self._terminal_rs_history = None
        self._market_breadth = None
        self._chanlun_config = None
        self._chanlun_screen = {}

        # 配置 / 静态文档快照（PLAN-40 I4）：同请求各读一次，彼此同版；
        # 不编数据版本。
        self._scanner_config = None
        self._ui_config = None
        self._discipline_items = None
        self._intent = None
        self._intent_loaded = False
        self._starred_doc = None
        self._company_profiles = None
        self._facts_card_prompt = None
        self._winner_pool = None
        self._g3 = False
        self._g3_loaded = False

    # ------------------------------------------------------------------
    # 事件流 / 账户状态
    # ------------------------------------------------------------------

    @property
    def events(self):
        """全部事件，按日期升序。读一次。"""
        if self._events is None:
            self._events = events.load_events()
        return self._events

    def events_until(self, date):
        """截到某天（含）为止的事件。**从已经读进来的那份里筛，不再读盘。**"""
        return [e for e in self.events if (e.get("date") or "") <= date]

    @property
    def state(self):
        """观察池 / 持仓 / 账本。从事件推导，**一轮只推一次**。"""
        if self._state is None:
            # 观察池按当前清单过滤：从清单删掉的票不在观察池/扫描/异常里出现。
            self._state = events.derive(self.events,
                                        watch_symbols=self.watch_symbols)
        return self._state

    def derive(self, evs, as_of=None):
        """从**给定**的事件推导状态（历史分支用截断后的那一份）。

        这和 `state` 是两件事：`state` 是"现在"，这个函数是"某一天"。
        但读盘都不该发生在调用方手里，所以入口仍然收在这里。
        """
        return events.derive(evs, as_of=as_of,
                             watch_symbols=self.watch_symbols)

    # ------------------------------------------------------------------
    # 配置
    # ------------------------------------------------------------------

    @property
    def params(self):
        if self._params is None:
            self._params, self._version = settings.load_params()
        return self._params

    @property
    def version(self):
        if self._params is None:
            self.params
        return self._version

    @property
    def chanlun_config(self):
        """缠论配置（config/chanlun.json，全量键）。一屏只读一次；缺文件/坏 JSON 原样抛错。

        文件是 L3 意图（PLAN-31），L2 不读它——L3 读出来整份传给 `chanlun.compute`。
        """
        if self._chanlun_config is None:
            with open(paths.chanlun_config_path(), encoding="utf-8") as f:
                self._chanlun_config = json.load(f)
        return self._chanlun_config

    @property
    def scanner_config(self):
        """筛选器配置快照：fields / presets / labels 同请求一次读出、三者同版。"""
        if self._scanner_config is None:
            self._scanner_config = {
                "fields": scanner_expr.load_fields(),
                "presets": settings.config_json(
                    "scanner_presets.json", "筛选器预设").get("presets") or [],
                "labels": settings.config_json(
                    "scanner_labels.json", "筛选器展示文案"),
            }
        return self._scanner_config

    @property
    def ui_config(self):
        """展示词 / 大盘健康词表，ui.json 同请求只读一次。"""
        if self._ui_config is None:
            doc = settings.config_json("ui.json", "展示词")
            self._ui_config = {
                "text": settings.ui_text(doc),
                "marketHealth": settings.market_health_labels(doc),
            }
        return self._ui_config

    @property
    def ui_text(self):
        return self.ui_config["text"]

    @property
    def market_health_labels(self):
        return self.ui_config["marketHealth"]

    @property
    def discipline_items(self):
        if self._discipline_items is None:
            doc = settings.config_json("discipline.json", "纪律总表")
            self._discipline_items = settings.discipline_items(doc)
        return self._discipline_items

    @property
    def intent(self):
        """L3 意图（intent.json）：同请求读一次。"""
        if not self._intent_loaded:
            self._intent = settings.intent()
            self._intent_loaded = True
        return self._intent

    @property
    def starred_doc(self):
        """收藏原始文档（config/starred.json）：同请求读一次。缺文件 = 未收藏 []；
        读失败 / 坏 JSON / 非数组 → 原样抛错，不降级为空。"""
        if self._starred_doc is None:
            path = paths.starred_path()
            try:
                with open(path, encoding="utf-8") as f:
                    doc = json.load(f)
            except FileNotFoundError:
                doc = []
            if not isinstance(doc, list):
                raise ValueError("starred.json 格式错误（应为数组）：%s" % path)
            self._starred_doc = doc
        return self._starred_doc

    @property
    def facts_card_prompt(self):
        """事实卡分析提示词模板（config/facts_card_prompt.txt）：同请求读一次。"""
        if self._facts_card_prompt is None:
            with open(paths.facts_card_prompt_path(), encoding="utf-8") as f:
                self._facts_card_prompt = f.read()
        return self._facts_card_prompt

    @property
    def winner_pool(self):
        """上游粗筛包的结构化候选池：同请求读一次；缺文件 = 空对象。"""
        if self._winner_pool is None:
            path = paths.winner_pool_path()
            try:
                with open(path, encoding="utf-8") as f:
                    doc = json.load(f)
            except FileNotFoundError:
                doc = {}
            if not isinstance(doc, dict):
                raise ValueError("winner_pool.json 格式错误（应为对象）：%s" % path)
            self._winner_pool = doc
        return self._winner_pool

    def company_profile(self, symbol):
        """标的业务简介（静态知识）：company_profiles.json 同请求读一次。
        缺文件 = 没有简介 None；读失败 / 坏 JSON 原样抛错。"""
        if self._company_profiles is None:
            path = paths.company_profiles_path()
            try:
                with open(path, encoding="utf-8") as f:
                    doc = json.load(f)
            except FileNotFoundError:
                doc = {}
            if not isinstance(doc, dict):
                raise ValueError("company_profiles.json 格式错误（应为对象）：%s" % path)
            self._company_profiles = doc
        return self._company_profiles.get(symbol)

    @property
    def g3_passed(self):
        """影子运行 G-3 是否通过：shadow.json 同请求读一次。
        文件缺失 = 未通过 False；读失败 / 坏 JSON 原样抛错。"""
        if not self._g3_loaded:
            path = os.path.join(paths.trading_state_dir(), "shadow.json")
            try:
                with open(path, encoding="utf-8") as f:
                    doc = json.load(f)
            except FileNotFoundError:
                value = False
            else:
                if not isinstance(doc, dict):
                    raise ValueError("shadow.json 格式错误（应为对象）：%s" % path)
                value = bool(doc.get("g3Passed"))
            self._g3 = value
            self._g3_loaded = True
        return self._g3

    def chanlun_screen(self, level):
        """某周期的缠论选股快照（PLAN-32，L2 产物）。一屏只读一次。

        - 文件缺失 → 返回 {}（调用方据此判字段不可用，不编值）；
        - JSON 损坏 → 抛错（错误契约，不静默当没有）。
        """
        if level in self._chanlun_screen:
            return self._chanlun_screen[level]
        doc = l2_out.read_chanlun_screen(level)
        self._chanlun_screen[level] = doc
        return doc

    # ------------------------------------------------------------------
    # 清单（概念表）
    # ------------------------------------------------------------------

    @property
    def watchlist_raw(self):
        """清单正文。读一次，下面的派生全部复用它。"""
        if self._watchlist_raw is None:
            self._watchlist_raw = concepts.load_raw()
        return self._watchlist_raw

    def symbol_index(self):
        """symbol → [概念]。派生一次就记住，别在每只票上重建一遍。"""
        if self._index is None:
            self._index = concepts.symbol_index(raw=self.watchlist_raw)
        return self._index

    def concept_of(self, symbol):
        """这只票属于哪些概念。"""
        return self.symbol_index().get(symbol, [])

    def members_by_concept(self):
        if self._by_concept is None:
            self._by_concept = concepts.members_by_concept(raw=self.watchlist_raw)
        return self._by_concept

    def by_subconcept(self):
        if self._by_sub is None:
            self._by_sub = concepts.by_subconcept(raw=self.watchlist_raw)
        return self._by_sub

    def members(self, concept):
        return concepts.members(concept, raw=self.watchlist_raw)

    @property
    def watch_symbols(self):
        """要扫的全部标的。清单只有一个 owner，去重逻辑也在那里。"""
        return concepts.all_members(raw=self.watchlist_raw)

    # ------------------------------------------------------------------
    # 外部数据（大盘健康 / 全市场 RS）：只展示，不进判定 / 账本
    # ------------------------------------------------------------------

    @property
    def market_health(self):
        """大盘健康快照（外部最新一期）。没拉到返回 None。一次请求只读一次。"""
        if not self._market_health_loaded:
            self._market_health = l2_in.market_health_doc()
            self._market_health_loaded = True
        return self._market_health

    @property
    def rs(self):
        """全市场 RS 快照（外部最新一期，`{date, universe, bySymbol}`）。没拉到返回 None。"""
        if not self._rs_loaded:
            self._rs = l2_in.rs_doc()
            self._rs_loaded = True
        return self._rs

    @property
    def cd_breadth(self):
        """全市场 CD 广度序列（展示用，不进判定/账本）。

        一轮读一次：store 按事实表 mtime/size 缓存，事实表没变就不重解析。
        聚合本身每次请求现算，所以事实表一追加、下次请求自然就是新的。
        """
        if self._cd_breadth is None:
            self._cd_breadth = store.cd_breadth_series()
        return self._cd_breadth

    @property
    def rs_history(self):
        """板块比较所需的最近 21 个 RS 快照。"""
        if self._terminal_rs_history is None:
            self._terminal_rs_history = l2_in.rs_snapshots(21)
        return self._terminal_rs_history

    @property
    def market_breadth(self):
        if self._market_breadth is None:
            self._market_breadth = l2_in.market_breadth_doc() or {}
        return self._market_breadth

    def rs_of(self, symbol):
        """某只票的 RS 整数（0-100）；没有返回 None。不填 0、不猜。"""
        if self._rs_map is None:
            doc = self.rs or {}
            self._rs_map = {sym: rec.get("rs")
                            for sym, rec in (doc.get("bySymbol") or {}).items()
                            if isinstance(rec, dict) and rec.get("rs") is not None}
        return self._rs_map.get(symbol)

    # ------------------------------------------------------------------
    # 事实表
    # ------------------------------------------------------------------

    @property
    def fact_levels(self):
        """事实表里有数据的周期。"""
        if self._fact_levels is None:
            self._fact_levels = l2_out.fact_levels()
        return self._fact_levels

    def fact_symbols(self, level):
        """某周期事实表里有数据的标的名单（只读目录，不读内容）。"""
        if level not in self._fact_syms:
            self._fact_syms[level] = set(l2_out.fact_symbols(level))
        return self._fact_syms[level]

    # ---- 显示配额：实时快照只从这里进，判定/账本结构上够不到 ----

    @property
    def quotes(self):
        """{symbol: rec}。一次请求一份、只读；`with_quotes=False` 时为空。

        只有 `quote()` 消费它做价格/涨跌的显示投影；判定/账本/窗口都不看。
        """
        return self._quote_snap

    def facts(self, level, symbol):
        """某只票某个周期的**纯 REST**事实，按 asOf 升序。

        判定/账本/窗口/显示全都走这里，恒为落盘数据。
        **返回的是缓存里的列表本身，调用方不许原地改它。**
        没有就是 []（"还没算"由调用方判断，这里不编）。
        价格/涨跌的实时值由 `quote()` 从 `quotes` 叠加，不在这里加分支。
        """
        key = (level, symbol)
        got = self._facts.get(key)
        if got is None:
            got = store.read_facts(level, symbol)
            self._facts[key] = got
        return got

    def has_facts(self, level, symbol):
        return bool(self.facts(level, symbol))

    def window(self, level, symbol):
        """该周期最近 5 个交易日窗口内命中的 CD → (buy 命中行, sell 命中行)。

        **唯一的 5 日窗口实现。** 返回**命中的那一行**（dict，没有就是 None），
        不是布尔——因为消费者需要的形状不一样：

          · 共振 / 概念表 / 简表 只需要"有没有"      → 用 `window_hits()`
          · `new_cd_signals` 还要命中那根的 asOf    → 用 `window()`

        只给布尔的话，后者会绕开这里自己再切一次窗口——那就是第四份实现，
        改口径时它不会跟着改（2026-12-06 修的就是这个漏网）。

        窗口 = 5 个交易日，根数按周期换算（日 5 / 30m 65 / 周 1）。
        取窗口里**最新**的那一根命中（`reversed`），早先的已经过期。
        结果按 (level, symbol) 记住：同一轮里所有消费者问的是同一件事。
        """
        key = (level, symbol)
        got = self._hits.get(key)
        if got is None:
            n = periods.bars_per_5_days(level)
            window = self.facts(level, symbol)[-n:]
            got = (
                next((f for f in reversed(window) if f.get("cdBuy")), None),
                next((f for f in reversed(window) if f.get("cdSell")), None),
            )
            self._hits[key] = got
        return got

    def window_hits(self, level, symbol):
        """该周期窗口内有没有出过 CD → (has_buy, has_sell)。

        `window()` 的布尔视图。两者共用同一份缓存，不会各算一次。
        """
        buy, sell = self.window(level, symbol)
        return (buy is not None, sell is not None)

    def as_fact(self, level, symbol, row):
        """事实表的一行 → `Fact`。

        **这是"Fact 从哪来"的唯一实现。** 判断层要的 Fact 只能是落盘的这一份：
        让它在内存里再扫一遍 K 线，同一根 Bar 就有两个来源，
        页面列表和详情页会对不上（2026-12-05 修）。
        """
        # **无损转换**：事实表的一行就是一根 Fact，字段原样搬过去。
        # 不能用 CORE_FIELDS 过滤——那是"每行必须有这些键"（判断老 schema 用），
        # 不是"只允许这些键"。拿它当白名单会把可选指标（distBlueUpper / chg20 /
        # chg60 / distHigh / pct250）静默丢掉，页面上的"距上沿"就成了横线。
        #
        # 用 `dict(row)` 整体拷贝而不是逐键 `in` 判断：前者在 C 层一次完成，
        # 后者是 Python 层每个键一次哈希查找。这里会被调 ~1000 次/轮。
        kwargs = dict(row)
        kwargs.pop("symbol", None)     # 文件名里有，行里本来没有；防御老数据
        kwargs.pop("level", None)
        return l2_out.Fact(symbol=symbol, level=level, **kwargs)

    def fact_index_by_symbol(self, index):
        """{(sym, lv): Fact} → {sym: {lv: Fact}}，按 index 身份只建一次。

        `quote()` 要按 symbol 取该票全部周期；没有分桶时每次线性扫全量
        index（一次 overview 354 次 quote × 1111 条 ≈ 39 万次）。分桶挂 ctx
        上，一轮只建一次——不是每次 `fact_view()` 重建（一次 overview 调 4 次）。
        """
        if self._by_symbol_index is None or self._by_symbol_index[0] is not index:
            out = {}
            for (sym, lv), f in index.items():
                out.setdefault(sym, {})[lv] = f
            self._by_symbol_index = (index, out)
        return self._by_symbol_index[1]

    def latest_facts(self, level, symbols):
        """{(symbol): (前一根 Fact 或 None, 这一根 Fact)}，以及缺口。

        返回 (pairs, gaps)：
          pairs  {symbol: (prev, cur)}
          gaps   {symbol: 原因} —— 表里没有 / 表是旧 schema

        判断只需要**每只票的最新一根**（外加再前一根用来判穿出/跌破），
        所以这里只取最后两行，不把整段历史搬进内存。
        """
        pairs, gaps = {}, {}
        need = set(l2_out.CORE_FIELDS)
        for sym in symbols:
            rows = self.facts(level, sym)
            if not rows:
                gaps[sym] = "no_fact"
                continue
            cur_row = rows[-1]
            lack = need.difference(cur_row)
            if lack:
                # 老 schema：缺 core 字段。补表不自动重建，这里如实报缺，不猜默认值。
                gaps[sym] = "schema_old:%s" % ",".join(sorted(lack)[:3])
                continue
            cur = self.as_fact(level, sym, cur_row)
            prev = self.as_fact(level, sym, rows[-2]) if len(rows) > 1 else None
            pairs[sym] = (prev, cur)
        return pairs, gaps

    # ------------------------------------------------------------------
    # 身份（不读 K 线）
    # ------------------------------------------------------------------

    def symbol_name(self, level, symbol):
        """标的名：外部 RS 身份（company_name）→ 空。不读 K 线文件。"""
        key = (level, symbol)
        if key not in self._names:
            rec = ((self.rs or {}).get("bySymbol") or {}).get(symbol) or {}
            full = rec.get("full") if isinstance(rec, dict) else {}
            self._names[key] = (full or {}).get("company_name") or ""
        return self._names[key]

    # ------------------------------------------------------------------
    # 一轮判定（结果也只算一次）
    # ------------------------------------------------------------------

    def build(self):
        """跑一轮判定。同一份 ctx 上只跑一次——这就是"页面各块共用一份判断"。

        `facts()` 恒为纯 REST，判定/账本结构上不可能读到 live，
        不需要在 build 前后切开关或清 `_hits`（CD 也恒 REST）。
        """
        if self._build is None:
            import executor     # 延迟 import：executor 也要 import 本模块
            self._build = executor.build_levels(ctx=self)
        return self._build
