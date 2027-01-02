"""PLAN-42: plan-only subscription, stable bar time and official priority."""
import os
import sys
import unittest
from unittest import mock

L2 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
L3 = os.path.abspath(os.path.join(L2, "..", "l3-analysis", "trading_system"))
sys.path.insert(0, L2)
sys.path.insert(0, os.path.join(L3, "ledger"))
sys.path.insert(0, os.path.join(L3, "server"))
sys.path.insert(0, L3)

import live_state  # noqa: E402
import l2_out  # noqa: E402


def _fact(symbol="US.X", level="daily", close=10.0):
    return l2_out.Fact(
        symbol=symbol, level=level, asOf="2026-12-04T16:00:00-05:00",
        close=close, open=9.0, high=11.0, low=8.0,
        blueUpper=12.0, blueLower=9.0, blueMid=10.5,
        yellowUpper=13.0, yellowLower=8.5, yellowMid=10.75,
        position=1, blueOverYellow=False, bars=370,
        cdBuy=False, cdSell=False, chg=1.5,
        chg20=2.0, chg60=3.0, distHigh=-4.0, pct250=50.0,
        distBlueUpper=-5.0)


class TestOpendLive(unittest.TestCase):
    def tearDown(self):
        live_state.clear()

    def test_subscription_only_enabled_registered_watchlist_symbols(self):
        import app as server_app
        ctx = mock.Mock(watch_symbols=["US.X", "US.Y", "US.Z", "US.EMPTY"])
        ctx.trade_plans = {"US.X": {"enabled": True, "playbook": {"scenes": [1]}},
                           "US.Y": {"enabled": False, "playbook": {"scenes": [1]}},
                           "US.EMPTY": {"enabled": True, "playbook": None},
                           "US.OUT": {"enabled": True, "playbook": {"scenes": [1]}}}
        with mock.patch.object(server_app.read_model, "starred_extra_periods", return_value={"US.X": ["15m"], "US.Z": ["15m"]}):
            pairs = server_app._opend_subscription_plan(ctx)
        self.assertEqual({s for s, _ in pairs}, {"US.X"})
        self.assertEqual(len(pairs), 9)
        self.assertIn(("US.X", "5m"), pairs)
        self.assertIn(("US.X", "15m"), pairs)

    def test_plan_overview_registry_contains_only_published_watchlist_symbols(self):
        import read_model
        from types import SimpleNamespace
        date = "2026-12-31T16:00:00-05:00"
        ctx = mock.Mock(watch_symbols=["US.X", "US.Y", "US.EMPTY", "US.NEW"])
        ctx.scanner_config = {"fields": {}}
        ctx.trade_plans = {
            "US.X": {"enabled": True, "playbook": {"asOf": date}},
            "US.Y": {"enabled": False, "playbook": {"asOf": date}},
            "US.EMPTY": {"enabled": True, "playbook": None},
            "US.OUT": {"enabled": True, "playbook": {"asOf": date}},
        }
        quote = SimpleNamespace(symbol="US.X", name="X", price=100, change=1, priceAsOf=date, rs=88)
        with mock.patch.object(read_model, "fact_view"), \
             mock.patch.object(read_model, "quote", return_value=quote), \
             mock.patch.object(read_model, "known_levels", return_value=["daily", "5m"]):
            result = read_model.terminal_page("plans", ctx=ctx)
        self.assertEqual(set(result), {"rows", "registered", "levels", "levelLabels", "sortBy", "sortOrder"})
        self.assertEqual([r["symbol"] for r in result["rows"]], ["US.X"])
        self.assertEqual(result["registered"], [
            {"symbol": "US.X", "asOf": date},
            {"symbol": "US.Y", "asOf": date},
        ])

    def test_formal_bar_wins_over_same_live_bar(self):
        fact = _fact(close=11.0)
        official = [{"asOf": fact.asOf, "close": 10.0}]
        state = {("US.X", "daily"): {"facts": [fact], "state": "active"}}
        rows, ts = live_state.merge_facts(state, "US.X", "daily", official)
        self.assertEqual(rows, official)
        self.assertIsNone(ts)
        rows, ts = live_state.merge_facts(state, "US.X", "daily", [])
        self.assertEqual(rows[0]["close"], 11.0)
        self.assertEqual(ts, fact.asOf)

    def test_plan_publish_enable_disable_preserves_independent_fields(self):
        import tempfile
        import trade_plans
        import paths_l3
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(paths_l3, "trade_plans_path", return_value=os.path.join(tmp,"plans.json")):
            payload = {"symbol":"US.X", "action":"publish", "playbook":{"asOf":"2026-12-31T16:00:00-05:00", "scenes":[{"rank":1,"dir":"long","title":"sample","why":"stub","stop_buffer":1,"price_levels":[{"price":100,"roles":["entry"]},{"price":95,"roles":["stop"]},{"price":112,"roles":["target"],"label":"T1"}]}]}}
            trade_plans.write(payload,["US.X"])
            self.assertFalse(trade_plans.read()["US.X"]["enabled"])
            trade_plans.write({"symbol":"US.X","action":"enable"}, ["US.X"])
            trade_plans.write({"symbol":"US.X","action":"disable"}, ["US.X"])
            record=trade_plans.read()["US.X"]
            scene=trade_plans.project(record["playbook"],101)["scenes"][0]
            self.assertNotIn("targets", scene)
            self.assertNotIn("planR", record["playbook"]["scenes"][0]["price_levels"][2])
            target=next(lv for lv in scene["price_levels"] if "target" in lv["roles"])
            self.assertAlmostEqual(target["planR"],2)
            self.assertAlmostEqual(target["remainingR"],11/7)
            self.assertFalse(record["enabled"])
            trade_plans.write({"symbol":"US.X","action":"enable"}, ["US.X"])
            self.assertTrue(trade_plans.read()["US.X"]["enabled"])
            trade_plans.write({"symbol":"US.X","action":"clear"}, ["US.X"])
            self.assertNotIn("US.X", trade_plans.read())
            with self.assertRaises(ValueError):
                trade_plans.write({"symbol":"US.X","action":"enable"}, ["US.X"])

    def test_seed_without_formal_5m_can_display(self):
        import datetime
        import scan
        from unittest.mock import patch
        start=datetime.datetime(2026,12,31,15,tzinfo=datetime.timezone.utc)
        raw=[{"time_key":int((start+datetime.timedelta(minutes=i*5)).timestamp()*1000),
              "open":100+i/20,"close":100+i/20,"high":101+i/20,"low":99+i/20} for i in range(60)]
        with patch.object(scan.bar_io,"load_bars",return_value=([],"no_file")):
            facts,gap=scan.live_facts("US.X","5m",raw)
        self.assertIsNone(gap)
        self.assertEqual(len(facts),60)
        self.assertEqual(facts[-1].asOf,scan.bar_io.bar_as_of(raw[-1],"5m"))

    def test_slow_quote_cannot_overwrite_fast_quote(self):
        import quote_state
        try:
            quote_state.clear()
            quote_state.merge({"US.X": {"price": 11, "asOf": "2026-12-10T10:00:03-05:00", "source": "futu_push"}})
            quote_state.merge({"US.X": {"price": 10, "asOf": "2026-12-10T10:00:00-05:00", "source": "futu_snapshot"}})
            self.assertEqual(quote_state.snapshot()["US.X"]["price"], 11)
        finally:
            quote_state.clear()


if __name__ == "__main__":
    unittest.main()
