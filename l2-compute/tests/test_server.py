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

_TEST_SCANNER_CONFIG = None


def _scanner_cfg():
    """测试用筛选器配置快照（只读真实配置文件一次，不落盘）。"""
    global _TEST_SCANNER_CONFIG
    if _TEST_SCANNER_CONFIG is None:
        import scanner_expr
        import settings
        _TEST_SCANNER_CONFIG = {
            "fields": scanner_expr.load_fields(),
            "presets": settings.config_json(
                "scanner_presets.json", "筛选器预设").get("presets") or [],
            "labels": settings.config_json(
                "scanner_labels.json", "筛选器展示文案"),
        }
    return _TEST_SCANNER_CONFIG


class TestScanScope(unittest.TestCase):
    """Watchlist 是页面与扫描标的的唯一来源。"""

    def test_stock_page_scope_uses_only_watchlist(self):
        ctx = _empty_ctx({("daily", "US.OTHER"): [{"close": 1}]})
        ctx.watch_symbols = ["US.OWN"]
        ctx.fact_symbols.return_value = {"US.OTHER"}
        self.assertEqual(read_model.terminal_scope(ctx), ["US.OWN"])
        with self.assertRaises(KeyError):
            read_model.stock_page("US.OTHER", ["daily"], ctx=ctx)

    def test_snapshot_refreshes_when_watchlist_changes_without_fact_writes(self):
        ctx = mock.Mock()
        ctx.watch_symbols = ["US.A", "US.B"]
        ctx.chanlun_screen.return_value = {"symbols": {"US.A": {}}}
        skipped = {"full": [], "incr": [], "skip": [], "gap": {}, "written": 0}
        with mock.patch.object(executor.settings, "want_levels", return_value=["daily"]), \
                mock.patch.object(executor.scan, "fill", return_value=skipped), \
                mock.patch.object(executor, "_refresh_chanlun_screen") as refresh:
            executor.fill_facts(ctx)
        refresh.assert_called_once_with("daily", ctx.watch_symbols, ctx)

    def test_holding_outside_watchlist_does_not_expand_scan(self):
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
                mock.patch.object(data_ctx.RoundContext, "latest_facts",
                                  new=fake_latest), \
                mock.patch.object(executor.concepts, "all_members",
                                  return_value=["US.X"]), \
                mock.patch.object(executor.settings, "load_params",
                                  return_value=(PARAMS, "t")), \
                mock.patch.object(executor.concepts, "symbol_index", return_value={}):
            b = executor.build("daily")

        self.assertNotIn("US.GONE", seen["symbols"])
        self.assertIn("US.X", seen["symbols"])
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
        for k in ("date", "asOf", "market", "anomalies",
                  "brief", "positions", "ledger",
                  "g3Passed", "eventsCount", "scope"):
            self.assertIn(k, d)
        self.assertEqual(len(d["market"]), 4)
        for m in d["market"]:
            self.assertTrue(
                m["source"].startswith("l2-compute/output/facts/"),
                m["source"])

    def test_series_arrays_are_aligned(self):
        """四条梯子必须与 bars 等长；指标数据统一挂 indicators 下（PLAN-31 4.3）。"""
        s = read_model.stock("US.SPY")
        n = len(s["bars"])
        ladder = s["indicators"]["ladder"]
        for k in ("blueUpper", "blueLower", "yellowUpper", "yellowLower"):
            self.assertEqual(len(ladder[k]), n, k)
        macd = s["indicators"]["macd"]
        for k in ("dif", "dea", "hist"):
            self.assertEqual(len(macd[k]), n, k)
        self.assertEqual(s["lastBarAt"], s["bars"][-1]["ts"])
        cl = s["indicators"]["chanlun"]
        self.assertIn("bis", cl, "默认口径下至少要出笔；算不出必须是 error 而不是空 dict")
        for k in ("bis", "xds", "zsds", "bi_zss", "xd_zss", "bcs", "mmds"):
            self.assertIn(k, cl, k)
        self.assertEqual(len(cl["ema50"]), n, "ema50 与 bars 等长（前端按 bar 下标画线）")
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

        契约是「事实表空 + 标的在」= not_ingested。
        """
        from unittest import mock
        sym = "US.TEST"
        ctx = _empty_ctx({})
        ctx.watch_symbols = [sym]
        # 打数据源：这份 ctx 没有这个周期的事实表，没有原始 K 线兜底可走。
        with mock.patch.object(read_model, "_ctx", return_value=ctx):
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
        self.assertEqual(d["scope"], "watchlist")
        # 只看 out_of_scope 这一条的 detail：清单外旧文件汇总成一条，不该逐只刷 stale。
        # 清单内真正落后的票产生 stale_data 是正常的，不在这条断言范围内。
        scope_text = " ".join((a["detail"] or "") for a in d["anomalies"]
                              if a["kind"] == "out_of_scope")
        self.assertNotIn("落后全市场", scope_text,
                         "清单外的旧文件不该刷成逐只 stale 异常")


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


class _QuoteContext:
    quotes = {}
    rs = None

    @property
    def scanner_config(self):
        return _scanner_cfg()

    def fact_index_by_symbol(self, index):
        return _bucket(index)

    def symbol_name(self, level, symbol):
        return symbol

    def window_hits(self, level, symbol):
        return False, False

    def rs_of(self, symbol):
        return (((self.rs or {}).get("bySymbol") or {}).get(symbol) or {}).get("rs")


class _FakeCtx(_QuoteContext):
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

    def bars(self, level, symbol):
        return [], None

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

    def fact_index_by_symbol(self, index):
        return _bucket(index)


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
        {"asOf": "2026-12-02", "close": 11.5, "chg": 0.5, "cdBuy": True, "cdSell": False},
        {"asOf": "2026-12-03", "close": 12.0, "chg": 0.4, "cdBuy": False, "cdSell": False},
        {"asOf": "2026-12-04", "close": 12.34, "chg": 1.23, "cdBuy": False, "cdSell": False},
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

    def test_brief_uses_quote_fields(self):
        expected = {
            "close": self.fact.close,
            "blueUpper": self.fact.blueUpper,
            "blueLower": self.fact.blueLower,
            "position": self.fact.position,
            "distBlueUpper": self.fact.distBlueUpper,
        }
        brief = read_model.brief(self.ctx, self.b, ["US.X"])[0]
        for key, want in expected.items():
            self.assertEqual(brief[key], want, "brief 行的 %s 不是 quote 的值" % key)

    def test_latest_daily_price_and_rs_have_one_owner(self):
        self.ctx.rs = {"date": "2026-12-03", "bySymbol": {"US.X": {"rs": 81}}}
        view = read_model.fact_view(self.ctx, self.b)
        summary = read_model.fact_view(self.ctx, {"fact_index": {}})
        q = read_model.quote(view, "US.X")
        row = read_model._terminal_row(summary, "US.X")
        scanner = read_model.scanner_row(self.ctx, "US.X", {}, view=summary)
        self.assertEqual((q.close, q.chg, q.rs), (row["price"], row["change"], row["rs"]))
        self.assertEqual((q.restClose, q.restChg, q.rs),
                         (scanner["current_price"], scanner["price_change_1d"], scanner["rs"]))
        self.assertEqual(scanner["close"], q.restClose)
        self.assertEqual(q.priceAsOf, self.fact.asOf)
        self.assertEqual((q.position, q.distBlueUpper),
                         (self.fact.position, self.fact.distBlueUpper))

    def test_snapshot_changes_display_without_changing_scanner_price(self):
        self.ctx.quotes = {"US.X": {"price": 18, "chgPct": 2, "asOf": "live"}}
        view = read_model.fact_view(self.ctx, self.b)
        q = read_model.quote(view, "US.X")
        scanner = read_model.scanner_row(self.ctx, "US.X", {}, view=view)
        self.assertEqual((q.close, q.priceAsOf), (18, "live"))
        self.assertEqual(scanner["current_price"], 12.34)

    def test_recent_cd_is_distinct_from_the_last_bar_event(self):
        q = read_model.quote(read_model.fact_view(self.ctx, self.b), "US.X")
        self.assertTrue(q.periods["daily"]["cdBuyRecent"])
        self.assertFalse(self.ctx.facts("daily", "US.X")[-1]["cdBuy"])
        self.assertNotIn("cdBuy", q.periods["daily"])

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
        """一屏只造一个 ctx、只 build 一次；用最小内存 ctx 计数，不读真实盘。"""
        import data_ctx

        created = []
        base = _empty_ctx()

        def make_ctx(*a, **kw):
            c = mock.MagicMock(wraps=base)
            c.build_count = 0
            c._built = None
            def build(*_a, **_kw):
                if c._built is None:   # 与真 RoundContext.build 同语义：缓存命中不重算
                    c.build_count += 1
                    c._built = base.build.return_value
                return c._built
            c.build.side_effect = build
            created.append(c)
            return c

        name = next(iter(concepts.load_raw()))
        with mock.patch.object(data_ctx, "RoundContext", make_ctx):
            read_model.overview(concept=name)

        self.assertEqual(len(created), 1,
                         "一屏造了 %d 个 ctx" % len(created))
        self.assertEqual(created[0].build_count, 1,
                         "一屏 build 了 %d 次" % created[0].build_count)


def _bucket(index):
    """{(sym, lv): Fact} → {sym: {lv: Fact}}，与 data_ctx.fact_index_by_symbol 同形。"""
    out = {}
    for (sym, lv), f in index.items():
        out.setdefault(sym, {})[lv] = f
    return out


def _empty_ctx(rows=None):
    """最小内存 ctx：只喂契约需要的空数据，不读真实事实表/清单。"""
    c = mock.MagicMock()
    c.events = []
    c.cd_breadth = []
    c.watch_symbols = list(dict.fromkeys(sym for _, sym in rows)) if rows is not None else ["US.SPY"]
    c.fact_levels = {}
    c.quotes = {}
    c.rs = None
    c.market_health = None
    c.chanlun_config = {}
    c.scanner_config = _scanner_cfg()
    default_row = {"asOf": "2026-12-04T16:00:00-05:00", "open": 100.0,
                   "high": 102.0, "low": 99.0, "close": 101.0, "chg": 1.0}
    def _facts(lv, sym):
        got = (rows or {}).get((lv, sym))
        if got is not None:
            return got
        if rows is None and lv == "daily" and sym == "US.SPY":
            return [default_row]
        return []
    c.facts.side_effect = _facts
    c.fact_index_by_symbol.side_effect = lambda index: _bucket(index)
    c.window_hits.return_value = (False, False)
    c.window.return_value = (None, None)
    c.by_subconcept.return_value = []
    c.rs_of.return_value = None
    c.concept_of.return_value = None
    c.chanlun_screen.return_value = {}
    c.symbol_name.return_value = "测试"
    c.members.return_value = ["US.SPY"]
    c.fact_levels = {}
    c.volumes.return_value = {}
    c.bars.return_value = ([], None)
    c.latest_facts.return_value = ({}, {})
    c.build.return_value = {
        "today": "2026-12-04", "as_of": "2026-12-04T16:00:00-05:00",
        "observed_at": "2026-12-04T16:00:00-05:00",
        "version": "test", "runId": "run-test", "scope": "watchlist",
        "state": {"watchlist": [], "positions": [], "ledger": []},
        "decisions": [], "fact_index": {}, "fresh_cd": [],
        "gaps": {}, "anomalies": [],
        "params": {"capital": 100000.0, "positionSize": 10000.0},
        "resonance": {},
    }
    return c


class TestBriefIsSingleOwner(unittest.TestCase):
    """`brief()` 是全部标的摘要的唯一 owner。

    把唯一来源打成异常，所有消费方都必须跟着失败——
    谁没失败，谁就藏了第二份列表实现。
    """

    def test_every_consumer_fails_when_brief_is_gone(self):
        name = next(iter(concepts.load_raw()))
        boom = RuntimeError("brief 被绕过")
        with mock.patch.object(read_model, "_ctx", return_value=_empty_ctx()), \
                mock.patch.object(read_model, "brief", side_effect=boom):
            for label, call in (
                    ("观察台", lambda: read_model.daily()),
                    ("概念详情", lambda: read_model.concept_detail(name))):
                with self.assertRaises(RuntimeError, msg="%s 没走 brief()" % label):
                    call()


class TestStockPageFactsCard(unittest.TestCase):
    """factsCard 按需：默认打开个股页不算，带 with_facts_card 才挂齐 6 块。"""

    def _ctx_with_row(self):
        row = {"asOf": "2026-12-04T16:00:00-05:00", "open": 100.0,
               "high": 102.0, "low": 99.0, "close": 101.0, "chg": 1.0,
               "blueUpper": 105.0, "blueLower": 95.0,
               "yellowUpper": 108.0, "yellowLower": 92.0}
        return _empty_ctx({("daily", "US.SPY"): [row]})

    def test_default_skips_facts_card(self):
        """默认 stock_page 不触发 facts_card（逐根回放 ~3~7 s 不能挂在打开页上）。"""
        ctx = self._ctx_with_row()
        with mock.patch.object(read_model.chanlun_screen, "facts_card") as fc:
            page = read_model.stock_page("US.SPY", ["daily"], ctx=ctx)
        self.assertIsNone(page.get("factsCard"))
        fc.assert_not_called()

    def test_stock_page_only_computes_requested_data(self):
        """引擎每周期只跑一次：MACD 副图恒带（与结构同一次计算），结构只在 with_chanlun 时带回。"""
        ctx = self._ctx_with_row()
        macd = {"dif": [0.1], "dea": [0.0], "hist": [0.2]}
        with mock.patch.object(read_model.chanlun, "compute_with_zs",
                               return_value=({"bis": []}, None, macd)) as compute, \
                mock.patch.object(read_model, "brief") as brief, \
                mock.patch.object(read_model.chanlun_screen, "facts_card",
                                  return_value={}) as card:
            page = read_model.stock_page("US.SPY", ["daily"], ctx=ctx)
            compute.assert_called_once()
            brief.assert_not_called()
            self.assertNotIn("brief", page)
            ind = page["series"]["daily"]["indicators"]
            self.assertEqual(ind["macd"], macd)
            self.assertNotIn("chanlun", ind)
            self.assertNotIn("zsDetail", page["series"]["daily"])
            compute.reset_mock()
            page = read_model.stock_page("US.SPY", ["daily"], ctx=ctx, with_chanlun=True)
            compute.assert_called_once()
            self.assertIn("chanlun", page["series"]["daily"]["indicators"])
            compute.reset_mock()
            read_model.stock_page("US.SPY", ["daily"], ctx=ctx, with_facts_card=True)
            compute.assert_called_once()
            card.assert_called_once()

    def test_with_facts_card_has_six_blocks(self):
        """with_facts_card=True 才把 facts_card 的 6 块挂到 factsCard。
        facts_card 本身的 6 块内容由 test_chanlun_screen.py 钉，这里只验挂接。
        """
        ctx = self._ctx_with_row()
        six = {"anchor_price_map": {}, "cross_tf_equalities": {},
               "meta": {"symbol": "US.SPY", "source": "facts"},
               "recent_events_diff": {"daily": {}},
               "rs": None, "timeframe_state": {"daily": {}}}
        with mock.patch.object(read_model.chanlun_screen, "facts_card",
                               return_value=six) as fc:
            page = read_model.stock_page("US.SPY", ["daily"], ctx=ctx,
                                         with_facts_card=True)
        self.assertEqual(page.get("factsCard"), six)
        fc.assert_called_once()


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

    def test_brief_preserves_scope_order_without_ladder_sort(self):
        ctx = SimpleNamespace(watch_symbols=["US.A", "US.B", "US.C", "US.D"])
        # 周期梯子位置不同，列表仍保持传入范围顺序。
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
                         ["US.A", "US.B", "US.C", "US.D"])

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
class TestArchiveRowsAlignWithQuote(unittest.TestCase):
    """历史行与今日行同一套 quote 字段，不许手写第二套口径。"""

    def _archive_date(self):
        import timeutil
        dates = sorted(d for d in read_model.recent_dates(n=10)
                       if d < timeutil.today())
        if not dates:
            self.skipTest("最近交易日里没有可回看的日期")
        return dates[0]

    def test_archive_rows_go_through_quote(self):
        date = self._archive_date()
        with mock.patch.object(read_model, "quote",
                               side_effect=RuntimeError("quote 被绕过")):
            with self.assertRaises(RuntimeError):
                read_model.daily(date)


class TestScannerChanlun(unittest.TestCase):
    def test_close_extremes_have_signed_distance(self):
        import indicators
        facts = [{"close": 10, "high": 30, "low": 5},
                 {"close": 20, "high": 40, "low": 6},
                 {"close": 15, "high": 35, "low": 7}]
        self.assertEqual(indicators.price_metric(facts, ("high_distance", 3)), -25)
        self.assertEqual(indicators.price_metric(facts, ("low_distance", 3)), 50)

    def test_local_metric_reads_stored_fact_field(self):
        """逐 Bar 指标归位 Fact：读模型只取存储字段，不再用收盘价现算。"""
        ctx = self._ctx()
        facts = [{"asOf": str(i), "open": 10 + i, "high": 12 + i,
                  "low": 9 + i, "close": 11 + i, "perf_week": 33.3}
                 for i in range(1, 8)]
        ctx.facts = lambda lv, sym: facts if sym == "US.A" else []
        ctx.bars = lambda lv, sym: ([{"ts": "7", "close": 18}] if sym == "US.A" else [], None)
        result = read_model.scanner_payload(ctx=ctx)
        self.assertTrue(result["fields"]["perfWeek"]["available"])
        row = next(r for r in result["rows"] if r["symbol"] == "US.A")
        self.assertAlmostEqual(row["perf_week"], 33.3)
        self.assertEqual(row["fieldSources"]["perf_week"]["source"], "local")

    def test_listing_fields_use_source_identity_and_mode(self):
        import scanner_expr as sx
        ctx = self._ctx()
        row = read_model.scanner_row(ctx, "US.A", {
            "company_name": "Example Inc", "scan_mode": "listing_only", "volume": 100})
        self.assertEqual(sx.row_value(row, "listing_search"), "US.A Example Inc")
        self.assertEqual(sx.row_value(row, "listing_aware_volume"), float("inf"))

    """筛选器接入缠论（PLAN-32）：双/三周期置顶常驻 + 单周期自选胶囊 + 缺快照不编值。"""

    def test_buy_points_preserve_level_type_and_missing(self):
        import chanlun_screen as cl

        snaps = {
            "2h": {"symbols": {}},
            "30m": {"symbols": {
                "US.A": self._state(bi=self._line("down", ["2buy", "l3buy"])),
                "US.B": self._state(bi=self._line("down", bcs=["pz"])),
            }},
            "daily": {"symbols": {"US.A": self._state(has_bi=False)}},
        }
        points = cl.buy_points_by_level(snaps, ["US.A", "US.B"])
        by_level = lambda sym: {p["level"]: p["types"] for p in points[sym]}
        self.assertEqual(by_level("US.A"), {"2h": None, "daily": [], "30m": ["2buy", "l3buy"]})
        self.assertEqual(by_level("US.B"), {"2h": None, "daily": None, "30m": []})

    def test_scanner_uses_local_facts_without_external_fallback(self):
        class Context(_QuoteContext):
            rs = {"date": "2026-12-23"}

            def bars(self, level, symbol):
                return ([{"ts": level, "close": 10 / 1.01},
                         {"ts": level, "close": 10}] if symbol == "US.A" else [], None)

            def facts(self, level, symbol):
                if symbol == "US.A":
                    return [{"asOf": level, "close": 10 if level == "daily" else 20,
                             "chg": 1 if level == "daily" else 2}]
                return []

            def concept_of(self, symbol):
                return []

        ctx = Context()
        full = {"current_price": 9, "price_change_1d": -1}
        local = read_model.scanner_row(ctx, "US.A", full, level="30m")
        self.assertEqual((local["current_price"], local["price_change_1d"], local["close"]),
                         (10, 1, 20))
        self.assertEqual(local["fieldSources"]["current_price"],
                         {"source": "local", "asOf": "daily"})
        external = read_model.scanner_row(ctx, "US.B", full, level="30m")
        self.assertEqual((external["current_price"], external["price_change_1d"]), (None, None))
        self.assertEqual(external["fieldSources"]["price_change_1d"],
                         {"source": None, "asOf": None})

    def test_week_return_uses_daily_fact_field(self):
        class Context(_QuoteContext):
            rs = {"date": "2026-12-23"}

            def bars(self, level, symbol):
                return ([{"ts": "15"}] if symbol == "US.A" and level == "daily" else [], None)

            def facts(self, level, symbol):
                if symbol == "US.A" and level == "daily":
                    return [{"close": 15, "asOf": "15", "perf_week": 55}]
                return []

            def concept_of(self, symbol):
                return []

        row = read_model.scanner_row(Context(), "US.A", {"perf_week": 7}, level="30m")
        self.assertAlmostEqual(row["perf_week"], 55)
        self.assertEqual(row["fieldSources"]["perf_week"]["source"], "local")

    class Ctx(_QuoteContext):
        def __init__(self, syms, snaps):
            self.watch_symbols = list(syms)
            self.rs = {"date": "2026-12-26", "universe": "测试",
                       "bySymbol": {s: {"full": {"symbol": s, "company_name": s},
                                        "rs": None} for s in syms}}
            self._snaps = snaps

        def facts(self, level, sym):
            return []

        def bars(self, level, sym):
            return ([{"ts": "2026-12-26"}], None)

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

    def test_signal_fields_registered(self):
        p = read_model.scanner_payload(ctx=self._ctx())
        for k in ("clSingleBuy", "clSingleSell"):
            self.assertIn(k, p["fields"], k)
            self.assertTrue(p["fields"][k]["available"], k)
            self.assertEqual(p["fields"][k]["source"], "derived")
    def test_single_buy_capsule_filters_by_selected_level(self):
        p = read_model.scanner_payload(
            ctx=self._ctx(), expression=self._expr("clSingleBuy"), level="daily")
        self.assertEqual([r["symbol"] for r in p["rows"]], ["US.A"])
        self.assertTrue(p["rows"][0]["cl_single_buy"])
        self.assertFalse(p["rows"][0]["cl_single_sell"])

    def test_single_sell_capsule_uses_sell_directions(self):
        import scanner_expr as sx
        st = self._state(xd=self._line("up"), bi=self._line("up", ["3sell"]))
        ctx = self.Ctx(["US.S"], {
            "daily": self._snap("daily", "2026-12-25", {"US.S": st}),
        })
        p = read_model.scanner_payload(
            ctx=ctx, expression=sx.filters_to_expression({"clSingleSell": True}),
            level="daily")
        self.assertEqual([r["symbol"] for r in p["rows"]], ["US.S"])
        self.assertTrue(p["rows"][0]["cl_single_sell"])
        self.assertFalse(p["rows"][0]["cl_single_buy"])

    def test_missing_single_snapshot_gives_none_not_crash(self):
        ctx = self.Ctx(["US.A", "US.B"], {})
        p = read_model.scanner_payload(ctx=ctx, level="daily")
        self.assertTrue(all(r["cl_single_buy"] is None for r in p["rows"]))
        self.assertTrue(all(r["cl_single_sell"] is None for r in p["rows"]))
        for col in ("cl_close_zone", "cl_pos_in_zs_pct", "cl_dist_zg_atr",
                    "cl_zs_qualified", "cl_sell_recent5", "cl_buy_recent3"):
            self.assertTrue(all(r[col] is None for r in p["rows"]), col)

    def test_chanlun_position_fields_read_from_snapshot(self):
        st = self._state(xd=self._line("down"), bi=self._line("down"))
        st.update({"close_zone": {"enum": "above_zg", "pos_in_zs_pct": None,
                                  "dist_to_zg_pct": 1.6},
                   "dist_zg_atr": 0.8, "zs_qualified": True,
                   "sell_recent5": False, "buy_recent3": True})
        ctx = self.Ctx(["US.A"], {
            "daily": self._snap("daily", "2026-12-31", {"US.A": st})})
        p = read_model.scanner_payload(ctx=ctx, level="daily")
        row = p["rows"][0]
        self.assertEqual(row["cl_close_zone"], "above_zg")
        self.assertEqual(row["cl_dist_zg_atr"], 0.8)
        self.assertTrue(row["cl_zs_qualified"])
        self.assertFalse(row["cl_sell_recent5"])
        self.assertTrue(row["cl_buy_recent3"])
        # 旧快照（只有买卖点键、没有位置键）→ None，不崩、不猜
        old = self._state(xd=self._line("down"), bi=self._line("down"))
        ctx = self.Ctx(["US.A"], {
            "daily": self._snap("daily", "2026-12-31", {"US.A": old})})
        row = read_model.scanner_payload(ctx=ctx, level="daily")["rows"][0]
        self.assertIsNone(row["cl_close_zone"])
        self.assertIsNone(row["cl_dist_zg_atr"])

    def test_local_preset_pullback_zg_filters_leveled_fields(self):
        class Ctx(self.Ctx):
            def __init__(self, syms, snaps):
                super().__init__(syms, snaps)
                self.rs = {"date": "2026-12-31", "universe": "测试",
                           "bySymbol": {s: {"full": {"symbol": s, "rs_rating": 90},
                                            "rs": 90} for s in syms}}

            def facts(self, level, symbol):
                if level == "daily":
                    return [{"asOf": "2026-12-31", "close": 10,
                             "week_52_high_distance": -10}]
                return []

        hit = self._state(xd=self._line("down"), bi=self._line("down"))
        hit.update({"close_zone": {"enum": "above_zg", "pos_in_zs_pct": None,
                                   "dist_to_zg_pct": 1.2},
                    "dist_zg_atr": 0.6, "zs_qualified": True,
                    "sell_recent5": False, "buy_recent3": False})
        hit_near = dict(hit, dist_zg_atr=0.3)
        miss = dict(hit, dist_zg_atr=1.5)
        ctx = Ctx(["US.H", "US.N", "US.M"], {
            "daily": self._snap("daily", "2026-12-31",
                                {"US.H": hit, "US.N": hit_near, "US.M": miss})})
        p = read_model.scanner_payload(ctx=ctx, preset_id="cl_pullback_zg",
                                       level="daily")
        # 预设 sort_order=asc 生效（未显式传 sort_order 时按预设排）
        self.assertEqual([r["symbol"] for r in p["rows"]], ["US.N", "US.H"])
        for key in ("clCloseZone", "clPosInZs", "clDistZgAtr",
                    "clZsQualified", "clSellRecent5", "clBuyRecent3"):
            self.assertIn(key, p["fields"], key)

    def test_scanner_meta_only_omits_rows_and_available(self):
        p = read_model.scanner_payload(ctx=self._ctx(), meta_only=True)
        for key in ("rows", "total", "evaluable", "localAsOf"):
            self.assertNotIn(key, p)
        self.assertNotIn("available", p["fields"]["clSingleBuy"])
        for key in ("labels", "presets", "presetExpressions", "fields",
                    "filterFields", "columnFields"):
            self.assertIn(key, p)

    def test_stocks_list_projects_extra_by_display_columns(self):
        base = {"rows": [{"symbol": "US.A", "name": "A", "price": 1}],
                "levels": ["daily"], "levelLabels": {}, "buyPointLabels": {},
                "refreshedAt": "2026-12-31"}
        scan = {
            "rows": [{"symbol": "US.A", "concept": ["AI"],
                      "perf_week": 5, "perf_month": 7,
                      "fieldSources": {
                          "perf_week": {"source": "local", "asOf": "2026-12-30"},
                          "perf_month": {"source": "local", "asOf": "2026-12-30"}}}],
            "fields": {}, "filterFields": [], "columnFields": [], "evaluable": 1,
        }
        kctx = SimpleNamespace(scanner_config=_scanner_cfg())
        with mock.patch.object(read_model, "terminal_page", return_value=base), \
                mock.patch.object(read_model, "scanner_payload", return_value=scan):
            out = read_model.stocks_list(columns=["perf_week"], ctx=kctx)
            empty = read_model.stocks_list(ctx=kctx)
            with_concept = read_model.stocks_list(columns=["concept"], ctx=kctx)
        self.assertEqual(out["rows"][0]["extra"], {
            "perf_week": 5,
            "fieldSources": {"perf_week": {"source": "local", "asOf": "2026-12-30"}},
        })
        self.assertEqual(empty["rows"][0]["extra"], {})
        self.assertEqual(with_concept["rows"][0]["extra"], {"concept": ["AI"]})
        self.assertNotIn("filterFields", out["scanner"])
        self.assertNotIn("columnFields", out["scanner"])

    def test_data_ctx_snapshot_missing_and_corrupt(self):
        import data_ctx
        import chanlun_screen
        with tempfile.TemporaryDirectory() as tmp:
            missing = os.path.join(tmp, "missing.json")
            with mock.patch.object(l2_out, "chanlun_screen_path",
                                   return_value=missing):
                self.assertEqual(data_ctx.RoundContext().chanlun_screen("daily"), {})
            bad = os.path.join(tmp, "bad.json")
            with open(bad, "w", encoding="utf-8") as f:
                f.write("{not json")
            with mock.patch.object(l2_out, "chanlun_screen_path",
                                   return_value=bad):
                with self.assertRaises(json.JSONDecodeError):
                    data_ctx.RoundContext().chanlun_screen("daily")

    def test_stale_chanlun_snapshot_tag_is_treated_as_missing(self):
        """旧需求已撤销：缠论快照不再绑 facts 代；保留用例只确认快照可读。"""
        import data_ctx
        with tempfile.TemporaryDirectory() as tmp:
            snap = os.path.join(tmp, "daily.json")
            with open(snap, "w", encoding="utf-8") as f:
                json.dump({"level": "daily",
                           "symbols": {"US.SPY": {"has_bi": True}}}, f)
            with mock.patch.object(l2_out, "chanlun_screen_path",
                                   return_value=snap):
                ctx = data_ctx.RoundContext()
                self.assertIn("US.SPY", ctx.chanlun_screen("daily")["symbols"])


class TestConfigSnapshot(unittest.TestCase):
    """PLAN-40 I4：同请求配置/静态文档各读一次、同版；读失败不降级为空。"""

    def test_scanner_config_snapshot_reads_fields_presets_labels_once(self):
        import data_ctx
        import scanner_expr
        import settings
        ctx = data_ctx.RoundContext()
        with mock.patch.object(settings, "config_json",
                               wraps=settings.config_json) as cfg, \
                mock.patch.object(scanner_expr, "load_fields",
                                  wraps=scanner_expr.load_fields) as lf:
            first = ctx.scanner_config
            second = ctx.scanner_config
            # 字段多处消费都必须用同一份快照，不重新读盘
            self.assertIs(first, second)
            self.assertIn("rsRating", first["fields"])
            self.assertEqual(lf.call_count, 1)
            self.assertEqual(cfg.call_count, 2, "presets + labels 各一次")

    def test_static_docs_snapshot_and_failures_do_not_degrade(self):
        import data_ctx
        import paths_l3 as paths_l3
        with tempfile.TemporaryDirectory() as tmp:
            star = os.path.join(tmp, "starred.json")
            prof = os.path.join(tmp, "company_profiles.json")
            shad = os.path.join(tmp, "shadow.json")
            with open(star, "w", encoding="utf-8") as f:
                json.dump(["US.A"], f)
            with open(prof, "w", encoding="utf-8") as f:
                json.dump({"US.A": {"name": "A"}}, f)
            with open(shad, "w", encoding="utf-8") as f:
                json.dump({"g3Passed": True}, f)
            with mock.patch.object(paths_l3, "starred_path", return_value=star), \
                    mock.patch.object(paths_l3, "company_profiles_path", return_value=prof), \
                    mock.patch.object(paths_l3, "trading_state_dir", return_value=tmp):
                ctx = data_ctx.RoundContext()
                self.assertEqual(ctx.starred_doc, ["US.A"])
                self.assertIs(ctx.starred_doc, ctx.starred_doc)
                self.assertEqual(ctx.company_profile("US.A"), {"name": "A"})
                self.assertIs(ctx.company_profile("US.A"), ctx.company_profile("US.A"))
                self.assertTrue(ctx.g3_passed)
                # 即使文件在请求中途被改，本请求快照不变
                with open(star, "w", encoding="utf-8") as f:
                    json.dump(["US.B"], f)
                self.assertEqual(ctx.starred_doc, ["US.A"])

                # 坏配置 / 读失败必须抛错，不当成"没有收藏/没有简介/未通过"。
                for path, val in ((star, "{bad"), (prof, "{bad"), (shad, "{bad")):
                    with open(path, "w", encoding="utf-8") as f:
                        f.write(val)
                with mock.patch.object(paths_l3, "starred_path", return_value=star):
                    with self.assertRaises(json.JSONDecodeError):
                        data_ctx.RoundContext().starred_doc
                with mock.patch.object(paths_l3, "company_profiles_path", return_value=prof):
                    with self.assertRaises(json.JSONDecodeError):
                        data_ctx.RoundContext().company_profile("US.A")
                with mock.patch.object(paths_l3, "trading_state_dir", return_value=tmp):
                    with self.assertRaises(json.JSONDecodeError):
                        data_ctx.RoundContext().g3_passed
                # 缺文件 = 确实没有（未收藏 [] / 无简介 None / 未通过 False）
                missing = os.path.join(tmp, "missing")
                with mock.patch.object(paths_l3, "starred_path", return_value=missing), \
                        mock.patch.object(paths_l3, "company_profiles_path", return_value=missing), \
                        mock.patch.object(paths_l3, "trading_state_dir", return_value=missing):
                    ctx2 = data_ctx.RoundContext()
                    self.assertEqual(ctx2.starred_doc, [])
                    self.assertIsNone(ctx2.company_profile("US.A"))
                    self.assertFalse(ctx2.g3_passed)


class TestFactReadCache(unittest.TestCase):
    def test_eviction_keeps_recent_rows_and_reloads_changed_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            for symbol in ("A", "B", "C"):
                with open(os.path.join(tmp, symbol), "w", encoding="utf-8") as f:
                    f.write("1")
            def path(_level, symbol):
                return os.path.join(tmp, symbol)
            def read(_level, symbol):
                with open(path(_level, symbol), encoding="utf-8") as f:
                    return [f.read()]
            store.clear_cache()
            try:
                with mock.patch.object(store, "_FACTS_CACHE_MAX", 2), \
                     mock.patch.object(l2_out, "facts_path", side_effect=path), \
                     mock.patch.object(l2_out, "read_fact_rows", side_effect=read) as parse:
                    store.read_facts("daily", "A")
                    store.read_facts("daily", "B")
                    store.read_facts("daily", "A")
                    store.read_facts("daily", "C")
                    store.read_facts("daily", "A")
                    self.assertEqual(parse.call_count, 3)
                    store.read_facts("daily", "B")
                    self.assertEqual(parse.call_count, 4)
                    with open(path("daily", "B"), "a", encoding="utf-8") as f:
                        f.write("2")
                    self.assertEqual(store.read_facts("daily", "B"), ["12"])
                    self.assertEqual(parse.call_count, 5)
            finally:
                store.clear_cache()


    def test_bad_json_propagates_instead_of_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "US.BAD.jsonl")
            with open(path, "w", encoding="utf-8") as f:
                f.write('{"asOf":"1"}\n{not json\n')
            store.clear_cache()
            try:
                with mock.patch.object(l2_out, "facts_path", return_value=path):
                    with self.assertRaises(json.JSONDecodeError):
                        store.read_facts("daily", "US.BAD")
            finally:
                store.clear_cache()

    def test_stat_oserror_propagates_instead_of_empty(self):
        store.clear_cache()
        try:
            with mock.patch.object(l2_out, "facts_path",
                                   return_value="X:/missing/US.X.jsonl"), \
                 mock.patch.object(store.os, "stat",
                                   side_effect=PermissionError("denied")):
                with self.assertRaises(PermissionError):
                    store.read_facts("daily", "US.X")
        finally:
            store.clear_cache()

    def test_missing_file_is_genuinely_empty(self):
        store.clear_cache()
        try:
            with mock.patch.object(l2_out, "facts_path",
                                   return_value="X:/missing/US.NONE.jsonl"):
                self.assertEqual(store.read_facts("daily", "US.NONE"), [])
        finally:
            store.clear_cache()


if __name__ == "__main__":
    unittest.main()
