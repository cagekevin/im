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


class TestContractEnvelope(unittest.TestCase):
    """HTTP 错误契约与概念子类缺省语义。"""

    def test_validation_error_uses_unified_error_envelope(self):
        import asyncio
        import app as server_app
        from fastapi.exceptions import RequestValidationError

        exc = RequestValidationError([{
            "type": "missing", "loc": ("query", "view"),
            "msg": "Field required", "input": None,
        }])
        resp = asyncio.run(server_app._validation_error(None, exc))
        self.assertEqual(resp.status_code, 422)
        body = json.loads(resp.body)
        self.assertEqual(body["error"]["code"], "bad_request")
        self.assertEqual(body["error"]["message"], "请求参数不合法")
        self.assertEqual(body["error"]["detail"]["errors"][0]["field"], "query.view")

    def test_concept_remove_empty_sub_means_all_subclasses(self):
        import asyncio
        import app as server_app

        class Req:
            async def json(self):
                return {"action": "remove", "concept": "测试概念", "symbol": "US.RCAT",
                        "sub": ""}

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "watchlist.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"测试概念": {"subs": {"子类": ["US.RCAT"]}}}, f)
            plan_path = os.path.join(tmp, "trade_plans.json")
            with open(plan_path, "w", encoding="utf-8") as f:
                json.dump({"US.RCAT": {"enabled": True, "playbook": {"scenes": [1]}}}, f)
            with mock.patch.object(server_app.paths, "watchlist_path", return_value=path), \
                 mock.patch.object(server_app.paths, "trade_plans_path", return_value=plan_path):
                res = asyncio.run(server_app.api_concepts(Req()))
            with open(plan_path, encoding="utf-8") as f:
                self.assertEqual(json.load(f), {})
            self.assertTrue(res["ok"])
            with open(path, encoding="utf-8") as f:
                doc = json.load(f)
            self.assertEqual(doc["测试概念"]["subs"], {})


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
        with mock.patch.object(data_ctx.events, "derive", return_value=state), \
                mock.patch.object(data_ctx.RoundContext, "latest_facts",
                                  new=fake_latest), \
                mock.patch.object(data_ctx.concepts, "all_members",
                                  return_value=["US.X"]), \
                mock.patch.object(executor.settings, "load_params",
                                  return_value=(PARAMS, "t")), \
                mock.patch.object(data_ctx.concepts, "symbol_index", return_value={}):
            b = executor.build("daily")

        self.assertNotIn("US.GONE", seen["symbols"])
        self.assertIn("US.X", seen["symbols"])
        kinds = [a["kind"] for a in b["anomalies"]]
        self.assertIn("position_no_bar", kinds, "有持仓没 Bar 必须留痕")
        self.assertNotIn("out_of_scope", kinds, "补扫进来的不算清单外")


@unittest.skipUnless("US.SPY" in l2_in.kline_symbols("daily"),
                     "本机没有 K 线数据")
