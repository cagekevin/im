"""L1/L2 收口后的接口契约。"""
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "l2-compute"))

import scan


class TestPreparedSeries(unittest.TestCase):
    def test_prepare_preserves_supplied_series(self):
        bars = [{"high": 3, "low": 1, "close": 2}]
        ladder, cd = {"provided": True}, {"provided": True}
        with mock.patch.object(scan.indicators, "ladder", return_value={}) as make_ladder, \
             mock.patch.object(scan.indicators, "cd_signals", return_value={}) as make_cd:
            closes, actual_ladder, _ = scan._prepare(bars, lad=ladder)
            self.assertEqual(closes, [2])
            self.assertIs(actual_ladder, ladder)
            make_ladder.assert_not_called()
            make_cd.assert_called_once_with([2], [3], [1])
            _, _, actual_cd = scan._prepare(bars, cd=cd)
            self.assertIs(actual_cd, cd)
            make_ladder.assert_called_once_with([3], [1])


class TestRsDates(unittest.TestCase):
    def test_history_and_projection_exclude_metadata(self):
        import tempfile
        import l1_out

        with tempfile.TemporaryDirectory() as directory:
            for name in ("2026-12-02.json", "2026-12-01.json",
                         "2026-12-01.json.meta.json", "_state.json"):
                with open(os.path.join(directory, name), "w", encoding="utf-8") as f:
                    f.write("{}")
            with mock.patch.object(l1_out, "rs_history_dir", return_value=directory), \
                 mock.patch.object(l1_out, "rs_dir", return_value=directory):
                expected = ["2026-12-01", "2026-12-02"]
                self.assertEqual(l1_out.rs_history_dates(), expected)
                self.assertEqual(l1_out.rs_dates(), expected)
