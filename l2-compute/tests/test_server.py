"""服务层测试（P4-a）：落盘幂等、历史不重算、序列等长、404/200 语义。

跑法（在 l2-compute/ 下）：
    python3 -m unittest discover -s tests -v
"""
import json
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

L2 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
L3 = os.path.abspath(os.path.join(L2, "..", "l3-analysis", "trading_system"))
sys.path.insert(0, L2)
sys.path.insert(0, os.path.join(L3, "ledger"))           # 交易线 L3：events / writer / money / concepts
sys.path.insert(0, os.path.join(L3, "server"))
sys.path.insert(0, L3)

import concepts    # noqa: E402
import events      # noqa: E402
import executor    # noqa: E402
import l2_in       # noqa: E402
import l2_out      # noqa: E402
import paths       # noqa: E402
import periods     # noqa: E402
import read_model  # noqa: E402
import store       # noqa: E402
import writer      # noqa: E402

PARAMS = {"capital": 100000, "positionSize": 10000, "maxPerConcept": 2}


class TestScanScope(unittest.TestCase):
    """持仓票即使不在清单里，也必须被扫到并留痕。"""

    def test_holding_outside_watchlist_is_scanned_and_reported(self):
        from unittest import mock

        seen = {}

        import data_ctx

        def fake_latest(_self, level, symbols):
            # 只记**第一次**调用：那是 build() 的扫描范围，也是本用例要断言的契约。
            if "symbols" not in seen:
                seen["symbols"] = list(symbols or [])
            return {}, {"US.GONE": "no_fact"}

        state = {
            "watchlist": [], "ledger": [], "anomalies": [],
            "positions": [{"tradeId": "T1", "symbol": "US.GONE", "level": "daily"}],
        }
        with mock.patch.object(executor.events, "derive", return_value=state), \
                mock.patch.object(executor.bar_io, "scope_info",
                                  return_value=([], ["US.GONE"], [])), \
                mock.patch.object(data_ctx.RoundContext, "latest_facts",
                                  new=fake_latest), \
                mock.patch.object(executor.concepts, "all_members",
                                  return_value=["US.X"]), \
                mock.patch.object(executor.decide_mod, "load_params",
                                  return_value=(PARAMS, "t")), \
                mock.patch.object(executor.concepts, "symbol_index", return_value={}):
            b = executor.build("daily")

        self.assertIn("US.GONE", seen["symbols"], "持仓必须进扫描范围，否则永远平不掉")
        kinds = [a["kind"] for a in b["anomalies"]]
        self.assertIn("position_no_bar", kinds, "有持仓没 Bar 必须留痕")
        self.assertNotIn("out_of_scope", kinds, "补扫进来的不算清单外")


@unittest.skipUnless(l2_in.kline_exists("US.SPY", "daily"),
                     "本机没有 K 线数据")
