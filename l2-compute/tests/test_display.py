"""显示契约（PLAN-20）：价格/涨跌/位置/距离走实时快照，梯沿数值/CD 恒 REST。

位置与距离由 L2 的 `scan.project()` 投影——L3 不自己拼公式，只调它。
跑法（在 l2-compute/ 下）：
    python3 -m unittest discover -s tests -v
"""
import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

L2 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
L3 = os.path.abspath(os.path.join(L2, "..", "l3-analysis", "trading_system"))
sys.path.insert(0, L2)
sys.path.insert(0, os.path.join(L3, "ledger"))
sys.path.insert(0, os.path.join(L3, "server"))
sys.path.insert(0, L3)

import data_ctx  # noqa: E402
import executor  # noqa: E402
import l2_out  # noqa: E402
import quote_state  # noqa: E402
import read_model  # noqa: E402
import scan  # noqa: E402

from tests.test_events_api import make_b, open_decision  # 真 fixture，不猜字段


def _fact(symbol="US.X", level="daily", close=10.0, **kw):
    d = dict(symbol=symbol, level=level,
             asOf="2026-12-04T16:00:00-05:00",
             close=close, open=9.0, high=11.0, low=8.0,
             blueUpper=12.0, blueLower=9.0, blueMid=10.5,
             yellowUpper=13.0, yellowLower=8.5, yellowMid=10.75,
             position=1, blueOverYellow=False, bars=370,
             cdBuy=False, cdSell=False, chg=1.5,
             chg20=2.0, chg60=3.0, distHigh=-4.0, pct250=50.0,
             distBlueUpper=-5.0)
    d.update(kw)
    return l2_out.Fact(**d)


def _row(close=10.0, ts="2026-12-04T16:00:00-05:00", **kw):
    d = {"asOf": ts, "close": close, "open": 9.0, "high": 11.0, "low": 8.0,
         "blueUpper": 12.0, "blueLower": 9.0, "blueMid": 10.5,
         "yellowUpper": 13.0, "yellowLower": 8.5, "yellowMid": 10.75,
         "position": 1, "blueOverYellow": False, "bars": 370,
         "cdBuy": False, "cdSell": False, "chg": 1.5,
         "chg20": 2.0, "chg60": 3.0, "distHigh": -4.0, "pct250": 50.0,
         "distBlueUpper": -5.0}
    d.update(kw)
    return d


def _snap(sym="US.X", price=99.0, chg=2.5, as_of="2026-12-09T10:15:00-05:00"):
    return {sym: {"symbol": sym, "price": price, "chgPct": chg,
                  "asOf": as_of, "source": "futu_snapshot"}}


class TestProjectOwnedByL2(unittest.TestCase):
    """“价落在蓝梯哪一段”归 L2：L3 只调 `scan.project`，不自己拼公式。

    2026-12-10 用户要求页面上数字都实时，位置/距离因此要用盘中价重算。
    重算这件事整个放在 L2（`project`），L3 一行调用——分层不破。
    """

    def test_project_above_band(self):
        f = _fact(close=10.0)                 # blueUpper=12 / blueLower=9
        pos, dist = scan.project(f, 99.0)
        self.assertEqual(pos, 2)
        self.assertAlmostEqual(dist, 725.0, places=2, msg="(99-12)/12*100")

    def test_project_inside_band_uses_lower(self):
        f = _fact(close=10.0)
        pos, dist = scan.project(f, 10.0)
        self.assertEqual(pos, 1)
        self.assertAlmostEqual(dist, (10.0 - 9.0) / 9.0 * 100, places=2,
                               msg="带内看下沿")

    def test_project_below_band(self):
        f = _fact(close=10.0)
        pos, dist = scan.project(f, 5.0)
        self.assertEqual(pos, 0)
        self.assertAlmostEqual(dist, (5.0 - 9.0) / 9.0 * 100, places=2,
                               msg="跌破看下沿，负值")

    def test_project_missing_ladder_falls_back_to_fact(self):
        f = _fact(close=10.0, blueUpper=None)
        self.assertEqual(scan.project(f, 99.0), (f.position, f.distBlueUpper),
                         "梯沿缺失 → 原样返回 Fact 值，不编")

    def test_quote_does_not_compute_positions_itself(self):
        """L3 里不许再出现自己比较梯沿的代码——位置必须过 `scan.project`。"""
        path = os.path.join(L3, "server", "read_model.py")
        src = open(path, encoding="utf-8").read()
        self.assertIn("scan.project(", src)
        self.assertNotIn("scan.ladder_position(", src,
                         "L3 自己调 ladder_position 就等于自己拼公式，应走 scan.project")


