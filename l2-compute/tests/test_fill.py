"""回填/增量：**自己判断走哪条**，不靠人记、不靠临时脚本。

为什么要有这组测试（2026-12-05 用户定）：
"没数据时全量，日常增量"这个判断如果写错，两种失败都是静默的：
  · 判断成"永远全量" → 每天重算整段历史，白烧 CPU，而且看起来数据一直在更新
  · 判断成"永远增量" → 第一次部署没有历史，5 日窗口永远只有 1 根，CD 统计全错

所以判据必须只有一条、且能被测：**看事实表里有没有这只票的历史**。
"""
import json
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
        """写完整 schema 的行。CORE_FIELDS 从 Fact 派生，加字段后测试自动跟着变。"""
        path = l2_out.facts_path(level, symbol)
        with open(path, "w", encoding="utf-8", newline="") as f:
            for a in asofs:
                row = {k: None for k in l2_out.CORE_FIELDS}
                row["asOf"] = a
                f.write(json.dumps(row) + "\n")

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


class TestSchemaAutoRebuild(unittest.TestCase):
    """老事实表缺 core 字段 → 自动重建，不认具体字段名。

    2026-12-05：chg 是后加的 core 字段，老表全是 None。
    当时的临时做法是写 patch_missing_chg()——以后每加一个字段就得再写一遍补丁，
    而且忘了写就静默显示空值。这里钉住通用机制：**任何** core 字段缺了
    都走同一条路，加字段不需要改这段代码。
    """

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._old = l2_out.facts_path
        l2_out.facts_path = lambda lv, sym: os.path.join(
            self.tmp, "%s-%s.jsonl" % (lv, sym))
        self.addCleanup(lambda: setattr(l2_out, "facts_path", self._old))

    def _write_old(self, asof, drop=()):
        row = {k: None for k in l2_out.CORE_FIELDS}
        row["asOf"] = asof
        for k in drop:
            row.pop(k, None)
        with open(l2_out.facts_path("daily", "US.X"), "w",
                  encoding="utf-8", newline="") as f:
            f.write(json.dumps(row) + "\n")

    def _fact(self, asof, chg):
        kw = {k: 0 for k in l2_out.CORE_FIELDS}
        kw.update(symbol="US.X", level="daily", asOf=asof,
                  chg=chg, blueOverYellow=True)
        return l2_out.Fact(**kw)

    def test_every_core_field_is_checked(self):
        """CORE_FIELDS 里少哪个都能查出来——以后加字段不用改测试。"""
        for field in l2_out.CORE_FIELDS:
            if field == "asOf":
                continue          # asOf 是主键，删了就没有"最新"这回事
            with self.subTest(field=field):
                self._write_old("2026-12-04T16:00:00-05:00", drop=(field,))
                self.assertIn(field, l2_out.facts_state("daily", "US.X")[1])

    def test_old_schema_forces_rebuild_even_if_asof_is_latest(self):
        """asOf 已最新但 schema 旧 → 仍要重建，否则新字段永远补不上。"""
        self._write_old("2026-12-05T16:00:00-05:00", drop=("chg",))
        with mock.patch.object(scan.bar_io, "load_bars",
                               return_value=([{"ts": "2026-12-05T16:00:00-05:00"}]
                                             * 200, None)), \
             mock.patch.object(scan, "scan_history",
                               return_value=([1, 2, 3], None)) as full, \
             mock.patch.object(scan, "scan_one") as one:
            facts, mode, gap = scan.scan_fill("US.X", "daily")
        self.assertEqual(mode, "rebuild")
        self.assertEqual(facts, [1, 2, 3])
        full.assert_called_once()
        one.assert_not_called()

    def test_rebuild_replaces_whole_file(self):
        """重建 = 整表替换：老行被换掉，新行带全部 core 字段，按 asOf 有序。"""
        self._write_old("2026-12-04T16:00:00-05:00", drop=("chg",))
        facts = [self._fact("2026-12-05T16:00:00-05:00", 2.5),
                 self._fact("2026-12-04T16:00:00-05:00", 1.5)]
        with mock.patch.object(scan, "scan_fill",
                               return_value=(facts, "rebuild", None)):
            r = scan.fill("daily", ["US.X"])

        self.assertEqual(r["rebuild"], ["US.X"])
        self.assertEqual(r["written"], 2)
        rows = l2_out._rows_of("daily", "US.X")
        self.assertEqual(len(rows), 2, "整表替换，不能留下旧行")
        self.assertEqual([x["asOf"] for x in rows],
                         ["2026-12-04T16:00:00-05:00",
                          "2026-12-05T16:00:00-05:00"])
        self.assertEqual([x["chg"] for x in rows], [1.5, 2.5])
        self.assertEqual(l2_out.facts_state("daily", "US.X")[1], frozenset())

    def test_latest_schema_is_not_rebuilt(self):
        """完整 schema + 已是最新 → skip。不能每次点扫描都重建整张表。"""
        self._write_old("2026-12-05T16:00:00-05:00")
        with mock.patch.object(scan.bar_io, "load_bars",
                               return_value=([{"ts": "2026-12-05T16:00:00-05:00"}]
                                             * 200, None)), \
             mock.patch.object(scan, "scan_history") as full, \
             mock.patch.object(scan, "scan_one") as one:
            facts, mode, gap = scan.scan_fill("US.X", "daily")
        self.assertEqual(mode, "skip")
        self.assertEqual(facts, [])
        full.assert_not_called()
        one.assert_not_called()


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


class TestHistoryMatchesOneBar(unittest.TestCase):
    """**历史回填的第 i 根 == 只算第 i 根。**

    这是 `scan_history` 敢不切片的依据：梯子和 CD 是因果序列，
    第 i 项只依赖第 i 根及之前，所以 `lad[k][i]` 就是"截至第 i 根的值"。
    一旦有人把某个指标改成"依赖未来"（居中均线、后视窗口），这条会红——
    那时历史回填就不能再取下标了。
    """

    def test_last_history_row_equals_scan_one(self):
        import bars as bar_io
        sym = "US.SPY"
        bars, gap = bar_io.load_bars(sym, "daily")
        if gap or len(bars) < scan.MIN_BARS:
            self.skipTest("本机没有足够的日线数据")
        facts, gap = scan.scan_history(sym, "daily")
        self.assertIsNone(gap)
        one, _sigs, gap = scan.scan_one(sym, "daily")
        self.assertIsNone(gap)
        self.assertEqual(facts[-1], one,
                         "历史回填的最后一根必须等于只算这一根的结果")

    def test_optional_metrics_only_look_at_tail(self):
        """可选指标只看尾部窗口，所以传尾 250 根和传全历史必须一致。"""
        import bars as bar_io
        bars, gap = bar_io.load_bars("US.SPY", "daily")
        if gap or len(bars) < 300:
            self.skipTest("本机没有足够的日线数据")
        i = len(bars) - 1
        tail = [b["close"] for b in bars][-250:]
        full = [b["close"] for b in bars]
        self.assertEqual(scan.optional_metrics(tail, full[-1], 1.0),
                         scan.optional_metrics(full, full[-1], 1.0))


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