class TestReadModelShape(unittest.TestCase):
    """读模型的结构契约。

    **整个类共用一份 payload**：daily() 是 (事实表, 事件流, 清单) 的纯函数输出，
    同一份数据下每条断言看到的都是同一个结果。原来 6 条用例各算一遍，
    光这一项就是 10 秒——重复的是执行，不是覆盖。
    需要**独立状态**的用例（换 EVENTS_PATH 的）自己算，不受这里影响。
    """

    @classmethod
    def setUpClass(cls):
        cls.d = read_model.daily()

    def test_daily_required_keys(self):
        d = self.d
        for k in ("date", "asOf", "market", "watchlist", "anomalies",
                  "brief", "positions", "ledger",
                  "g3Passed", "eventsCount", "scope"):
            self.assertIn(k, d)
        self.assertEqual(len(d["market"]), 4)
        for m in d["market"]:
            self.assertTrue(m["source"].startswith("l1-base/data/kline/"))

    def test_series_arrays_are_aligned(self):
        """四条梯子必须与 bars 等长；指标数据统一挂 indicators 下（PLAN-31 4.3）。"""
        s = read_model.stock("US.SPY")
        n = len(s["bars"])
        ladder = s["indicators"]["ladder"]
        for k in ("blueUpper", "blueLower", "yellowUpper", "yellowLower"):
            self.assertEqual(len(ladder[k]), n, k)
        self.assertEqual(s["lastBarAt"], s["bars"][-1]["ts"])
        cl = s["indicators"]["chanlun"]
        self.assertIn("bis", cl, "默认口径下至少要出笔；算不出必须是 error 而不是空 dict")
        for k in ("bis", "xds", "zsds", "bi_zss", "xd_zss", "bcs", "mmds"):
            self.assertIn(k, cl, k)
        for b in cl["bis"]:
            self.assertIn(b["linestyle"], ("0", "1"))
            for pt in b["points"]:
                self.assertTrue(0 <= pt["time"] < n)
                self.assertIsInstance(pt["time"], int)

    def test_unknown_symbol_is_404(self):
        with self.assertRaises(KeyError):
            read_model.stock("US.NOT_A_SYMBOL")

    def test_missing_level_is_not_ingested(self):
        """标的在、周期没接 → 200 + not_ingested，不是 404，也不画假图。

        **不绑在磁盘上有没有某只票**（2026-12-05 修）：现在 86 只票五个周期
        全都有文件，"有日线没 30m"的真实样本根本不存在，原来写死的 US.BOTZ
        已经不在池里，测试报的是 KeyError——证明的是数据变了，不是代码坏了。

        契约是「事实表空 + 日线在 = not_ingested」。条件自己造，证明的是分支。
        """
        from unittest import mock
        import data_ctx
        sym = l2_in.kline_symbols("daily")[0]
        # 打**数据源**：read_model 已经没有读盘能力了，它只能从 ctx 取。
        with mock.patch.object(store, "read_facts", return_value=[]), \
                mock.patch.object(data_ctx.l2_in, "kline_exists", return_value=True):
            s = read_model.stock(sym, "30m")
        self.assertEqual(s["bars"], [])
        self.assertEqual(s["reason"], "not_ingested")
        self.assertIsNone(s["asOf"])

    def test_concepts_split_by_sub(self):
        """有子类的概念必须**按子类分行**，不能合成一行。

        ⚠️ 不写死"比特币有 3 个子类"（2026-12-05 修）：
        子类数量取决于清单内容（矿机那 3 只被流动性门槛筛掉了，从 3 变 2），
        写死数量等于把测试绑在数据上，改清单就红，而代码没错。

        要守的是**结构**：一个概念有几个子类，就出几行，且 sub 不为 None。
        """
        d = self.d
        raw = concepts.load_raw()
        for cname, body in raw.items():
            want = len((body.get("subs") or {}))
            got = [c["sub"] for c in d["concepts"] if c["concept"] == cname]
            self.assertEqual(len(got), want,
                             "%s 有 %d 个子类，却出了 %d 行" % (cname, want, len(got)))
            if want > 1 or list((body.get("subs") or {}).keys()) != [""]:
                self.assertNotIn(None, got, "%s 的子类不能塌成一个空值" % cname)

    def test_concepts_cd_is_per_level(self):
        """概念卡的 CD 命中按周期给，不再是日线单周期两个数。"""
        d = self.d
        for c in d["concepts"]:
            self.assertIn("cdByLevel", c)
            self.assertNotIn("buyHits", c)
            self.assertNotIn("sellHits", c)
            for lv, hit in c["cdByLevel"].items():
                self.assertIn(lv, ("weekly", "daily", "4h", "2h", "60m", "30m"))
                self.assertGreater(hit["buy"] + hit["sell"], 0,
                                   "只有有命中的周期才写进来")
        scope = {x["symbol"] for x in d["brief"]}
        self.assertIsInstance(scope, set)

    def test_account_adds_up(self):
        """本金 = 持仓成本 + 持仓佣金 + 现金 − 已实现。五块钱必须能对上。

        旧版本用 fee=0 的持仓，断言 `cash + openCost - realized == capital`——
        那是个恒等式（cash 就是这么定义的），**永远为真**，
        恰好把"持仓 fee 没进 cash"这个真 bug 盖住了。
        现在持仓带 fee，等式必须把佣金算进去，fee 漏算/算重都会红。
        """
        b = {
            "params": PARAMS,
            "state": {
                "positions": [{"qty": 100, "entry": 10.0, "fee": 1.0},
                              {"qty": 50, "entry": 20.0, "fee": 1.0}],
                "ledger": [{"pnl": -500.0, "fee": 2.0}, {"pnl": 200.0, "fee": 2.0}],
            },
        }
        a = read_model._account(b)

        self.assertEqual(a["openCost"], 2000.0)
        self.assertEqual(a["openFee"], 2.0, "持仓佣金必须算进去")
        self.assertEqual(a["realized"], -300.0)
        self.assertEqual(a["cash"], 100000 - 2000 - 2 - 300)
        self.assertEqual(a["fees"], 6.0, "已平仓 4 元 + 持仓 2 元")
        # 含佣金才平衡；漏掉 openFee 时这里会差 2 元
        self.assertEqual(a["cash"] + a["openCost"] + a["openFee"] - a["realized"],
                         a["capital"])

    def test_account_empty(self):
        """账本为空时，四个数必须对得上。

        ⚠️ 用**临时账本**，不读生产 events.jsonl（2026-12-05 修）。
        原来直接读真实账本，等于假设"生产账本永远是空的"——
        真开了一笔仓之后这个测试就红了，而代码没错。
        测试不能依赖生产状态，否则它测的是"今天有没有交易"，不是"加法对不对"。
        """
        import tempfile
        from unittest import mock
        tmp = tempfile.mkdtemp()
        old = events.EVENTS_PATH
        events.EVENTS_PATH = os.path.join(tmp, "events.jsonl")
        open(events.EVENTS_PATH, "w").close()
        try:
            a = read_model.daily()["account"]
            self.assertEqual(a["openCost"], 0)
            self.assertEqual(a["realized"], 0)
            self.assertEqual(a["cash"], a["capital"])
        finally:
            events.EVENTS_PATH = old

    def test_g3_defaults_to_false(self):
        """没通过 G-3 就不能带灰条——横幅是"别拿它做决定"的最后一道闸。"""
        self.assertFalse(read_model.g3_passed())

    def test_scope_is_watchlist(self):
        d = self.d
        # 有持仓时 scope 会带 holdings（补扫持仓防静默卡死），这是对的。
        # 断言"含 watchlist"而不是写死等于 watchlist——账本有 open 事件时就该变。
        self.assertIn("watchlist", d["scope"].split("+"))
        # 只看 out_of_scope 这一条的 detail：清单外旧文件汇总成一条，不该逐只刷 stale。
        # 清单内真正落后的票产生 stale_data 是正常的，不在这条断言范围内。
        scope_text = " ".join((a["detail"] or "") for a in d["anomalies"]
                              if a["kind"] == "out_of_scope")
        self.assertNotIn("落后全市场", scope_text,
                         "清单外的旧文件不该刷成逐只 stale 异常")


