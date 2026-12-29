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

    def _bars(self, n=100):
        """n 根递增的 Bar。ts 必须各不相同，否则测不出"补了哪几根"。"""
        import datetime

        out = []
        for k in range(n):
            d = datetime.date(2026, 1, 1) + datetime.timedelta(days=k)
            out.append({"ts": d.isoformat() + "T16:00:00-05:00",
                        "open": 100.0 + k, "high": 101.0 + k,
                        "low": 99.0 + k, "close": 100.5 + k,
                        "volume": 1000 + k})
        return out

    def test_new_bar_is_incremental(self):
        """事实表有历史、K 线更新 → 增量，**补 latest 之后的每一根**。"""
        bars = self._bars(100)
        self._write("daily", "US.X", [bars[89]["ts"]])
        with mock.patch.object(scan.bar_io, "load_bars",
                               return_value=(bars, None)), \
             mock.patch.object(scan, "scan_history") as full, \
             mock.patch.object(scan, "scan_one") as one:
            facts, mode, gap = scan.scan_fill("US.X", "daily")
        self.assertEqual(mode, "incr")
        self.assertIsNone(gap)
        self.assertEqual([f.asOf for f in facts],
                         [b["ts"] for b in bars[90:]])
        full.assert_not_called()
        one.assert_not_called()

    def test_eight_bar_gap_is_fully_backfilled(self):
        """关机 4 小时补回 8 根 → 每一根都进事实表，不是只补最后一根。

        这是本计划存在的理由。只补最后一根时，这里会只有 1 行，
        而且因为"最新一根"是对的，整条链路不会报任何错。
        """
        bars = self._bars(100)
        self._write("daily", "US.X", [bars[90]["ts"]])   # 表停在 9 根前
        with mock.patch.object(scan.bar_io, "load_bars",
                               return_value=(bars, None)):
            r = scan.fill("daily", ["US.X"])

        self.assertEqual(r["incr"], ["US.X"])
        self.assertEqual(r["written"], 9)
        asofs = sorted(x["asOf"] for x in l2_out.read_fact_rows("daily", "US.X"))
        self.assertEqual(len(asofs), 10, "缺口里每一根都要在表里")
        self.assertEqual(asofs, [b["ts"] for b in bars[90:]])

    def test_same_asof_recomputes_last_bar(self):
        """asOf 相同 → 重算最后一根覆盖，不再 skip。

        周线的 asOf 固定在周一，OHLC 随日线走；skip 会把周中旧快照当最终事实。
        判据只有 asOf，不比内容——拉最新的就一定对。
        """
        bars = self._bars(100)
        self._write("daily", "US.X", [bars[-1]["ts"]])
        with mock.patch.object(scan.bar_io, "load_bars",
                               return_value=(bars, None)), \
             mock.patch.object(scan, "scan_history") as full:
            facts, mode, gap = scan.scan_fill("US.X", "daily")
        self.assertEqual(mode, "incr")
        self.assertEqual(len(facts), 1, "只重算最后一根，不动历史")
        self.assertEqual(facts[0].asOf, bars[-1]["ts"])
        full.assert_not_called()

    def test_newer_fact_table_is_skip(self):
        """事实表比 K 线还新（K 线回退）→ skip，不许把表写回去。"""
        bars = self._bars(100)
        self._write("daily", "US.X", ["2027-01-01T16:00:00-05:00"])
        with mock.patch.object(scan.bar_io, "load_bars",
                               return_value=(bars, None)), \
             mock.patch.object(scan, "scan_history") as full, \
             mock.patch.object(scan, "scan_one") as one:
            facts, mode, gap = scan.scan_fill("US.X", "daily")
        self.assertEqual(mode, "skip")
        self.assertEqual(facts, [])
        one.assert_not_called()
        full.assert_not_called()

    def test_same_asof_overwrites_old_row_only(self):
        """同 asOf 覆盖那一行，历史行原样保留，行数不变。"""
        old_ts = "2026-11-30T16:00:00-05:00"
        ts = "2026-12-07T16:00:00-05:00"
        path = l2_out.facts_path("weekly", "US.X")
        with open(path, "w", encoding="utf-8", newline="") as f:
            for a, close in ((old_ts, 35.21), (ts, 37.61)):
                row = {k: None for k in l2_out.CORE_FIELDS}
                row.update(asOf=a, close=close)
                f.write(json.dumps(row) + "\n")

        kw = {k: 0 for k in l2_out.CORE_FIELDS}
        kw.update(symbol="US.X", level="weekly", asOf=ts, close=37.98)
        self.assertEqual(l2_out.append_facts([l2_out.Fact(**kw)]), 1)

        rows = l2_out.read_fact_rows("weekly", "US.X")
        self.assertEqual(len(rows), 2, "同一根 Bar 仍然只有一行")
        by_asof = {r["asOf"]: r for r in rows}
        self.assertEqual(by_asof[ts]["close"], 37.98)
        self.assertEqual(by_asof[old_ts]["close"], 35.21, "历史行不许被改")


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
        rows = l2_out.read_fact_rows("daily", "US.X")
        self.assertEqual(len(rows), 2, "整表替换，不能留下旧行")
        self.assertEqual([x["asOf"] for x in rows],
                         ["2026-12-04T16:00:00-05:00",
                          "2026-12-05T16:00:00-05:00"])
        self.assertEqual([x["chg"] for x in rows], [1.5, 2.5])
        self.assertEqual(l2_out.facts_state("daily", "US.X")[1], frozenset())

    def test_latest_schema_is_not_rebuilt(self):
        """完整 schema + 已是最新 → 只重算最后一根，不重建整张表。"""
        ts = "2026-12-05T16:00:00-05:00"
        self._write_old(ts)
        bars = [{"ts": ts, "open": 1.0, "high": 2.0,
                 "low": 0.5, "close": 1.5, "volume": 1000}] * 200
        with mock.patch.object(scan.bar_io, "load_bars",
                               return_value=(bars, None)), \
             mock.patch.object(scan, "scan_history") as full:
            facts, mode, gap = scan.scan_fill("US.X", "daily")
        self.assertEqual(mode, "incr")
        self.assertEqual(len(facts), 1)
        full.assert_not_called(), "不能重建整张表"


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


