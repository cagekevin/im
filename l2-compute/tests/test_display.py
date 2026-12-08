"""显示出口契约（显示事实单一出口）：facts 恒 REST，live 只从 display_* 出。

跑法（在 l2-compute/ 下）：
    python3 -m unittest discover -s tests -v
"""
import os
import sys
import tempfile
import unittest
from dataclasses import replace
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
import live_state  # noqa: E402
import l2_out  # noqa: E402
import read_model  # noqa: E402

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


class TestFactsAlwaysRest(unittest.TestCase):
    def test_facts_ignores_live_snapshot(self):
        live = _fact(close=99.0)
        with mock.patch.object(live_state, "snapshot",
                               return_value={("US.X", "daily"): {"fact": live}}):
            with mock.patch.object(data_ctx.store, "read_facts",
                                   return_value=[_row(close=10.0)]):
                ctx = data_ctx.RoundContext(with_live=True)
                self.assertEqual(ctx.facts("daily", "US.X")[0]["close"], 10.0,
                                 "facts() 必须恒为落盘 REST，不许吃 live")
                self.assertEqual(ctx.display_facts("daily", "US.X")[0]["close"], 99.0)


class TestDisplayFacts(unittest.TestCase):
    def test_display_facts_replaces_last_row_with_full_row_shape(self):
        fact = _fact(close=99.0, bars=370)
        rows = [_row(close=10.0, bars=740), _row(close=11.0, bars=740)]
        with mock.patch.object(live_state, "snapshot",
                               return_value={("US.X", "daily"): {"fact": fact}}):
            with mock.patch.object(data_ctx.store, "read_facts", return_value=rows):
                ctx = data_ctx.RoundContext(with_live=True)
                got = ctx.display_facts("daily", "US.X")
                self.assertEqual(len(got), 2)
                self.assertEqual(got[-1]["close"], 99.0)
                self.assertEqual(got[0]["close"], 10.0, "历史行不许被改")
                self.assertEqual(set(got[-1]), set(rows[-1]),
                                 "live 末行 key 集合必须等于落盘行")
                self.assertNotIn("symbol", got[-1])
                self.assertNotIn("level", got[-1])
                self.assertEqual(got[-1]["bars"], rows[-1]["bars"],
                                 "bars 是累积历史根数，不许从 REST 值跳到 live 抓数窗口")

    def test_live_only_symbol_gets_its_own_row(self):
        fact = _fact(close=42.0)
        with mock.patch.object(live_state, "snapshot",
                               return_value={("US.ONLY", "15m"): {"fact": fact}}):
            with mock.patch.object(data_ctx.store, "read_facts", return_value=[]):
                ctx = data_ctx.RoundContext(with_live=True)
                got = ctx.display_facts("15m", "US.ONLY")
                self.assertEqual(len(got), 1)
                self.assertEqual(got[0]["close"], 42.0)
                self.assertEqual(set(got[0]), set(l2_out.row_of(fact)))

    def test_one_snapshot_per_request(self):
        first = _fact(close=1.0)
        second = _fact(close=2.0)
        with mock.patch.object(live_state, "snapshot",
                               side_effect=[{("US.X", "daily"): {"fact": first}},
                                            {("US.X", "daily"): {"fact": second}}]):
            with mock.patch.object(data_ctx.store, "read_facts",
                                   return_value=[_row(close=10.0)]):
                ctx = data_ctx.RoundContext(with_live=True)
                a = ctx.display_facts("daily", "US.X")[-1]["close"]
                b = ctx.display_facts("daily", "US.X")[-1]["close"]
                self.assertEqual(a, b, "一屏必须读同一份快照，不许渲染中途换价")
                self.assertEqual(live_state.snapshot.call_count, 1)


