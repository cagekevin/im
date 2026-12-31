"""PLAN-13 前置契约：`_opend_kline_tick()` 当前不调用，但不许腐坏。

PLAN-20 停掉了它的调用、把代码留给告警（PLAN-13）。没有测试守着，
下次接回时可能已经跑不通——这条证明它还能抓一轮、算出 LiveFact 写进 live_state。
"""
import json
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


class TestOpendKlineTickSurvives(unittest.TestCase):
    def setUp(self):
        live_state.clear()

    def tearDown(self):
        live_state.clear()

    def test_one_round_writes_live_fact(self):
        import app as server_app

        fact = _fact(close=11.0)
        bar = {"time_key": 1765039200000, "open": 10.0, "high": 12.0,
               "low": 9.0, "close": 11.0}
        line = json.dumps({
            "symbol": "US.X", "period": "daily",
            "fetched_at": "2026-12-09T15:00:00Z",
            "source": "futu_opend", "bars": [bar],
        })

        class Proc:
            returncode = 0
            stdout = line
            stderr = ""

        seen = {}

        def fake_scan(sym, lv, bars=None):
            seen["bars"] = bars
            return fact, [], None

        with mock.patch.object(server_app, "_market_closed_reason",
                               return_value=None), \
                mock.patch.object(server_app, "_watchlist_symbols", return_value=["US.X"]), \
                mock.patch.object(server_app.read_model, "starred_opend",
                                  return_value=["US.X"]), \
                mock.patch.object(server_app, "_poll_periods",
                                  return_value=["daily"]), \
                mock.patch.object(server_app._subprocess, "run",
                                  return_value=Proc()), \
                mock.patch.object(server_app.scan, "scan_one",
                                  side_effect=fake_scan):
            server_app._opend_kline_tick()

        self.assertTrue(seen.get("bars"), "内部 bars 应传给 scan_one")
        snap = live_state.snapshot()
        self.assertIn(("US.X", "daily"), snap, "一轮结果要写进 live_state")
        self.assertEqual(snap[("US.X", "daily")]["fact"].close, 11.0)


if __name__ == "__main__":
    unittest.main()