class TestDistanceBaseByPosition(unittest.TestCase):
    """distBlueUpper 的基准按 position 二选一：站上看上沿，其余看下沿。

    字段名沿用历史名，但口径不是"一律距上沿"。这三个断言挡住口径回退——
    改回一律上沿，带内/跌破两例会红。
    """

    UPPER, LOWER = 11.0, 9.0

    def _dist(self, close, position):
        return scan.optional_metrics([close] * 30, close, self.UPPER,
                                      self.LOWER, position)["distBlueUpper"]

    def test_above_uses_upper(self):
        close = 12.0                       # > upper → 站上
        self.assertEqual(self._dist(close, 2), round((close - 11.0) / 11.0 * 100, 2))
        self.assertGreater(self._dist(close, 2), 0, "站上=在参考沿上方，应为正")

    def test_inside_uses_lower(self):
        close = 10.0                       # lower < close < upper → 带内
        self.assertEqual(self._dist(close, 1), round((close - 9.0) / 9.0 * 100, 2))
        self.assertGreater(self._dist(close, 1), 0, "带内=在下沿上方，应为正")

    def test_below_uses_lower_negative(self):
        close = 8.0                        # < lower → 跌破
        self.assertEqual(self._dist(close, 0), round((close - 9.0) / 9.0 * 100, 2))
        self.assertLess(self._dist(close, 0), 0, "跌破=在下沿下方，应为负")


class TestFactLevels(unittest.TestCase):
    """`fact_levels()` 是"我算过哪些周期"的事实，供共振数周期用。"""

    def test_reads_directory_not_config(self):
        levels = l2_out.fact_levels()
        self.assertIsInstance(levels, dict)
        # 有数据就必须有目录，且计数为正
        for lv, n in levels.items():
            self.assertGreater(n, 0, "%s 计到 0 只就不该出现在结果里" % lv)


class TestWeekClamp(unittest.TestCase):
    """周线的 asOf 不许是未来时刻。

    富途的周线 time_key 是"这一周的标记"，进行中的周会被标到本周还没到的那天，
    再统一设成 16:00 就成了未来时刻——它会提前占住 5 日窗口和 CD。
    不用去实测富途，用日线（当天确定收盘的那根）做上限。
    """

    def _week(self, ts, close=1.5):
        return [{"ts": ts, "open": 1.0, "high": 2.0, "low": 0.5, "close": close}]

    def test_in_progress_week_is_clamped(self):
        import bars as bar_io
        out = bar_io.clamp_week(self._week("2026-12-04T16:00:00-05:00"),
                                "2026-12-02T16:00:00-05:00")
        self.assertEqual(out[-1]["ts"], "2026-12-02T16:00:00-05:00")
        self.assertEqual(out[-1]["close"], 1.5, "OHLC 是真实走势，只改 asOf")

    def test_finished_week_untouched(self):
        import bars as bar_io
        out = bar_io.clamp_week(self._week("2026-12-04T16:00:00-05:00"),
                                "2026-12-04T16:00:00-05:00")
        self.assertEqual(out[0]["ts"], "2026-12-04T16:00:00-05:00")

    def test_no_daily_keeps_week(self):
        import bars as bar_io
        w = self._week("2026-12-04T16:00:00-05:00")
        self.assertEqual(bar_io.clamp_week(w, None), w)