class TestFactsAlwaysRest(unittest.TestCase):
    def test_facts_ignores_quote_snapshot(self):
        with mock.patch.object(quote_state, "snapshot", return_value=_snap()):
            with mock.patch.object(data_ctx.store, "read_facts",
                                   return_value=[_row(close=10.0)]):
                ctx = data_ctx.RoundContext(with_quotes=True)
                self.assertEqual(ctx.facts("daily", "US.X")[0]["close"], 10.0,
                                 "facts() 必须恒为落盘 REST，不许吃快照")


class TestQuoteOverlay(unittest.TestCase):
    def test_price_chg_pos_dist_from_snapshot_ladder_from_rest(self):
        b = {"fact_index": {("US.X", "daily"): _fact(close=10.0, chg=1.5)}}
        with mock.patch.object(quote_state, "snapshot", return_value=_snap()):
            ctx = data_ctx.RoundContext(with_quotes=True)
            q = read_model.quote(read_model.fact_view(ctx, b), "US.X")
        self.assertEqual(q.close, 99.0)
        self.assertEqual(q.chg, 2.5)
        self.assertEqual(q.priceAsOf, "2026-12-09T10:15:00-05:00")
        # 位置与距离**用快照价 + REST 梯沿重算**（位置是判断、距离是派生算术，归 L3）；
        # 梯沿本身是 L2 指标，恒 REST；周期 bar 的 asOf 也恒 REST。
        self.assertEqual(q.position, 2, "99 已站上 REST 上沿 12")
        self.assertEqual(q.blueUpper, 12.0, "梯沿是 L2 指标，不跟盘中重算")
        self.assertAlmostEqual(q.distBlueUpper, 725.0, places=2,
                               msg="(99-12)/12*100，基准按位置选上沿")
        self.assertEqual(q.asOf, "2026-12-04T16:00:00-05:00")
        self.assertEqual(q.periods["daily"]["position"], 2)
        self.assertEqual(q.periods["daily"]["asOf"], "2026-12-04T16:00:00-05:00")

    def test_all_periods_same_price(self):
        b = {"fact_index": {
            ("US.X", "daily"): _fact(level="daily", close=10.0),
            ("US.X", "30m"): _fact(level="30m", close=11.0),
        }}
        with mock.patch.object(quote_state, "snapshot", return_value=_snap(price=99.0)):
            ctx = data_ctx.RoundContext(with_quotes=True)
            q = read_model.quote(read_model.fact_view(ctx, b), "US.X")
        self.assertEqual(q.periods["daily"]["close"], 99.0)
        self.assertEqual(q.periods["30m"]["close"], 99.0,
                         "切周期不出现第二个价")


class TestQuoteNoSnapshot(unittest.TestCase):
    def test_rest_when_no_snapshot(self):
        b = {"fact_index": {("US.X", "daily"): _fact(close=10.0, chg=1.5)}}
        with mock.patch.object(quote_state, "snapshot", return_value={}):
            ctx = data_ctx.RoundContext(with_quotes=True)
            q = read_model.quote(read_model.fact_view(ctx, b), "US.X")
        self.assertEqual(q.close, 10.0)
        self.assertEqual(q.chg, 1.5)
        self.assertIsNone(q.priceAsOf)

    def test_with_quotes_false_returns_rest(self):
        with mock.patch.object(quote_state, "snapshot", return_value=_snap()):
            ctx = data_ctx.RoundContext(with_quotes=False)
            self.assertEqual(ctx.quotes, {})
            b = {"fact_index": {("US.X", "daily"): _fact(close=10.0)}}
            q = read_model.quote(read_model.fact_view(ctx, b), "US.X")
            self.assertEqual(q.close, 10.0)
            self.assertIsNone(q.priceAsOf)


