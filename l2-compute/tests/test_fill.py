"""回填/增量：**自己判断走哪条**，不靠人记、不靠临时脚本。

为什么要有这组测试（2026-12-05 用户定）：
"没数据时全量，日常增量"这个判断如果写错，两种失败都是静默的：
  · 判断成"永远全量" → 每天重算整段历史，白烧 CPU，而且看起来数据一直在更新
  · 判断成"永远增量" → 第一次部署没有历史，5 日窗口永远只有 1 根，CD 统计全错

所以判据必须只有一条、且能被测：**看事实表里有没有这只票的历史**。
"""
import os
import sys
import tempfile
import unittest
from unittest import mock

_L2 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _L2)

import _boot_l2  # noqa: E402,F401
import l2_out  # noqa: E402
import scan  # noqa: E402


class TestScanFill(unittest.TestCase):
    """scan_fill 的三种状态：全量 / 增量 / 已最新。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._old = l2_out.facts_path
        l2_out.facts_path = lambda lv, sym: os.path.join(
            self.tmp, "%s-%s.jsonl" % (lv, sym))
        self.addCleanup(lambda: setattr(l2_out, "facts_path", self._old))

    def _write(self, level, symbol, asofs):
        path = l2_out.facts_path(level, symbol)
        with open(path, "w", encoding="utf-8", newline="") as f:
            for a in asofs:
                f.write('{"asOf": "%s"}\n' % a)

    def test_no_history_is_full(self):
        """事实表不存在 → 全量。第一次部署必须走这条，否则永远只有 1 根。"""
        with mock.patch.object(scan.bar_io, "load_bars",
                               return_value=([{"ts": "2026-12-02T16:00:00-05:00"}]
                                             * 200, None)), \
             mock.patch.object(scan, "scan_history",
                               return_value=([1, 2, 3], None)) as full, \
             mock.patch.object(scan, "scan_one",
                               return_value=(9, [], None)) as one:
            facts, mode, gap = scan.scan_fill("US.X", "daily")
        self.assertEqual(mode, "full")
        self.assertEqual(facts, [1, 2, 3])
        self.assertIsNone(gap)
        full.assert_called_once()
        one.assert_not_called()

    def test_new_bar_is_incremental(self):
        """事实表有历史、最新 Bar 更新 → 增量，只算最后一根。"""
        self._write("daily", "US.X", ["2026-12-01T16:00:00-05:00"])
        with mock.patch.object(scan.bar_io, "load_bars",
                               return_value=([{"ts": "2026-12-02T16:00:00-05:00"}]
                                             * 200, None)), \
             mock.patch.object(scan, "scan_history") as full, \
             mock.patch.object(scan, "scan_one",
                               return_value=(7, [], None)) as one:
            facts, mode, gap = scan.scan_fill("US.X", "daily")
        self.assertEqual(mode, "incr")
        self.assertEqual(facts, [7])
        one.assert_called_once()
        full.assert_not_called()

    def test_already_latest_is_skip(self):
        """事实表已到最新 Bar → 什么都不做。重算是浪费，且会掩盖"没更新"。"""
        self._write("daily", "US.X", ["2026-12-02T16:00:00-05:00"])
        with mock.patch.object(scan.bar_io, "load_bars",
                               return_value=([{"ts": "2026-12-02T16:00:00-05:00"}]
                                             * 200, None)), \
             mock.patch.object(scan, "scan_history") as full, \
             mock.patch.object(scan, "scan_one") as one:
            facts, mode, gap = scan.scan_fill("US.X", "daily")
        self.assertEqual(mode, "skip")
        self.assertEqual(facts, [])
        one.assert_not_called()
        full.assert_not_called()


class TestLastAsofTakesMax(unittest.TestCase):
    """`last_asof` 必须取**最大值**，不是文件最后一行。

    为什么（2026-12-05 踩过）：
    回填顺序不保证时间顺序——先补旧数据、后来补新数据，最后一行可能更早。
    取"最后一行"会让增量判断永远认为有缺口，每天把整段历史重算一遍，
    而且从外面看"数据一直在更新"，看不出错。
    """

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._old = l2_out.facts_path
        l2_out.facts_path = lambda lv, sym: os.path.join(self.tmp, "x.jsonl")
        self.addCleanup(lambda: setattr(l2_out, "facts_path", self._old))

    def test_max_not_last_line(self):
        path = l2_out.facts_path("daily", "US.X")
        with open(path, "w", encoding="utf-8", newline="") as f:
            # 故意乱序：最大值在中间
            f.write('{"asOf": "2026-12-01T16:00:00-05:00"}\n')
            f.write('{"asOf": "2026-12-04T16:00:00-05:00"}\n')
            f.write('{"asOf": "2026-12-03T16:00:00-05:00"}\n')
        self.assertEqual(l2_out.last_asof("daily", "US.X"),
                         "2026-12-04T16:00:00-05:00")

    def test_missing_file_is_none(self):
        self.assertIsNone(l2_out.last_asof("daily", "US.NOPE"))


class TestFactLevels(unittest.TestCase):
    """`fact_levels()` 是"我算过哪些周期"的事实，供共振数周期用。"""

    def test_reads_directory_not_config(self):
        levels = l2_out.fact_levels()
        self.assertIsInstance(levels, dict)
        # 有数据就必须有目录，且计数为正
        for lv, n in levels.items():
            self.assertGreater(n, 0, "%s 计到 0 只就不该出现在结果里" % lv)


if __name__ == "__main__":
    unittest.main()
