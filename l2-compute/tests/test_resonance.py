"""多周期共振：并列计数。

口径（2026-12-05 用户定）：
    共振级 = 有几个周期在窗口内出过同方向 CD。
    不是"从大级别起算连续命中几层"。
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import resonance


class TestCounting(unittest.TestCase):

    def test_single_level(self):
        n, _ = resonance.count({"daily": True})
        self.assertEqual(n, 1)

    def test_three_levels(self):
        n, _ = resonance.count({"daily": True, "4h": True, "2h": True})
        self.assertEqual(n, 3)

    def test_big_level_absent_does_not_block(self):
        """周线没命中，不该让日线+4h 的共振变成 0。

        这是口径的核心：并列计数，没有层级过滤。
        """
        n, _ = resonance.count({"daily": True, "4h": True})
        self.assertEqual(n, 2)

    def test_all_five(self):
        n, _ = resonance.count({lv: True for lv in resonance.DEFAULT_LEVELS})
        self.assertEqual(n, 5)

    def test_zero_when_nothing(self):
        n, chain = resonance.count({})
        self.assertEqual(n, 0)
        self.assertEqual(len(chain), len(resonance.DEFAULT_LEVELS))

    def test_chain_records_every_level(self):
        """chain 要能说出"哪几个周期在共振"，不是只给个数。"""
        _, chain = resonance.count({"weekly": True, "2h": True})
        hit = [c["level"] for c in chain if c["hit"]]
        self.assertEqual(hit, ["weekly", "2h"])


if __name__ == "__main__":
    unittest.main()