class TestWatchlistTodayChange(unittest.TestCase):
    """信号池的「今日涨跌」必须是日线口径。

    `Fact.chg` 是"本根相对前一根"：日线行等于今日，
    30m 行只是最后 30 分钟的变化——表头写"今日"时不能拿它（2026-12-06 修）。
    """

    def test_chg_comes_from_daily_not_the_row_level(self):
        from types import SimpleNamespace
        from unittest import mock

        import read_model

        def fact(chg):
            return SimpleNamespace(close=10.0, chg=chg, blueUpper=11.0,
                                   blueLower=9.0, distBlueUpper=-9.0,
                                   position=0, asOf="2026-12-04T16:00:00-05:00")

        b = {
            "state": {"watchlist": [{"symbol": "US.X", "level": "30m",
                                     "cdDate": "2026-12-03", "days": 1}]},
            "decisions": [],
            "fact_index": {("US.X", "30m"): fact(0.65),
                           ("US.X", "daily"): fact(-3.66)},
            "resonance": {},
        }
        # spark 现在由 _card_by_level 从 ctx.facts 现算，不再有 _spark 可 mock。
        # 用 _FakeCtx 提供空事实表；这条用例只关心 chg / distBlueUpper 的口径。
        with mock.patch.object(read_model, "_concept_of", return_value=[]), \
                mock.patch.object(read_model, "resonance_levels", return_value=[]):
            rows = read_model._watchlist(_FakeCtx({}), b)

        self.assertEqual(rows[0]["chg"], -3.66)
        self.assertEqual(rows[0]["distBlueUpper"], -9.0,
                         "距参考沿仍取本行周期，别一起改成日线")