class TestDisplayIndex(unittest.TestCase):
    def test_returns_new_dict_does_not_touch_b(self):
        fact = _fact(close=99.0)
        rest_fact = _fact(close=10.0)
        b = {"fact_index": {("US.X", "daily"): rest_fact}}
        with mock.patch.object(live_state, "snapshot",
                               return_value={("US.X", "daily"): {"fact": fact}}):
            ctx = data_ctx.RoundContext(with_live=True)
            out = ctx.display_index(b)
            self.assertIsNot(out, b["fact_index"])
            self.assertEqual(out[("US.X", "daily")].close, 99.0)
            self.assertEqual(b["fact_index"][("US.X", "daily")].close, 10.0,
                             "display_index 不许改 b")

    def test_allows_live_only_keys(self):
        fact = _fact(symbol="US.ONLY", level="15m", close=42.0)
        b = {"fact_index": {}}
        with mock.patch.object(live_state, "snapshot",
                               return_value={("US.ONLY", "15m"): {"fact": fact}}):
            ctx = data_ctx.RoundContext(with_live=True)
            out = ctx.display_index(b)
            self.assertEqual(out[("US.ONLY", "15m")].close, 42.0)

    def test_live_entries_is_only_reader(self):
        """display_facts / display_index 都经 live_entries，不各自摸 _live_snap。"""
        fact = _fact(close=99.0)
        snap = {("US.X", "daily"): {"fact": fact}}
        with mock.patch.object(live_state, "snapshot", return_value=snap):
            ctx = data_ctx.RoundContext(with_live=True)
            with mock.patch.object(ctx, "live_entries",
                                   wraps=ctx.live_entries) as spy:
                ctx.display_index({"fact_index": {}})
                with mock.patch.object(data_ctx.store, "read_facts",
                                       return_value=[_row(close=10.0)]):
                    ctx.display_facts("daily", "US.X")
                self.assertGreaterEqual(spy.call_count, 2)


class TestCDStaysRest(unittest.TestCase):
    def test_live_cd_does_not_change_quote_cd(self):
        """CD 是离散事件，盘中不许动——window_hits 恒 REST。"""
        fact = _fact(close=99.0, cdBuy=True)
        rows = [_row(close=10.0, cdBuy=False)]
        with mock.patch.object(live_state, "snapshot",
                               return_value={("US.X", "daily"): {"fact": fact}}):
            with mock.patch.object(data_ctx.store, "read_facts", return_value=rows):
                ctx = data_ctx.RoundContext(with_live=True)
                self.assertFalse(ctx.window_hits("daily", "US.X")[0],
                                 "window_hits 必须恒 REST，不被 live CD 污染")
                self.assertTrue(ctx.display_facts("daily", "US.X")[-1]["cdBuy"],
                                "display 序列的 CD 可以是 live（连续量旁的事实），"
                                "但事件判定只看 window_hits")


class TestNoLiveContext(unittest.TestCase):
    def test_with_live_false_all_display_returns_rest(self):
        fact = _fact(close=99.0)
        with mock.patch.object(live_state, "snapshot",
                               return_value={("US.X", "daily"): {"fact": fact}}):
            with mock.patch.object(data_ctx.store, "read_facts",
                                   return_value=[_row(close=10.0)]):
                ctx = data_ctx.RoundContext(with_live=False)
                self.assertEqual(ctx.display_facts("daily", "US.X")[0]["close"], 10.0)
                rest = _fact(close=10.0)
                out = ctx.display_index({"fact_index": {("US.X", "daily"): rest}})
                self.assertEqual(out[("US.X", "daily")].close, 10.0)
                self.assertEqual(ctx.live_entries(), {})


class TestQuoteWithLiveOnly(unittest.TestCase):
    def test_quote_from_live_only_fact_has_all_fields(self):
        """只有 live 的 (sym,lv)：as_fact 字段齐全，quote() 能出完整 Quote。"""
        fact = _fact(symbol="US.ONLY", level="15m", close=42.0)
        ctx = data_ctx.RoundContext(with_live=True)
        b = {"fact_index": {}}
        with mock.patch.object(ctx, "live_entries", return_value={("US.ONLY", "15m"): fact}):
            view = read_model.fact_view(ctx, b)
            q = read_model.quote(view, "US.ONLY")
            self.assertIsNotNone(q)
            self.assertEqual(q.close, 42.0)
            self.assertEqual(q.level, "15m")