class TestEtTimezone(unittest.TestCase):
    """美东偏移用系统时区库（公开规则），不按月猜。"""

    def test_dst_edges(self):
        import datetime

        import timeutil
        cases = [
            (datetime.datetime(2026, 3, 5, 12, tzinfo=datetime.timezone.utc), -5),
            (datetime.datetime(2026, 7, 5, 12, tzinfo=datetime.timezone.utc), -4),
        ]
        for utc, want in cases:
            with self.subTest(utc=utc):
                offset = utc.astimezone(timeutil.et_tz()).utcoffset()
                self.assertEqual(offset, datetime.timedelta(hours=want))


class TestShortHistoryStillProducesFacts(unittest.TestCase):
    """历史不足 MIN_BARS 也要出事实（有多少算多少），不再整只票不出数。

    真实场景：PLTR 的周线由 370 根日线聚合出 77 根，曾经因为 <90 直接
    `low_bars:77`，页面上永远"没有周线"。MIN_BARS 只是预热长度，不是准入。
    """

    def _bars(self, n):
        import datetime
        out = []
        for k in range(n):
            d = datetime.date(2026, 1, 1) + datetime.timedelta(days=k)
            out.append({"ts": d.isoformat() + "T16:00:00-05:00",
                        "open": 100.0 + k, "high": 101.0 + k,
                        "low": 99.0 + k, "close": 100.5 + k})
        return out

    def test_scan_history_below_min_bars_returns_all_bars(self):
        bars = self._bars(scan.MIN_BARS - 13)
        with mock.patch.object(scan.bar_io, "load_bars",
                               return_value=(bars, None)):
            facts, gap = scan.scan_history("US.X", "weekly")
        self.assertIsNone(gap)
        self.assertEqual(len(facts), len(bars), "短历史没有可跳的预热段，整段都要写")
        self.assertEqual(facts[0].asOf, bars[0]["ts"])
        self.assertEqual(facts[-1].asOf, bars[-1]["ts"])

    def test_scan_one_below_min_bars_returns_fact(self):
        bars = self._bars(scan.MIN_BARS - 13)
        with mock.patch.object(scan.bar_io, "load_bars",
                               return_value=(bars, None)):
            fact, _signals, gap = scan.scan_one("US.X", "daily")
        self.assertIsNone(gap)
        self.assertIsNotNone(fact)
        self.assertEqual(fact.asOf, bars[-1]["ts"])


class TestShortHistoryBackfillsOldTable(unittest.TestCase):
    """旧规则留下的"只有末尾一根"的短历史表，增量时会自动补齐，不用删表重建。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._old = l2_out.facts_path
        l2_out.facts_path = lambda lv, sym: os.path.join(
            self.tmp, "%s-%s.jsonl" % (lv, sym))
        self.addCleanup(lambda: setattr(l2_out, "facts_path", self._old))

    def _bars(self, n):
        import datetime
        out = []
        for k in range(n):
            d = datetime.date(2026, 1, 1) + datetime.timedelta(days=k)
            out.append({"ts": d.isoformat() + "T16:00:00-05:00",
                        "open": 100.0 + k, "high": 101.0 + k,
                        "low": 99.0 + k, "close": 100.5 + k})
        return out

    def test_incremental_fill_repairs_one_row_table(self):
        bars = self._bars(scan.MIN_BARS - 13)
        path = l2_out.facts_path("daily", "US.X")
        row = {k: None for k in l2_out.CORE_FIELDS}
        row["asOf"] = bars[-1]["ts"]
        with open(path, "w", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")

        with mock.patch.object(scan.bar_io, "load_bars",
                               return_value=(bars, None)):
            r = scan.fill("daily", ["US.X"])

        with open(path, encoding="utf-8") as f:
            written = [json.loads(line) for line in f if line.strip()]
        self.assertEqual(len(written), len(bars),
                         "增量要把缺的前面几根补回来，而不是永远只留 1 根")
        self.assertIn("US.X", r["incr"])


if __name__ == "__main__":
    unittest.main()
