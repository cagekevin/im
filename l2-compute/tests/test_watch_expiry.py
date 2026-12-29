"""观察池按 CD 窗口整理，持仓与账本独立保留。"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "l3-analysis", "trading_system"))
import _boot_trading
import executor
import writer


class Context:
    def __init__(self):
        self.state = {
            "watchlist": [
                {"symbol": "A", "level": "daily", "cdDate": "2026-12-24", "lifecycleUsed": True},
                {"symbol": "B", "level": "daily", "cdDate": "2026-12-10"},
                {"symbol": "C", "level": "daily", "cdDate": "2026-12-10"},
                {"symbol": "D", "level": "daily", "cdDate": "2026-12-10"},
            ],
            "positions": [{"symbol": "B", "level": "daily"}],
            "ledger": [{"tradeId": "old"}],
        }

    def facts(self, level, symbol):
        return [] if symbol == "D" else [{"asOf": "2026-12-24"}]

    def window(self, level, symbol):
        hit = {"A": "2026-12-24", "C": "2026-12-24"}.get(symbol)
        return ({"asOf": hit} if hit else None, None)


class TestWatchExpiry(unittest.TestCase):
    def test_window_controls_membership_independent_of_open(self):
        ctx = Context()
        state, expired = executor.active_watch_state(ctx)
        self.assertEqual([w["symbol"] for w in state["watchlist"]], ["A", "D"])
        self.assertEqual([w["symbol"] for w in expired], ["B", "C"])
        self.assertEqual(state["positions"], ctx.state["positions"])
        self.assertEqual(state["ledger"], ctx.state["ledger"])
        self.assertEqual(len(ctx.state["watchlist"]), 4)

    def test_data_older_than_entry_cannot_prove_expiry(self):
        ctx = Context()
        ctx.facts = lambda level, symbol: [{"asOf": "2026-12-01"}]
        state, expired = executor.active_watch_state(ctx)
        self.assertEqual(state["watchlist"], ctx.state["watchlist"])
        self.assertEqual(expired, [])

    def test_distinct_cd_can_be_added_on_same_scan_date(self):
        old = {"type": "watch_add", "date": "2026-12-29", "symbol": "A",
               "level": "daily", "cdDate": "2026-12-21"}
        new = dict(old, cdDate="2026-12-24")
        self.assertNotEqual(writer.idempotent_key(old), writer.idempotent_key(new))
        self.assertEqual(writer.idempotent_key(new), writer.idempotent_key(dict(new)))


if __name__ == "__main__":
    unittest.main()