class TestWritePathNeverSeesLive(unittest.TestCase):
    def test_open_event_uses_rest_asof(self):
        """真跑写路径：账本事件的 asOf 必须是 REST 那根，不是 live 抓取时刻。"""
        from datetime import datetime, timedelta, timezone
        rest_ts = "2026-12-03T16:00:00-05:00"
        live_ts = "2026-12-04T10:30:00-05:00"
        rest_fact = _fact(asOf=rest_ts, close=10.0)
        live_fact = _fact(asOf=live_ts, close=99.0)

        # 用现成 fixture：fact_index 里是 REST 那根（SIG）
        b = make_b([open_decision(signal_at=None)],
                   watchlist=[{"symbol": "US.TESTX", "level": "daily",
                               "cdDate": "2026-12-01"}])
        dec = b["decisions"][0]

        with mock.patch.object(live_state, "snapshot",
                               return_value={("US.TESTX", "daily"): {"fact": live_fact}}):
            ctx = data_ctx.RoundContext(with_live=True)
            # 显示侧拿到 live，但 b["fact_index"] 必须原封不动
            with mock.patch.object(data_ctx.store, "read_facts", return_value=[_row(close=10.0)]):
                self.assertEqual(ctx.display_facts("daily", "US.TESTX")[-1]["close"], 99.0)
            out = executor.open_event(b, dec, source="user")
            self.assertEqual(out["asOf"][:19], rest_ts[:19],
                             "账本 asOf 必须是 REST 那根，不许被 live 污染")


class TestDataAssertionGuard(unittest.TestCase):
    def test_all_quote_prices_are_live_after_mock(self):
        """数据断言守卫：三个入口的价格都是 live，漏改道就红。

        不桩 `ctx.facts` 方法——display_facts 本来就要用它拿 REST 底。
        """
        live = _fact(symbol="US.X", level="daily", close=99.0)
        rest_rows = [_row(close=10.0)]
        with mock.patch.object(live_state, "snapshot",
                               return_value={("US.X", "daily"): {"fact": live}}):
            with mock.patch.object(data_ctx.store, "read_facts", return_value=rest_rows):
                ctx = data_ctx.RoundContext(with_live=True)
                # display_facts / display_index 两条出口都拿到 live
                self.assertEqual(ctx.display_facts("daily", "US.X")[-1]["close"], 99.0)
                b = {"fact_index": {("US.X", "daily"): _fact(close=10.0)}}
                self.assertEqual(ctx.display_index(b)[("US.X", "daily")].close, 99.0)

                view = read_model.fact_view(ctx, b)
                q = read_model.quote(view, "US.X")
                self.assertEqual(q.close, 99.0, "quote 的价格必须是 live")
                brief = read_model.brief(ctx, b, ["US.X"], use_watchlist_order=False)
                self.assertEqual(brief[0]["close"], 99.0, "brief 的价格必须是 live")


class TestStarredImpliesOpenD(unittest.TestCase):
    def test_new_star_written_as_opend_object(self):
        """点收藏写对象带 useOpenD，不写纯字符串——
        否则用户点完收藏还得手动编辑配置，且'有的收藏能盘中有的不能'。
        """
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
        """从清单删掉的票，观察池不该再有——异常/扫描/显示都跟着消失。
        但持仓票即使不在清单也必须保留（否则平不掉）。
        """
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


class TestKnownLevels(unittest.TestCase):
    def test_live_only_period_is_visible(self):
        ctx = SimpleNamespace(fact_levels={},
                              live_entries=lambda: {("US.ONLY", "15m"): _fact()})
        levels = read_model.known_levels(ctx)
        self.assertIn("15m", levels, "live-only 周期必须出现在页面周期表里")


if __name__ == "__main__":
    unittest.main()
