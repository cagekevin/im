"""板块比较与筛选缺数契约。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _boot_l2
import sector_metrics

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                "l3-analysis", "trading_system"))
import scanner_expr


class TerminalMetricsTest(unittest.TestCase):
    def test_comparison_detects_changed_universe_with_equal_counts(self):
        days = ["2026-12-%02d" % n for n in range(1, 7)]
        snapshots = [{"date": day, "bySymbol": {"A": {"rs": 80}, "B": {"rs": 70}}}
                     for day in days]
        snapshots[-1]["bySymbol"] = {"A": {"rs": 60}, "C": {"rs": 90}}
        facts = {"A": [{"asOf": day, "close": 10 + i, "chg": 1}
                       for i, day in enumerate(days)]}
        row = sector_metrics.compare({"group": ["A"]}, snapshots, facts)[0]
        self.assertEqual(row["comparisons"]["5"]["universe"], [2, 2])
        self.assertTrue(row["comparisons"]["5"]["coverageChanged"])
        self.assertEqual(row["curveN"], 1)
        self.assertEqual(row["curve"][-1]["n"], 1)

    def test_missing_dates_and_deduplicated_members(self):
        facts = {"A": [{"asOf": "2026-12-01", "close": 10, "chg": 0},
                        {"asOf": "2026-12-02", "close": 12, "chg": 20}],
                 "B": [{"asOf": "2026-12-01", "close": 20, "chg": 0}]}
        snapshots = [{"date": "2026-12-02", "bySymbol": {"A": {"rs": 80}}}]
        row = sector_metrics.compare({"group": ["A", "A", "B"]}, snapshots, facts)[0]
        self.assertEqual((row["total"], row["dailyN"], row["up"]), (2, 1, 1))
        self.assertEqual(row["rs"], 80)
        self.assertIsNone(row["rsHistory"][0]["value"])
        self.assertIsNone(row["changes"]["5"])
        self.assertIsNone(row["returns"]["20"]["value"])

    def test_unknown_filter_is_not_a_match(self):
        expr = {"required": {"conditions": [{"field": "rs_rating", "kind": "range", "min": 80}]}}
        self.assertEqual(scanner_expr.evaluate_with_coverage({}, expr), (False, False))
        self.assertEqual(scanner_expr.evaluate_with_coverage({"rs_rating": 90}, expr), (True, True))


if __name__ == "__main__":
    unittest.main()