class TestReadModelShape(unittest.TestCase):
    """读模型（个股/读模型）剩余的结构契约。"""

    def test_ledger_projects_open_and_closed_pnl_without_inventing_prices(self):
        ctx = _empty_ctx({})
        ctx.params = {"commission": {"perOrder": 1}}
        ctx.quotes = {"US.X": {"price": 110, "asOf": "2026-12-10T12:00:00-05:00"}}
        ctx.symbol_name.return_value = "测试"
        ctx.concept_of.return_value = []
        ctx.state = {
            "positions": [
                {"symbol": s, "level": "daily", "openDate": "2026-12-08",
                 "entry": 100, "qty": 10, "fee": 1} for s in ("US.X", "US.Y")],
            "ledger": [{"symbol": "US.Z", "level": "daily", "openDate": "2026-12-01",
                        "closeDate": "2026-12-03", "days": 2, "entry": 10, "exit": 9,
                        "qty": 5, "pnl": -7, "ret": -13.73, "reason": "break_down"}],
        }
        with mock.patch.object(read_model.timeutil, "today", return_value="2026-12-10"):
            page = read_model.terminal_page("ledger", ctx=ctx)
        x, y = page["positions"]
        self.assertEqual((x["days"], x["price"], x["pnl"], x["ret"]), (2, 110, 98, 9.79))
        self.assertEqual(x["priceSource"], "futu_snapshot")
        self.assertIsNone(y["price"])
        self.assertIsNone(y["pnl"])
        self.assertIsNone(y["ret"])
        self.assertEqual((page["ledger"][0]["pnl"], page["ledger"][0]["closeDate"]),
                         (-7, "2026-12-03"))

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
        """标的在、周期没接 → 200 + not_ingested，不是 404，也不画假图。"""
        from unittest import mock
        sym = "US.TEST"
        ctx = _empty_ctx({})
        ctx.watch_symbols = [sym]
        with mock.patch.object(read_model, "_ctx", return_value=ctx):
            s = read_model.stock(sym, "30m")
        self.assertEqual(s["bars"], [])
        self.assertEqual(s["indicators"], {})
        self.assertIsNone(s["asOf"])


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
        "price", "change", "chg20", "chg60", "distHigh", "pct250",
        "blueUpper", "blueLower", "yellowUpper", "yellowLower",
        "position", "distBlueUpper", "asOf", "levels", "name", "concepts",
    }

    def setUp(self):
        self.ctx, self.b, self.fact = _quote_fixture()

    def test_latest_daily_price_and_rs_have_one_owner(self):
        self.ctx.rs = {"date": "2026-12-03", "bySymbol": {"US.X": {"rs": 81}}}
        view = read_model.fact_view(self.ctx, self.b)
        summary = read_model.fact_view(self.ctx, {"fact_index": {}})
        q = read_model.quote(view, "US.X")
        row = read_model._terminal_row(summary, "US.X")
        scanner = read_model.scanner_row(self.ctx, "US.X", {}, view=summary)
        self.assertEqual((q.price, q.change, q.rs), (row["price"], row["change"], row["rs"]))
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
        self.assertEqual((q.price, q.priceAsOf), (18, "live"))
        self.assertEqual(scanner["current_price"], 12.34)

    def test_recent_cd_is_distinct_from_the_last_bar_event(self):
        q = read_model.quote(read_model.fact_view(self.ctx, self.b), "US.X")
        self.assertTrue(q.levels["daily"]["cdBuyRecent"])
        self.assertFalse(self.ctx.facts("daily", "US.X")[-1]["cdBuy"])
        self.assertNotIn("cdBuy", q.levels["daily"])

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
    c.by_sub.return_value = []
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
                               return_value=({"bis": []}, macd)) as compute, \
                mock.patch.object(read_model.chanlun_screen, "facts_card",
                                  return_value={}) as card:
            page = read_model.stock_page("US.SPY", ["daily"], ctx=ctx)
            compute.assert_called_once()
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