class TestOneSnapshotPerRequest(unittest.TestCase):
    def test_reads_store_once(self):
        with mock.patch.object(
                quote_state, "snapshot",
                side_effect=[_snap(price=1.0), _snap(price=2.0)]) as spy:
            ctx = data_ctx.RoundContext(with_quotes=True)
            self.assertEqual(ctx.quotes["US.X"]["price"], 1.0)
            self.assertEqual(ctx.quotes["US.X"]["price"], 1.0)
            self.assertEqual(spy.call_count, 1,
                             "一屏必须读同一份快照，不许渲染中途换价")


class TestCDStaysRest(unittest.TestCase):
    def test_window_hits_and_quote_cd_stay_rest(self):
        b = {"fact_index": {("US.X", "daily"): _fact(cdBuy=False)}}
        rows = [_row(cdBuy=False)]
        with mock.patch.object(quote_state, "snapshot", return_value=_snap()):
            with mock.patch.object(data_ctx.store, "read_facts", return_value=rows):
                ctx = data_ctx.RoundContext(with_quotes=True)
                self.assertFalse(ctx.window_hits("daily", "US.X")[0],
                                 "window_hits 恒 REST")
                q = read_model.quote(read_model.fact_view(ctx, b), "US.X")
                self.assertFalse(q.periods["daily"]["cdBuyRecent"],
                                 "快照不提供 CD，CD 恒 REST")


class TestWritePathNeverSeesQuote(unittest.TestCase):
    def test_open_event_uses_rest_asof(self):
        """账本 asOf 必须是 REST 那根，不因快照换价而变。"""
        rest_ts = "2026-12-03T16:00:00-05:00"
        b = make_b([open_decision(signal_at=None)],
                   watchlist=[{"symbol": "US.TESTX", "level": "daily",
                               "cdDate": "2026-12-01"}])
        dec = b["decisions"][0]

        with mock.patch.object(quote_state, "snapshot", return_value=_snap("US.TESTX")):
            ctx = data_ctx.RoundContext(with_quotes=True)
            with mock.patch.object(data_ctx.store, "read_facts",
                                   return_value=[_row(close=10.0)]):
                self.assertEqual(ctx.quotes["US.TESTX"]["price"], 99.0)
            out = executor.open_event(b, dec, source="user")
            self.assertEqual(out["asOf"][:19], rest_ts[:19],
                             "账本 asOf 不许被快照污染")


class TestDataAssertionGuard(unittest.TestCase):
    def test_quote_and_brief_use_snapshot_price(self):
        b = {"fact_index": {("US.X", "daily"): _fact(close=10.0)}}
        with mock.patch.object(quote_state, "snapshot", return_value=_snap()):
            with mock.patch.object(data_ctx.store, "read_facts",
                                   return_value=[_row(close=10.0)]):
                ctx = data_ctx.RoundContext(with_quotes=True)
                view = read_model.fact_view(ctx, b)
                self.assertEqual(read_model.quote(view, "US.X").close, 99.0)
                brief = read_model.brief(ctx, b, ["US.X"])
                self.assertEqual(brief[0]["close"], 99.0, "brief 的价格必须是快照")
                self.assertEqual(brief[0]["priceAsOf"],
                                 "2026-12-09T10:15:00-05:00")


class TestKnownLevels(unittest.TestCase):
    def test_levels_from_fact_table(self):
        ctx = SimpleNamespace(fact_levels={"15m": 1})
        self.assertIn("15m", read_model.known_levels(ctx),
                      "事实表有的周期要显示")

    def test_no_live_source(self):
        ctx = SimpleNamespace(fact_levels={})
        self.assertNotIn("15m", read_model.known_levels(ctx),
                         "K 线 live 不再撑周期表")


class TestConceptAggregation(unittest.TestCase):
    def test_snapshot_chg_counts_without_daily_row(self):
        ctx = SimpleNamespace(
            quotes={"US.SNAP": {"price": 10, "chgPct": 5.0},
                    "US.BOTH": {"price": 10, "chgPct": 1.0}},
            rs=None, rs_of=lambda _sym: None,
            bars=lambda _lv, _sym: ([], None),
            symbol_name=lambda _lv, sym: sym, concept_of=lambda _sym: [],
            fact_index_by_symbol=lambda _index: {},
            window_hits=lambda _lv, _sym: (False, False),
            facts=lambda _lv, sym: ([_row(chg=2.0)] if sym == "US.BOTH" else []),
        )
        _hits, have, avg = read_model._subconcept_stats(
            ctx, ["US.SNAP", "US.BOTH"], ["daily"])
        self.assertEqual(have, 1, "have 只数有日线事实的成员")
        self.assertEqual(avg, 3.0,
                         "US.SNAP 只有快照也计入涨跌：(5+1)/2")


