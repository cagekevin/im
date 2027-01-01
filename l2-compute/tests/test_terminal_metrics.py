"""板块比较与筛选缺数契约。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _boot_l2
import concept_metrics

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                "l3-analysis", "trading_system"))
import scanner_expr


class TerminalMetricsTest(unittest.TestCase):
    def test_missing_rs_snapshot_keeps_curve_coverage(self):
        days = ["2026-12-%02d" % n for n in range(1, 7)]
        snapshots = [{"date": day, "bySymbol": {"A": {"rs": 80}, "B": {"rs": 70}}}
                     for day in days]
        snapshots[-1]["bySymbol"] = {"A": {"rs": 60}, "C": {"rs": 90}}
        facts = {"A": [{"asOf": day, "close": 10 + i, "chg": 1}
                       for i, day in enumerate(days)]}
        row = concept_metrics.compare({"group": ["A"]}, snapshots, facts)[0]
        self.assertEqual(row["curve"][-1]["n"], 1)
        for dropped in ("members", "rsN", "curveN", "rankCounts"):
            self.assertNotIn(dropped, row)

    def test_missing_dates_and_deduplicated_members(self):
        facts = {"A": [{"asOf": "2026-12-01", "close": 10, "chg": 0},
                        {"asOf": "2026-12-02", "close": 12, "chg": 20}],
                 "B": [{"asOf": "2026-12-01", "close": 20, "chg": 0}]}
        snapshots = [{"date": "2026-12-02", "bySymbol": {"A": {"rs": 80}}}]
        row = concept_metrics.compare({"group": ["A", "A", "B"]}, snapshots, facts)[0]
        self.assertEqual((row["total"], row["dailyN"], row["up"]), (2, 1, 1))
        self.assertEqual(row["rs"], 80)
        self.assertIsNone(row["rsHistory"][0]["value"])
        self.assertIsNone(row["changes"]["5"])
        self.assertIsNone(row["returns"]["20"]["value"])

    def test_benchmark_excess_and_curve_benchmark(self):
        days = ["2026-12-%02d" % n for n in range(1, 22)]
        facts = {"A": [{"asOf": d, "close": 10 + i, "chg": 0}
                       for i, d in enumerate(days)]}
        bench = [{"asOf": d, "close": 100 + i} for i, d in enumerate(days)]
        snapshots = [{"date": days[-1], "bySymbol": {"A": {"rs": 80}}}]
        row = concept_metrics.compare({"X": ["A"], "Y": ["B"]}, snapshots, facts, bench)[0]
        self.assertEqual(row["returns"]["20"]["value"], 200)
        self.assertEqual(row["returns"]["20"]["excess"], 180)
        self.assertIsNone(row["returns"]["60"]["excess"])
        self.assertEqual(row["curveBenchmark"][0], {"date": days[0], "value": 1})
        self.assertAlmostEqual(row["curveBenchmark"][-1]["value"], 1.2)
        self.assertEqual(row["dailyAvg"], 0)
        snap = concept_metrics.benchmark_snapshot(facts, bench)
        self.assertEqual(snap["date"], days[-1])
        self.assertAlmostEqual(snap["returns"]["20"], 20)

    def test_benchmark_date_mismatch_gives_none(self):
        days = ["2026-12-%02d" % n for n in range(1, 22)]
        facts = {"A": [{"asOf": d, "close": 10 + i, "chg": 0} for i, d in enumerate(days)]}
        bench = [{"asOf": d, "close": 100 + i} for i, d in enumerate(days[:-1])]
        snapshots = [{"date": days[-1], "bySymbol": {"A": {"rs": 80}}}]
        row = concept_metrics.compare({"X": ["A"]}, snapshots, facts, bench)[0]
        self.assertIsNotNone(row["returns"]["20"]["value"])
        self.assertIsNone(row["returns"]["20"]["excess"])
        self.assertIsNone(row["curveBenchmark"])
        snap = concept_metrics.benchmark_snapshot(facts, bench)
        self.assertEqual((snap["date"], snap["returns"]["20"]), (None, None))

    def test_rank_and_overlaps(self):
        facts = {"A": [{"asOf": "2026-12-01", "close": 10, "chg": 1}],
                 "B": [{"asOf": "2026-12-01", "close": 10, "chg": -1}],
                 "C": [{"asOf": "2026-12-01", "close": 10, "chg": 0}],
                 "D": [{"asOf": "2026-12-01", "close": 10, "chg": 0}]}
        snapshots = [{"date": "2026-12-01",
                      "bySymbol": {"A": {"rs": 90}, "B": {"rs": 70},
                                   "C": {"rs": 50}, "D": {"rs": 30}}}]
        rows = concept_metrics.compare({"X": ["A", "B"], "Y": ["B", "C"], "Z": ["D"]}, snapshots, facts)
        by_name = {r["name"]: r for r in rows}
        self.assertEqual([by_name[k]["rank"] for k in ("X", "Y", "Z")], [1, 2, 3])
        self.assertEqual(by_name["X"]["overlaps"], [{"name": "Y", "shared": 1, "members": ["B"]}])
        self.assertEqual(by_name["Z"]["overlaps"], [])
        self.assertEqual((by_name["X"]["up"], by_name["X"]["down"], by_name["X"]["dailyAvg"]), (1, 1, 0))

    def test_unknown_filter_is_not_a_match(self):
        expr = {"required": {"conditions": [{"field": "rs_rating", "kind": "range", "min": 80}]}}
        self.assertEqual(scanner_expr.evaluate_with_coverage({}, expr), (False, False))
        self.assertEqual(scanner_expr.evaluate_with_coverage({"rs_rating": 90}, expr), (True, True))


if __name__ == "__main__":
    unittest.main()