class TestScannerChanlun(unittest.TestCase):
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
        ctx.symbol_name = lambda level, symbol: "Example Inc"
        row = read_model.scanner_row(ctx, "US.A", {
            "scan_mode": "listing_only", "volume": 100})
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
            "fields": {}, "filterFields": [{"key": "rs_rating"}],
            "columnFields": [{"key": "perf_week"}], "evaluable": 1,
        }
        kctx = SimpleNamespace(scanner_config=_scanner_cfg(),
                               intent={"marketConcept": "大盘"},
                               members_by_concept=lambda: {
                                   "大盘": ["US.SPY"], "AI": ["US.A"],
                                   "半导体": ["US.A", "US.B"]})
        concept_rows = [{"name": "AI", "rank": 1}, {"name": "半导体", "rank": 2}]
        with mock.patch.object(read_model, "terminal_page", return_value=base), \
                mock.patch.object(read_model, "scanner_payload", return_value=scan), \
                mock.patch.object(read_model, "_concept_board",
                                  return_value=(concept_rows, {}, [])):
            out = read_model.stocks_list(columns=["perf_week"], ctx=kctx)
            empty = read_model.stocks_list(ctx=kctx)
            with_concept = read_model.stocks_list(columns=["concept"], ctx=kctx)
        self.assertEqual(out["concepts"], ["AI", "半导体"])
        self.assertEqual(out["rows"][0]["extra"], {
            "perf_week": 5,
            "fieldSources": {"perf_week": {"asOf": "2026-12-30"}},
        })
        self.assertEqual(empty["rows"][0]["extra"], {})
        self.assertEqual(with_concept["rows"][0]["extra"], {"concept": ["AI"]})
        self.assertEqual(set(out["scanner"]),
                         {"presets", "presetExpressions", "labels", "fields",
                          "filterFields", "columnFields"})
        self.assertEqual(out["scanner"]["filterFields"], [{"key": "rs_rating"}])
        self.assertEqual(out["scanner"]["columnFields"], [{"key": "perf_week"}])
        self.assertNotIn("evaluable", out)
        self.assertNotIn("refreshedAt", out)

    def test_stocks_list_concept_scope_filters_base_and_returns_concepts(self):
        base = {"rows": [{"symbol": "US.A", "name": "A", "price": 1},
                         {"symbol": "US.B", "name": "B", "price": 2}],
                "levels": ["daily"], "levelLabels": {}, "buyPointLabels": {}}
        scan = {"rows": [{"symbol": "US.A"}, {"symbol": "US.B"}],
                "fields": {}, "filterFields": [], "columnFields": []}
        kctx = SimpleNamespace(scanner_config=_scanner_cfg(),
                               intent={"marketConcept": "大盘"},
                               members_by_concept=lambda: {
                                   "大盘": ["US.SPY"], "AI": ["US.A"]})
        with mock.patch.object(read_model, "terminal_page", return_value=base), \
                mock.patch.object(read_model, "scanner_payload", return_value=scan), \
                mock.patch.object(read_model, "terminal_scope", return_value=["US.A"]), \
                mock.patch.object(read_model, "_concept_board",
                                  return_value=([{"name": "AI", "rank": 1}], {}, [])):
            out = read_model.stocks_list(scope="concept", concept="AI", ctx=kctx)
        self.assertEqual([r["symbol"] for r in out["rows"]], ["US.A"])
        self.assertEqual(out["allCount"], 1)
        self.assertEqual(out["concepts"], ["AI"])

    def test_stocks_list_orders_concepts_by_board_rank_missing_last(self):
        base = {"rows": [{"symbol": "US.A", "name": "A", "price": 1}],
                "levels": ["daily"], "levelLabels": {}, "buyPointLabels": {}}
        scan = {"rows": [{"symbol": "US.A"}], "fields": {},
                "filterFields": [], "columnFields": []}
        concept_rows = [{"name": "C", "rank": None},
                        {"name": "B", "rank": 2},
                        {"name": "A", "rank": 1},
                        {"name": "D", "rank": 2}]
        kctx = SimpleNamespace(scanner_config=_scanner_cfg())
        with mock.patch.object(read_model, "terminal_page", return_value=base), \
                mock.patch.object(read_model, "scanner_payload", return_value=scan), \
                mock.patch.object(read_model, "_concept_board",
                                  return_value=(concept_rows, {}, [])):
            out = read_model.stocks_list(ctx=kctx)
        self.assertEqual(out["concepts"], ["A", "B", "D", "C"])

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
            with open(star, "w", encoding="utf-8") as f:
                json.dump(["US.A"], f)
            with open(prof, "w", encoding="utf-8") as f:
                json.dump({"US.A": {"name": "A"}}, f)
            with mock.patch.object(paths_l3, "starred_path", return_value=star), \
                    mock.patch.object(paths_l3, "company_profiles_path", return_value=prof):
                ctx = data_ctx.RoundContext()
                self.assertEqual(ctx.starred_doc, ["US.A"])
                self.assertIs(ctx.starred_doc, ctx.starred_doc)
                self.assertEqual(ctx.company_profile("US.A"), {"name": "A"})
                self.assertIs(ctx.company_profile("US.A"), ctx.company_profile("US.A"))
                # 即使文件在请求中途被改，本请求快照不变
                with open(star, "w", encoding="utf-8") as f:
                    json.dump(["US.B"], f)
                self.assertEqual(ctx.starred_doc, ["US.A"])

                # 坏配置 / 读失败必须抛错，不当成"没有收藏/没有简介"。
                for path, val in ((star, "{bad"), (prof, "{bad")):
                    with open(path, "w", encoding="utf-8") as f:
                        f.write(val)
                with mock.patch.object(paths_l3, "starred_path", return_value=star):
                    with self.assertRaises(json.JSONDecodeError):
                        data_ctx.RoundContext().starred_doc
                with mock.patch.object(paths_l3, "company_profiles_path", return_value=prof):
                    with self.assertRaises(json.JSONDecodeError):
                        data_ctx.RoundContext().company_profile("US.A")
                # 缺文件 = 确实没有（未收藏 [] / 无简介 None）
                missing = os.path.join(tmp, "missing")
                with mock.patch.object(paths_l3, "starred_path", return_value=missing), \
                        mock.patch.object(paths_l3, "company_profiles_path", return_value=missing):
                    ctx2 = data_ctx.RoundContext()
                    self.assertEqual(ctx2.starred_doc, [])
                    self.assertIsNone(ctx2.company_profile("US.A"))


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

class TestStarredExtraPeriods(unittest.TestCase):
    def test_only_l2_recognized_periods_enter_extra_set(self):
        import read_model
        ctx = mock.MagicMock()
        ctx.starred_doc = [{"symbol": "US.A", "extraPeriods": ["15m", "monthly", "garbage", "15m"]}]
        self.assertEqual(read_model.starred_extra_periods(ctx=ctx), {"US.A": ["15m"]})