class TestSpark(unittest.TestCase):
    """卡片迷你走势：**固定最近 60 根，不按有没有 CD 分叉**。

    2026-12-09 用户定：信号池的折线不能例外，要和普通股票一样。

    原来按 CD 日起算，没 CD 才回退 60 根。后果是信号池里的票（必然有 CD）
    只有 1-2 个点，看起来像"只有一个点"，而普通股票有 60 个点。
    现在统一走固定窗口，CD 标记仍逐根画（_cd_mark），只是起点不跟 CD 走。
    """

    class Ctx(object):
        def __init__(self, rows):
            self.rows = rows

        def facts(self, level, symbol):
            return self.rows

    def _make_quote(self, symbol="US.X"):
        # quote 的最小形状：_card_by_level 只读 periods
        return {"symbol": symbol, "periods": {"30m": {"close": 99.0}}}

    def test_window_is_fixed_60_not_cd_date(self):
        """有 CD 的票和无 CD 的票，点数必须一样——这是"不例外"的核心判据。"""
        import read_model
        # 200 根，其中第 3 根有 CD（很靠近起点）
        rows = [{"asOf": "2026-12-%02dT10:00:00-05:00" % (1 + i // 2),
                 "close": float(i)} for i in range(200)]
        rows[2]["cdBuy"] = True

        got = read_model._card_by_level(self.Ctx(rows), self._make_quote())
        spark = got["30m"]["spark"]

        self.assertEqual(len(spark), 60,
                         "固定 60 根；从 CD 日起算的话这里会是 198")

    def test_no_cd_also_60(self):
        """没有 CD 的票也是 60 根，两条路径长度一致。"""
        import read_model
        rows = [{"asOf": "2026-12-%02dT10:00:00-05:00" % (1 + i // 2),
                 "close": float(i)} for i in range(200)]

        got = read_model._card_by_level(self.Ctx(rows), self._make_quote())
        self.assertEqual(len(got["30m"]["spark"]), 60)

    def test_cd_mark_still_drawn(self):
        """窗口固定了，但 CD 标记仍要逐根画出来。"""
        import read_model
        rows = [{"asOf": "2026-12-%02dT10:00:00-05:00" % (1 + i // 2),
                 "close": float(i)} for i in range(200)]
        # 最后一根打 CD，必然落在窗口内
        rows[-1]["cdBuy"] = True

        got = read_model._card_by_level(self.Ctx(rows), self._make_quote())
        marks = got["30m"]["sparkCd"]

        self.assertEqual(len(marks), 60)
        hits = [m for m in marks if m]
        self.assertEqual(len(hits), 1, "CD 标记不能被窗口裁掉")
        self.assertEqual(hits[0]["type"], "buy")

    def test_last_point_follows_quote_close(self):
        """末点跟实时价：卡片上的数字和线尾必须是同一个数。"""
        import read_model
        rows = [{"asOf": "2026-12-%02dT10:00:00-05:00" % (1 + i // 2),
                 "close": float(i)} for i in range(100)]

        got = read_model._card_by_level(self.Ctx(rows), self._make_quote())
        self.assertEqual(got["30m"]["spark"][-1], 99.0,
                         "末点取 quote 的 close（99.0），不是事实表最后一行")


class _FakeCtx(object):
    """只实现 read_model 要的几个入口：facts / quotes / window / name / concept。

    窗口口径照 data_ctx 的 5 日窗口实现，免得测试自己造出第二套语义。
    假 ctx 的 quotes 为空：价格全走 REST（真 ctx 的 with_quotes=False 语义）。
    """

    def __init__(self, rows_by_level, name="测试票", concepts=None):
        self._rows = rows_by_level
        self._name = name
        self._concepts = concepts or ["测试概念"]
        self.quotes = {}   # 假 ctx 没有实时快照，价格全走 REST

    def facts(self, level, symbol):
        return self._rows.get(level, [])

    def window(self, level, symbol):
        rows = self.facts(level, symbol)
        window = rows[-periods.bars_per_5_days(level):]
        buy = next((r for r in reversed(window) if r.get("cdBuy")), None)
        sell = next((r for r in reversed(window) if r.get("cdSell")), None)
        return buy, sell

    def window_hits(self, level, symbol):
        buy, sell = self.window(level, symbol)
        return buy is not None, sell is not None

    def symbol_name(self, level, symbol):
        return self._name

    def concept_of(self, symbol):
        return list(self._concepts)


def _quote_fixture():
    """一只只挂了日线、有数据的票 + 一份最小 build 结果。"""
    fact = SimpleNamespace(
        symbol="US.X", level="daily",
        asOf="2026-12-04T16:00:00-05:00",
        close=12.34, chg=1.23,
        blueUpper=13.0, blueLower=11.0,
        yellowUpper=14.0, yellowLower=10.0,
        position=1, distBlueUpper=-5.0,
    )
    rows = [
        {"asOf": "2026-12-02", "close": 11.5, "cdBuy": True, "cdSell": False},
        {"asOf": "2026-12-03", "close": 12.0, "cdBuy": False, "cdSell": False},
        {"asOf": "2026-12-04", "close": 12.34, "cdBuy": False, "cdSell": False},
    ]
    ctx = _FakeCtx({"daily": rows})
    b = {
        "fact_index": {("US.X", "daily"): fact},
        "state": {"watchlist": [{"symbol": "US.X", "level": "daily",
                                 "cdDate": "2026-12-02", "days": 2}]},
        "decisions": [],
        "resonance": {},
    }
    return ctx, b, fact


class TestQuoteIsSingleSource(unittest.TestCase):
    """brief 行 / 观察池行 / 概念成员行都必须是 quote 的投影。

    `quote()` 是摘要的唯一实体（read_model.py:443），三个入口只挑选和排序。
    这条测试把每个字段都钉在**事实值**上，而不只是钉"三者相等"——
    否则把 quote 里任一字段改成常量，三个投影仍然彼此相等，测试就抓不到。
    """

    # 概念成员行只允许存成员状态 + 卡片切片；行情摘要按 symbol 从 daily.brief 取。
    MEMBER_KEYS = {
        "symbol", "haveData", "inPool", "cdDate", "days",
        "cdBuyLevels", "cdSellLevels", "byLevel",
        "action", "reason", "reasonText", "canOpen",
    }
    QUOTE_KEYS = {
        "close", "chg", "chg20", "chg60", "distHigh", "pct250",
        "blueUpper", "blueLower", "yellowUpper", "yellowLower",
        "position", "distBlueUpper", "asOf", "periods", "name", "concepts",
    }

    def setUp(self):
        self.ctx, self.b, self.fact = _quote_fixture()

    def test_brief_and_watchlist_rows_use_quote_fields(self):
        expected = {
            "close": self.fact.close,
            "blueUpper": self.fact.blueUpper,
            "blueLower": self.fact.blueLower,
            "position": self.fact.position,
            "distBlueUpper": self.fact.distBlueUpper,
        }
        brief = read_model.brief(self.ctx, self.b, ["US.X"])[0]
        watch = read_model._watchlist(self.ctx, self.b)[0]
        for key, want in expected.items():
            self.assertEqual(brief[key], want, "brief 行的 %s 不是 quote 的值" % key)
            self.assertEqual(watch[key], want, "观察池行的 %s 不是 quote 的值" % key)

    def test_concept_member_row_references_brief_instead_of_copying_quote(self):
        """成员行只能带状态 + byLevel；quote 字段不许再逐行内嵌。"""
        member = read_model._build_concept_member_row(
            self.ctx, self.b, read_model.fact_view(self.ctx, self.b),
            {}, {}, "US.X", "daily")
        self.assertEqual(set(member), self.MEMBER_KEYS)
        self.assertEqual(self.QUOTE_KEYS.intersection(member), set(),
                         "概念成员行又内嵌了 quote 字段")
        # byLevel 仍是 quote.periods 的卡片投影（含 spark），数值原样。
        q = read_model.quote(read_model.fact_view(self.ctx, self.b), "US.X")
        self.assertEqual(set(member["byLevel"]), set(q["periods"]))
        for lv, cell in member["byLevel"].items():
            for key, want in q["periods"][lv].items():
                self.assertEqual(cell[key], want,
                                 "byLevel[%s].%s 不是 quote.periods 的原值" % (lv, key))

    def test_no_second_implementation_behind_quote(self):
        """quote 一挂，三个入口必须全挂；只挂一个说明还有另一份自己算的。"""
        boom = RuntimeError("quote 被绕过")
        with mock.patch.object(read_model, "quote", side_effect=boom):
            with self.assertRaises(RuntimeError):
                read_model.brief(self.ctx, self.b, ["US.X"])
            with self.assertRaises(RuntimeError):
                read_model._watchlist(self.ctx, self.b)
            with self.assertRaises(RuntimeError):
                read_model._build_concept_member_row(
                    self.ctx, self.b, read_model.fact_view(self.ctx, self.b),
                    {}, {}, "US.X", "daily")

    def test_card_slice_does_not_recompute(self):
        """byLevel 除 spark/sparkCd 外必须原样来自 quote.periods，不许二次计算。"""
        q = read_model.quote(read_model.fact_view(self.ctx, self.b), "US.X")
        cards = read_model._card_by_level(self.ctx, q)
        self.assertEqual(set(cards), set(q["periods"]))
        for lv, cell in cards.items():
            for key, want in q["periods"][lv].items():
                self.assertEqual(cell[key], want,
                                 "byLevel[%s].%s 不是 quote.periods 的原值" % (lv, key))
            self.assertIn("spark", cell)
            self.assertIn("sparkCd", cell)
            self.assertEqual(len(cell["spark"]), len(cell["sparkCd"]))

    def test_brief_row_has_no_spark(self):
        row = read_model.brief(self.ctx, self.b, ["US.X"])[0]
        self.assertNotIn("spark", row, "spark 只能出现在卡片切片里")
        self.assertNotIn("sparkCd", row, "sparkCd 只能出现在卡片切片里")


@unittest.skipUnless(l2_in.kline_exists("US.SPY", "daily"),
                     "本机没有 K 线数据")
class TestOneScreenOneRequest(unittest.TestCase):
    """一屏 = 一次请求 = 一个 ctx = 一次 build。

    概念页原来 `Promise.all` 两个请求，服务端把同一轮算两遍。
    现在 `overview(concept=…)` 必须只造一个 ctx、只 build 一次。
    """

    def test_overview_concept_uses_one_ctx_and_one_build(self):
        import data_ctx

        created = []

        class CountingCtx(data_ctx.RoundContext):
            def __init__(self, *a, **kw):
                super().__init__(*a, **kw)
                self.build_count = 0
                created.append(self)

            def build(self, levels=None):
                if self._build is None:
                    self.build_count += 1
                return super().build(levels)

        name = next(iter(concepts.load_raw()))
        with mock.patch.object(data_ctx, "RoundContext", CountingCtx):
            read_model.overview(concept=name)

        self.assertEqual(len(created), 1,
                         "一屏造了 %d 个 ctx" % len(created))
        self.assertEqual(created[0].build_count, 1,
                         "一屏 build 了 %d 次" % created[0].build_count)


@unittest.skipUnless(l2_in.kline_exists("US.SPY", "daily"),
                     "本机没有 K 线数据")
class TestBriefIsSingleOwner(unittest.TestCase):
    """`brief()` 是全部标的摘要的唯一 owner。

    把唯一来源打成异常，所有消费方都必须跟着失败——
    谁没失败，谁就藏了第二份列表实现。
    """

    def test_every_consumer_fails_when_brief_is_gone(self):
        name = next(iter(concepts.load_raw()))
        boom = RuntimeError("brief 被绕过")
        with mock.patch.object(read_model, "brief", side_effect=boom):
            for label, call in (
                    ("观察台", lambda: read_model.daily()),
                    ("个股详情", lambda: read_model.stock_page("US.SPY", ["daily"])),
                    ("概念详情", lambda: read_model.concept_detail(name))):
                with self.assertRaises(RuntimeError, msg="%s 没走 brief()" % label):
                    call()


class TestBriefSortByAboveCount(unittest.TestCase):
    """brief 按站上蓝梯的周期数降序；同数保持清单顺序。

    契约：返回行的顺序是读模型对外承诺的一部分。谁把排序键改回清单顺序，
    这个测试必须红——否则页面全乱但测试全绿。
    """

    class _FakeQuote(dict):
        def to_dict(self):
            return {"symbol": self["symbol"], "periods": self["periods"]}

    @classmethod
    def _quote(cls, sym, positions):
        return cls._FakeQuote(
            symbol=sym,
            periods={lv: {"position": p} for lv, p in positions.items()},
        )

    def test_sorted_by_above_count_desc_within_tie_keeps_watchlist_order(self):
        ctx = SimpleNamespace(watch_symbols=["US.A", "US.B", "US.C", "US.D"])
        # A/B 同为 2（并列，保持 A 在 B 前）；C 为 3；D 为 0。
        quotes = {
            "US.A": self._quote("US.A", {"daily": 2, "4h": 2}),
            "US.B": self._quote("US.B", {"daily": 2, "4h": 2}),
            "US.C": self._quote("US.C", {"daily": 2, "4h": 2, "30m": 2}),
            "US.D": self._quote("US.D", {"daily": 0}),
        }
        with mock.patch.object(read_model, "fact_view"), \
                mock.patch.object(read_model, "quote", side_effect=lambda v, s: quotes[s]):
            rows = read_model.brief(ctx, {})

        self.assertEqual([r["symbol"] for r in rows],
                         ["US.C", "US.A", "US.B", "US.D"])

    def test_missing_period_data_is_not_counted_as_above(self):
        """没有数据的周期（position 缺失/None）不计数，不假装站上。"""
        ctx = SimpleNamespace(watch_symbols=["US.A", "US.B"])
        quotes = {
            "US.A": self._quote("US.A", {"daily": 2, "4h": None}),
            "US.B": self._quote("US.B", {"daily": 2}),
        }
        with mock.patch.object(read_model, "fact_view"), \
                mock.patch.object(read_model, "quote", side_effect=lambda v, s: quotes[s]):
            rows = read_model.brief(ctx, {})

        self.assertEqual([r["symbol"] for r in rows], ["US.A", "US.B"],
                         "同为 1 个站上（None 不算），保持清单顺序")


@unittest.skipUnless(l2_in.kline_exists("US.SPY", "daily"),
                     "本机没有 K 线数据")
class TestConceptMembersUseDailyBrief(unittest.TestCase):
    """概念成员行只存状态 + byLevel，行情字段从 `daily.brief` 按 symbol 取。"""

    def test_rows_are_state_only_and_brief_is_the_single_source(self):
        name = next(iter(concepts.load_raw()))
        payload = read_model.overview(concept=name)
        detail = payload["concept"]

        self.assertNotIn("brief", detail, "概念详情又复制了一份成员行情")
        brief = payload["daily"].get("brief") or []
        self.assertTrue(brief, "概念页的 daily 必须带 brief（成员行靠它解析行情）")
        by_sym = {r["symbol"]: r for r in brief}

        for m in detail["members"]:
            self.assertEqual(set(m), TestQuoteIsSingleSource.MEMBER_KEYS)
            self.assertEqual(TestQuoteIsSingleSource.QUOTE_KEYS.intersection(m),
                             set(), "概念成员行又内嵌了 quote 字段")
            if m["haveData"]:
                self.assertIn(m["symbol"], by_sym,
                              "有数据的成员在 daily.brief 里找不到")


@unittest.skipUnless(l2_in.kline_exists("US.SPY", "daily"),
                     "本机没有 K 线数据")
class TestArchiveRowsAlignWithQuote(unittest.TestCase):
    """历史行与今日行同一套 quote 字段，不许手写第二套口径。"""

    def _archive_date(self):
        import timeutil
        dates = sorted(d for d in read_model.recent_dates(n=10)
                       if d < timeutil.today())
        if not dates:
            self.skipTest("最近交易日里没有可回看的日期")
        return dates[0]

    def test_archive_rows_carry_quote_fields(self):
        payload = read_model.daily(self._archive_date())
        self.assertTrue(payload["archived"])
        quote_keys = set(read_model.Quote.__dataclass_fields__)
        rows = payload["market"] + [r for r in payload["watchlist"]
                                    if r.get("close") is not None]
        self.assertTrue(rows, "归档页没有任何带行情的行")
        for row in rows:
            missing = quote_keys - set(row)
            self.assertEqual(missing, set(),
                             "归档行缺 quote 字段：%s" % sorted(missing))

    def test_archive_rows_go_through_quote(self):
        date = self._archive_date()
        with mock.patch.object(read_model, "quote",
                               side_effect=RuntimeError("quote 被绕过")):
            with self.assertRaises(RuntimeError):
                read_model.daily(date)


class TestScannerChanlun(unittest.TestCase):
    """筛选器接入缠论多周期（PLAN-32）：周期自选 + 双/三周期判据 + 缺快照不编值。"""

    class Ctx(object):
        def __init__(self, syms, snaps):
            self.watch_symbols = list(syms)
            self.rs = {"date": "2026-12-26", "universe": "测试",
                       "bySymbol": {s: {"full": {"symbol": s, "company_name": s},
                                        "rs": None} for s in syms}}
            self._snaps = snaps

        def facts(self, level, sym):
            return []

        def concept_of(self, sym):
            return []

        def chanlun_screen(self, level):
            return self._snaps.get(level, {})

    @staticmethod
    def _line(type_="down", mmds=None, bcs=None):
        return {"type": type_, "mmds": list(mmds or []), "bcs": list(bcs or [])}

    def _state(self, xd=None, bi=None, bis=None, has_xd=True, has_bi=True):
        return {"asOf": "2026-12-26", "bars": 10,
                "has_xd": has_xd, "has_bi": has_bi,
                "xd": xd, "bi": bi, "bis": list(bis or [])}

    def _snap(self, level, as_of, symbols):
        return {"level": level, "asOf": as_of, "symbols": symbols}

    def _ctx(self):
        high_ok = self._state(
            xd=self._line("down", ["3buy"]),
            bi=self._line("down", ["2buy"]),
            bis=[{"end_ts": 10, "mmds": ["1buy"]}])
        high_no = self._state(xd=self._line("down"), bi=self._line("down"))
        low_ok = self._state(
            xd=self._line("down"),
            bi=self._line("down", ["2buy"]),
            bis=[{"end_ts": 90, "mmds": ["1buy"]},
                 {"end_ts": 101, "mmds": ["2buy"]}])
        low_no = self._state(xd=self._line("down"), bi=self._line("down"),
                             bis=[])
        # 三周期用的高级别笔：任何背驰/买卖点都算 + 终点分型首 K 时间
        th_ok = self._state(
            xd=None, has_xd=False,
            bi={"type": "down", "mmds": [], "bcs": ["bi"],
                "end_fx_start_ts": 100},
            bis=[])
        th_no = self._state(xd=None, has_xd=False,
                            bi={"type": "down", "mmds": [], "bcs": [],
                                "end_fx_start_ts": 100},
                            bis=[])
        th_low = self._state(xd=None, has_xd=False, bi=self._line("down"),
                             bis=[{"end_ts": 50, "mmds": ["1buy"]},
                                  {"end_ts": 101, "mmds": ["2buy"]}])
        th_low_empty = self._state(xd=None, has_xd=False, bi=self._line("down"),
                                   bis=[])
        snaps = {
            "daily": self._snap("daily", "2026-12-25", {
                "US.A": high_ok, "US.B": high_no,
                "US.TA": th_ok, "US.TB": th_no,
            }),
            "2h": self._snap("2h", "2026-12-24", {
                "US.A": low_ok, "US.B": low_no,
                "US.TA": th_low, "US.TB": th_low,
            }),
            "30m": self._snap("30m", "2026-12-23", {
                "US.A": low_ok, "US.B": low_no,
                "US.TA": th_low_empty, "US.TB": th_low_empty,
            }),
        }
        return self.Ctx(["US.A", "US.B", "US.TA", "US.TB"], snaps)

    @staticmethod
    def _expr(camel):
        import scanner_expr as sx
        return sx.filters_to_expression({camel: True})

    def test_cl_pair_signals_always_present_pinned(self):
        # 置顶区不依赖用户选的 clLevels：空 clLevels 也返回全部周期对的买/卖命中
        p = read_model.scanner_payload(ctx=self._ctx())
        self.assertIn("clPairSignals", p)
        self.assertIn("buy", p["clPairSignals"])
        self.assertIn("sell", p["clPairSignals"])
        self.assertIn("pairs", p["clPairSignals"])
        self.assertEqual(p["clPairSignals"]["buy"], [
            {"symbol": "US.A", "high": "daily", "low": "2h"},
            {"symbol": "US.A", "high": "daily", "low": "30m"},
        ])
        self.assertEqual(p["clPairSignals"]["sell"], [])
        # 15 对（6 周期两两组合，全部扫）
        self.assertEqual(len(p["clPairSignals"]["pairs"]), 15)

    def test_cl_pair_signals_hit_without_user_selection(self):
        # 构造某个高→低对命中，确认不传 clLevels 也能出现在置顶区
        high = self._state(xd=self._line("down", ["3buy"]), bi=self._line("down"))
        low = self._state(xd=self._line("down"), bi=self._line("down", ["2buy"]))
        ctx = self.Ctx(["US.HIT"], {
            "weekly": self._snap("weekly", "2026-12-25", {"US.HIT": high}),
            "4h": self._snap("4h", "2026-12-24", {"US.HIT": low}),
        })
        p = read_model.scanner_payload(ctx=ctx)
        self.assertEqual(p["clPairSignals"]["buy"],
                         [{"symbol": "US.HIT", "high": "weekly", "low": "4h"}])
        self.assertEqual(p["clPairSignals"]["sell"], [])
        self.assertEqual(p["clPairSignals"]["asOf"], "2026-12-24")

    def test_fields_and_local_screens_registered(self):
        p = read_model.scanner_payload(ctx=self._ctx())
        self.assertEqual(p["clLevels"], [])
        for k in ("clXdBiBuy", "clXdBiSell", "clLow12Buy", "clLow12Sell"):
            self.assertIn(k, p["fields"], k)
            self.assertFalse(p["fields"][k]["available"], k)
            self.assertEqual(p["fields"][k]["source"], "chanlun")
        cl_screens = [s for s in p["localScreens"] if s.get("needsLevels")]
        self.assertEqual(sorted(s["id"] for s in cl_screens),
                         ["clLow12Buy", "clLow12Sell", "clXdBiBuy", "clXdBiSell"])
        self.assertEqual(sorted(s["needsLevels"] for s in cl_screens),
                         [2, 2, 3, 3])

    def test_pair_two_levels_filters_and_availability(self):
        p = read_model.scanner_payload(
            ctx=self._ctx(), expression=self._expr("clXdBiBuy"),
            cl_levels=["daily", "2h"])
        self.assertEqual(p["clLevels"], ["daily", "2h"])
        self.assertEqual(p["chanlunAsOf"], "2026-12-24")
        self.assertEqual([r["symbol"] for r in p["rows"]], ["US.A"])
        self.assertTrue(p["rows"][0]["cl_xd_bi_buy"])
        av = {k: p["fields"][k]["available"] for k in
              ("clXdBiBuy", "clXdBiSell", "clLow12Buy", "clLow12Sell")}
        self.assertEqual(av, {"clXdBiBuy": True, "clXdBiSell": True,
                              "clLow12Buy": False, "clLow12Sell": False})

    def test_pair_sell_field_uses_sell_directions(self):
        import scanner_expr as sx
        high = self._state(xd=self._line("up", ["2sell"]),
                           bi=self._line("up"))
        low = self._state(xd=self._line("up"), bi=self._line("up", ["3sell"]))
        ctx = self.Ctx(["US.S"], {
            "daily": self._snap("daily", "2026-12-25", {"US.S": high}),
            "2h": self._snap("2h", "2026-12-25", {"US.S": low}),
        })
        p = read_model.scanner_payload(
            ctx=ctx, expression=sx.filters_to_expression({"clXdBiSell": True}),
            cl_levels=["daily", "2h"])
        self.assertEqual([r["symbol"] for r in p["rows"]], ["US.S"])
        self.assertTrue(p["rows"][0]["cl_xd_bi_sell"])
        self.assertFalse(p["rows"][0]["cl_xd_bi_buy"])

    def test_triple_three_levels_filters(self):
        p = read_model.scanner_payload(
            ctx=self._ctx(), expression=self._expr("clLow12Buy"),
            cl_levels=["daily", "2h", "30m"])
        self.assertEqual([r["symbol"] for r in p["rows"]], ["US.TA"])
        self.assertTrue(p["rows"][0]["cl_low12_buy"])
        self.assertEqual(p["chanlunAsOf"], "2026-12-23")
        av = {k: p["fields"][k]["available"] for k in
              ("clXdBiBuy", "clXdBiSell", "clLow12Buy", "clLow12Sell")}
        self.assertEqual(av, {"clXdBiBuy": False, "clXdBiSell": False,
                              "clLow12Buy": True, "clLow12Sell": True})

    def test_wrong_period_count_gives_unavailable_and_none(self):
        p = read_model.scanner_payload(ctx=self._ctx(),
                                       cl_levels=["daily", "2h", "30m"])
        self.assertTrue(p["fields"]["clLow12Buy"]["available"])
        self.assertFalse(p["fields"]["clXdBiBuy"]["available"])
        p2 = read_model.scanner_payload(ctx=self._ctx(),
                                        cl_levels=["daily", "2h"])
        self.assertTrue(all(r["cl_low12_buy"] is None for r in p2["rows"]))
        self.assertTrue(all(r["cl_xd_bi_buy"] is not None for r in p2["rows"]))

    def test_missing_snapshot_unavailable_not_crash(self):
        ctx = self.Ctx(["US.A", "US.B"], {})
        p = read_model.scanner_payload(
            ctx=ctx, expression=self._expr("clXdBiBuy"),
            cl_levels=["daily", "2h"])
        self.assertEqual(p["total"], 0)
        self.assertFalse(p["fields"]["clXdBiBuy"]["available"])
        self.assertIsNone(p["chanlunAsOf"])

    def test_invalid_and_empty_levels(self):
        ctx = self._ctx()
        with self.assertRaises(ValueError):
            read_model.scanner_payload(ctx=ctx, cl_levels=["bogus", "daily"])
        with self.assertRaises(ValueError):
            read_model.scanner_payload(ctx=ctx, cl_levels=["daily", "daily"])
        p = read_model.scanner_payload(ctx=ctx, cl_levels=[])
        self.assertEqual(p["clLevels"], [])
        self.assertFalse(p["fields"]["clXdBiBuy"]["available"])

    def test_data_ctx_snapshot_missing_and_corrupt(self):
        import data_ctx
        import chanlun_screen
        with tempfile.TemporaryDirectory() as tmp:
            missing = os.path.join(tmp, "missing.json")
            with mock.patch.object(chanlun_screen, "chanlun_screen_path",
                                   return_value=missing):
                self.assertEqual(data_ctx.RoundContext().chanlun_screen("daily"), {})
            bad = os.path.join(tmp, "bad.json")
            with open(bad, "w", encoding="utf-8") as f:
                f.write("{not json")
            with mock.patch.object(chanlun_screen, "chanlun_screen_path",
                                   return_value=bad):
                with self.assertRaises(json.JSONDecodeError):
                    data_ctx.RoundContext().chanlun_screen("daily")


if __name__ == "__main__":
    unittest.main()