class TestChartsFollowSnapshot(unittest.TestCase):
    def test_spark_and_chart_last_point(self):
        b = {"fact_index": {("US.X", "daily"): _fact(close=10.0)}}
        rows = [_row(close=10.0, ts="2026-12-01T16:00:00-05:00"),
                _row(close=10.5, ts="2026-12-02T16:00:00-05:00")]
        with mock.patch.object(quote_state, "snapshot", return_value=_snap(price=99.0)):
            with mock.patch.object(data_ctx.store, "read_facts", return_value=rows):
                ctx = data_ctx.RoundContext(with_quotes=True)
                q = read_model.quote(read_model.fact_view(ctx, b), "US.X")
                card = read_model._card_by_level(ctx, q)
                self.assertEqual(card["daily"]["spark"][-1], 99.0,
                                 "迷你图末点跟实时价")
                bars = [{"ts": r["asOf"], "open": r["close"], "high": r["close"],
                         "low": r["close"], "close": r["close"]} for r in rows]
                with mock.patch.object(ctx, "bars", return_value=(bars, None)):
                    st = read_model.stock("US.X", "daily", ctx)
                self.assertEqual(st["bars"][-1]["c"], 10.5, "K 线使用本地收盘数据")


class TestStarredImpliesOpenD(unittest.TestCase):
    def test_new_star_written_as_opend_object(self):
        """点收藏写对象带 useOpenD，不写纯字符串。"""
        import app as server_app

        captured = {}

        def fake_save(path, doc):
            captured["doc"] = doc

        old_save = server_app._save_watchlist
        old_doc = read_model.starred_doc
        old_syms = read_model.starred_symbols
        server_app._save_watchlist = fake_save
        read_model.starred_doc = lambda: ["US.OLD", {"code": "US.KEEP",
                                                     "extraPeriods": ["15m"]}]
        read_model.starred_symbols = lambda: ["US.OLD", "US.KEEP"]

        import asyncio

        class Req:
            async def json(self):
                return {"symbol": "US.NEW", "starred": True}

        try:
            # 不用 asyncio.run()——它会关闭并清除 loop，污染后面用
            # get_event_loop() 的测试（test_events_api 全挂）。
            out = asyncio.get_event_loop().run_until_complete(
                server_app.api_starred(Req()))
            self.assertTrue(out["ok"])
            doc = captured["doc"]
            self.assertEqual(doc[0], {"code": "US.OLD", "useOpenD": True},
                             "老字符串条目必须升级")
            self.assertEqual(doc[1], {"code": "US.KEEP",
                                      "extraPeriods": ["15m"]},
                             "已有对象条目原样保留")
            self.assertEqual(doc[2], {"code": "US.NEW", "useOpenD": True},
                             "新收藏必须是对象带 useOpenD")
        finally:
            server_app._save_watchlist = old_save
            read_model.starred_doc = old_doc
            read_model.starred_symbols = old_syms


class TestWatchlistDeletion(unittest.TestCase):
    def test_deleted_from_watchlist_disappears_everywhere(self):
        """从清单删掉的票，观察池不该再有；持仓票即使不在清单也必须保留。"""
        import events as ledger_events

        evs = [
            {"type": "watch_add", "symbol": "US.DEL", "level": "daily",
             "date": "2026-12-05", "cdDate": "2026-12-05"},
            {"type": "watch_add", "symbol": "US.KEEP", "level": "daily",
             "date": "2026-12-05", "cdDate": "2026-12-05"},
            {"type": "open", "symbol": "US.HELD", "level": "daily",
             "date": "2026-12-06", "tradeId": "t1", "price": 10, "qty": 1},
        ]
        st = ledger_events.derive(evs, watch_symbols=["US.KEEP", "US.HELD"])
        watched = [w["symbol"] for w in st["watchlist"]]
        held = [p["symbol"] for p in st["positions"]]
        self.assertNotIn("US.DEL", watched, "清单删了就不该在观察池")
        self.assertIn("US.KEEP", watched)
        self.assertIn("US.HELD", held, "持仓票不在清单也必须保留")


if __name__ == "__main__":
    unittest.main()
