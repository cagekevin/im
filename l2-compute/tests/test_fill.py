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


def _open_fact_write(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return open(path, "w", encoding="utf-8", newline="")


def _read_text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class TestScanFill(unittest.TestCase):
    """scan_fill 的三种状态：全量 / 增量 / 已最新。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._old_root = l2_out.FACTS_ROOT
        l2_out.FACTS_ROOT = self.tmp
        self.addCleanup(lambda: setattr(l2_out, "FACTS_ROOT", self._old_root))

    def _write(self, level, symbol, asofs):
        """写完整 schema 的行。CORE_FIELDS 从 Fact 派生，加字段后测试自动跟着变。"""
        path = l2_out.facts_path(level, symbol)
        with _open_fact_write(path) as f:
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

    def test_same_asof_is_skip_without_rewrite(self):
        """asOf 相同 → 幂等跳过，不再重算覆盖（PLAN-40 I2）。"""
        bars = self._bars(100)
        self._write("daily", "US.X", [bars[-1]["ts"]])
        with mock.patch.object(scan.bar_io, "load_bars",
                               return_value=(bars, None)), \
             mock.patch.object(scan, "scan_history") as full:
            facts, mode, gap = scan.scan_fill("US.X", "daily")
        self.assertEqual(mode, "skip")
        self.assertEqual(facts, [])
        full.assert_not_called()

    def test_newer_fact_table_is_skip(self):
        """日线事实表比 K 线还新（K 线回退）→ skip，不许把表写回去。"""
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

    def test_same_or_older_asof_write_is_conflict(self):
        """事实表只追加：重复/旧 asOf 写入是冲突，文件内容原样不动。"""
        old_ts = "2026-11-30T16:00:00-05:00"
        ts = "2026-12-07T16:00:00-05:00"
        path = l2_out.facts_path("weekly", "US.X")
        with _open_fact_write(path) as f:
            for a, close in ((old_ts, 35.21), (ts, 37.61)):
                row = {k: None for k in l2_out.CORE_FIELDS}
                row.update(asOf=a, close=close)
                f.write(json.dumps(row) + "\n")
        before = _read_text(path)

        for bad_ts in (ts, old_ts):
            kw = {k: 0 for k in l2_out.CORE_FIELDS}
            kw.update(symbol="US.X", level="weekly", asOf=bad_ts, close=99.0)
            with self.subTest(asOf=bad_ts), self.assertRaises(l2_out.FactWriteConflict):
                l2_out.append_facts([l2_out.Fact(**kw)])
        self.assertEqual(_read_text(path), before,
                         "冲突不能写半截文件")

    def test_strictly_newer_asof_appends(self):
        ts = "2026-12-07T16:00:00-05:00"
        newer = "2026-12-14T16:00:00-05:00"
        path = l2_out.facts_path("weekly", "US.X")
        kw = {k: 0 for k in l2_out.CORE_FIELDS}
        kw.update(symbol="US.X", level="weekly", asOf=ts, close=37.61)
        l2_out.append_facts([l2_out.Fact(**kw)])
        kw.update(asOf=newer, close=38.0)
        self.assertEqual(l2_out.append_facts([l2_out.Fact(**kw)]), 1)
        rows = l2_out.read_fact_rows("weekly", "US.X")
        self.assertEqual([r["asOf"] for r in rows], [ts, newer])
        self.assertEqual(rows[-1]["close"], 38.0)


class TestSingleWriteEntry(unittest.TestCase):
    """事实表只有一个公开写入口：只收 Fact 批次，没有行表写入和 replace 开关。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._old_root = l2_out.FACTS_ROOT
        l2_out.FACTS_ROOT = self.tmp
        self.addCleanup(lambda: setattr(l2_out, "FACTS_ROOT", self._old_root))

    def test_only_fact_append_is_public_writer(self):
        import inspect
        self.assertFalse(hasattr(l2_out, "write_facts"))
        self.assertFalse(hasattr(l2_out, "merge_fact_rows"))
        self.assertEqual(list(inspect.signature(l2_out.append_facts).parameters),
                         ["facts"])

    def _fact(self, sym, asof, close=1.0):
        kw = {k: 0 for k in l2_out.CORE_FIELDS}
        kw.update(symbol=sym, level="daily", asOf=asof, close=close)
        return l2_out.Fact(**kw)

    def test_conflict_rejects_whole_batch_before_any_write(self):
        ts0 = "2026-12-04T16:00:00-05:00"
        ts1 = "2026-12-05T16:00:00-05:00"
        paths = {}
        for sym, ts in (("US.A", ts0), ("US.B", ts1)):
            path = l2_out.facts_path("daily", sym)
            row = {k: None for k in l2_out.CORE_FIELDS}
            row.update(asOf=ts, close=1.0)
            with _open_fact_write(path) as f:
                f.write(json.dumps(row) + "\n")
            paths[sym] = (path, _read_text(path))
        batch = [self._fact("US.A", ts1), self._fact("US.B", ts1)]
        with self.assertRaises(l2_out.FactWriteConflict):
            l2_out.append_facts(batch)
        for sym, (path, before) in paths.items():
            with self.subTest(sym=sym):
                self.assertEqual(_read_text(path), before)


class TestSchemaMismatchIsGap(unittest.TestCase):
    """老事实表缺 core 字段 → 报缺，不自动重建、不改写。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._old_root = l2_out.FACTS_ROOT
        l2_out.FACTS_ROOT = self.tmp
        self.addCleanup(lambda: setattr(l2_out, "FACTS_ROOT", self._old_root))

    def _write_old(self, asof, drop=()):
        row = {k: None for k in l2_out.CORE_FIELDS}
        row["asOf"] = asof
        for k in drop:
            row.pop(k, None)
        with _open_fact_write(l2_out.facts_path("daily", "US.X")) as f:
            f.write(json.dumps(row) + "\n")

    def test_every_core_field_is_checked(self):
        """CORE_FIELDS 里少哪个都能查出来——以后加字段不用改测试。"""
        for field in l2_out.CORE_FIELDS:
            if field == "asOf":
                continue          # asOf 是主键，删了就没有"最新"这回事
            with self.subTest(field=field):
                self._write_old("2026-12-04T16:00:00-05:00", drop=(field,))
                self.assertIn(field, l2_out.facts_state("daily", "US.X")[1])

    def test_old_schema_is_gap_even_if_asof_is_latest(self):
        """asOf 已最新但 schema 旧 → 报 schema_old 缺口，不重算、不改写。"""
        self._write_old("2026-12-05T16:00:00-05:00", drop=("chg",))
        path = l2_out.facts_path("daily", "US.X")
        before = _read_text(path)
        with mock.patch.object(scan.bar_io, "load_bars",
                               return_value=([{"ts": "2026-12-05T16:00:00-05:00"}],
                                             None)), \
             mock.patch.object(scan, "scan_history") as full, \
             mock.patch.object(scan, "scan_one") as one:
            facts, mode, gap = scan.scan_fill("US.X", "daily")
        self.assertEqual(mode, "none")
        self.assertEqual(facts, [])
        self.assertTrue(gap.startswith("schema_old:"))
        self.assertIn("chg", gap)
        full.assert_not_called()
        one.assert_not_called()
        self.assertEqual(_read_text(path), before,
                         "缺 schema 不能写文件")

    def test_fill_reports_schema_gap_and_leaves_file_unchanged(self):
        """scan.fill 把 schema_old 放进 gap，不写入、不重建。"""
        self._write_old("2026-12-04T16:00:00-05:00", drop=("chg",))
        path = l2_out.facts_path("daily", "US.X")
        before = _read_text(path)
        with mock.patch.object(scan.bar_io, "load_bars",
                               return_value=([{"ts": "2026-12-05T16:00:00-05:00"}],
                                             None)), \
             mock.patch.object(scan, "scan_history") as full:
            r = scan.fill("daily", ["US.X"])

        self.assertTrue(r["gap"]["US.X"].startswith("schema_old:"))
        self.assertEqual(r["written"], 0)
        self.assertEqual(r["full"], [])
        self.assertEqual(r["incr"], [])
        full.assert_not_called()
        self.assertEqual(_read_text(path), before)

    def test_latest_schema_is_not_rebuilt(self):
        """完整 schema + 已是最新 → 幂等跳过，不改写整张表。"""
        ts = "2026-12-05T16:00:00-05:00"
        row = {k: 0 for k in l2_out.CORE_FIELDS}
        row.update(asOf=ts, bars=200)
        for name in __import__("metrics").ENABLED:
            row[name] = 1
        with _open_fact_write(l2_out.facts_path("daily", "US.X")) as f:
            f.write(json.dumps(row) + "\n")
        bars = [{"ts": ts, "open": 1.0, "high": 2.0,
                 "low": 0.5, "close": 1.5, "volume": 1000}] * 200
        with mock.patch.object(scan.bar_io, "load_bars",
                               return_value=(bars, None)), \
             mock.patch.object(scan, "scan_history") as full:
            facts, mode, gap = scan.scan_fill("US.X", "daily")
        self.assertEqual(mode, "skip")
        self.assertEqual(facts, [])
        full.assert_not_called()

    def test_missing_enabled_optional_metric_is_gap(self):
        """旧表有 core 但缺启用中的逐 Bar 指标 → 报缺口，不当成无信号、不重建。"""
        ts = "2026-12-05T16:00:00-05:00"
        row = {k: 0 for k in l2_out.CORE_FIELDS}
        row.update(asOf=ts, bars=300)
        # 除 perf_week 外的无条件指标都写全；条件形态零命中可以不存在
        import metrics as metrics_mod
        for name in metrics_mod.ENABLED:
            if name not in metrics_mod.CONDITIONAL and name != "perf_week":
                row[name] = 1
        with _open_fact_write(l2_out.facts_path("daily", "US.X")) as f:
            f.write(json.dumps(row) + "\n")
        latest, missing, _count = l2_out.facts_state("daily", "US.X")
        self.assertEqual(latest, ts)
        self.assertIn("perf_week", missing)
        bars = [{"ts": ts, "open": 1.0, "high": 2.0,
                 "low": 0.5, "close": 1.5}] * 300
        with mock.patch.object(scan.bar_io, "load_bars",
                               return_value=(bars, None)), \
             mock.patch.object(scan, "scan_history") as full:
            facts, mode, gap = scan.scan_fill("US.X", "daily")
        self.assertEqual(mode, "none")
        self.assertEqual(facts, [])
        self.assertTrue(gap.startswith("schema_old:"))
        self.assertIn("perf_week", gap)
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
        self._old_root = l2_out.FACTS_ROOT
        l2_out.FACTS_ROOT = self.tmp
        self.addCleanup(lambda: setattr(l2_out, "FACTS_ROOT", self._old_root))

    def test_max_not_last_line(self):
        path = l2_out.facts_path("daily", "US.X")
        with _open_fact_write(path) as f:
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

    def test_scan_history_rows_pass_facts_state_schema(self):
        """可选指标按完整源 Bar 序号判断 min_bars，生成结果必须通过 facts_state。"""
        bars = [{"ts": "t%03d" % i,
                 "open": 100.0 + i * 0.1,
                 "high": 101.0 + i * 0.1,
                 "low": 99.0 + i * 0.1,
                 "close": 100.5 + i * 0.1}
                for i in range(300)]
        facts, gap = scan.scan_history("US.X", "daily", bars=bars)
        self.assertIsNone(gap)
        rows = [l2_out._row(f) for f in facts]
        self.assertEqual(rows[0]["bars"], scan.MIN_BARS)
        self.assertEqual(rows[-1]["bars"], 300)
        _latest, missing, count = l2_out.facts_state("daily", "US.X", rows=rows)
        self.assertEqual(count, 300 - scan.MIN_BARS + 1)
        self.assertEqual(missing, frozenset(),
                         "第 252 根起就该有 52 周字段，不能被预热切片拖后 89 根")

    def _metric_fixture(self):
        """260 根：上涨 → 回踩 → 再上涨，最后一根高开低走（同时命中两种形态）。"""
        bars, prev = [], 100.0
        for i in range(260):
            ts = "2025-%s" % i  # 只需递增且互不相同；指标不解析 ts
            if i < 150:
                c, o = 100.0 + i * 0.8, prev
                h, l = c + 1.0, c - 1.0
            elif i < 168:
                c, o = 219.2 - (i - 149) * 1.3, prev
                h, l = c + 1.2, c - 1.2
            else:
                c, o = 194.6 + (i - 168) * 0.9, prev
                h, l = c + 1.0, c - 1.0
            if i == 259:
                o = prev * 1.03
                h, l = o + 1.0, o - 4.0
                c = l + 0.6
            bars.append({"ts": ts, "open": o, "high": h, "low": l, "close": c})
            prev = c
        return bars

    def test_metric_series_matches_legacy_formula_and_is_causal(self):
        """逐 Bar 列与旧指标函数同公式；前缀计算不得偷看后面的 Bar。"""
        import indicators
        bars = self._metric_fixture()
        row = scan.optional_metrics("daily", bars)[-1]
        closes = [b["close"] for b in bars]
        highs = [b["high"] for b in bars]
        lows = [b["low"] for b in bars]
        opens = [b["open"] for b in bars]
        facts = [dict(b) for b in bars]
        self.assertAlmostEqual(row["perf_week"], indicators.return_over_n(closes, 5))
        self.assertAlmostEqual(row["perf_month"], indicators.return_over_n(closes, 21))
        self.assertAlmostEqual(row["perf_3m"], indicators.return_over_n(closes, 63))
        self.assertAlmostEqual(row["perf_6m"], indicators.return_over_n(closes, 126))
        self.assertAlmostEqual(row["ema_10_distance"],
                               indicators.ema_distance_series(closes, 10)[-1])
        self.assertAlmostEqual(row["ema_20_distance"],
                               indicators.ema_distance_series(closes, 20)[-1])
        self.assertAlmostEqual(row["ema_50_distance"],
                               indicators.ema_distance_series(closes, 50)[-1])
        self.assertAlmostEqual(row["se_atr14_pct"],
                               indicators.atr_pct_series(highs, lows, closes, 14)[-1])
        hi_d, lo_d = indicators.high_low_distance_series(closes, 252)
        self.assertAlmostEqual(row["week_52_high_distance"], hi_d[-1])
        self.assertAlmostEqual(row["week_52_low_distance"], lo_d[-1])
        self.assertAlmostEqual(row["gap_percent"],
                               indicators.gap_pct_series(opens, closes)[-1])
        self.assertAlmostEqual(row["chg20"], round(indicators.return_over_n(closes, 20), 2))
        self.assertAlmostEqual(row["distHigh"],
                               round(indicators.distance_from_high(closes, 250), 2))
        self.assertAlmostEqual(row["pct250"],
                               round(indicators.price_percentile_series(closes, 250)[-1], 1))
        retest = indicators.ema50_retest(facts)
        self.assertTrue(retest["hit"])
        for field, key in (("ema50_retest", "hit"),
                           ("ema50_trigger", "trigger"),
                           ("ema50_pullback_atr", "pullbackAtr"),
                           ("ema50_swing_high", "swingHigh"),
                           ("ema50_runup_atr", "runupAtr")):
            self.assertEqual(row.get(field), retest[key], field)
        fade = indicators.gap_fade(facts)
        self.assertTrue(fade["hit"])
        for field, key in (("gap_fade", "hit"),
                           ("gap_fade_gap_pct", "gapPct"),
                           ("gap_fade_close_pos", "closePos")):
            self.assertEqual(row.get(field), fade[key], field)

        # 因果：用前 200 根算出来的第 200 行 == 整列第 200 行
        full_cols = scan.optional_metrics("daily", bars)
        prefix_cols = scan.optional_metrics("daily", bars[:200])
        self.assertEqual(prefix_cols[-1], full_cols[199])
        # 非日线不算高开低走（字段不存在 = 不适用）
        weekly_last = scan.optional_metrics("weekly", bars)[-1]
        self.assertNotIn("gap_fade", weekly_last)


class TestDistanceBaseByPosition(unittest.TestCase):
    """distBlueUpper 的基准按 position 二选一：站上看上沿，其余看下沿。

    字段名沿用历史名，但口径不是"一律距上沿"。这三个断言挡住口径回退——
    改回一律上沿，带内/跌破两例会红。
    """

    UPPER, LOWER = 11.0, 9.0

    def _dist(self, close, position):
        return scan.dist_blue_upper(close, self.UPPER, self.LOWER, position)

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


class TestWeeklyCloseAdmission(unittest.TestCase):
    """周线只在本周五 16:00 ET 之后才进最终事实表（PLAN-40 I2）。

    保守规则不查交易日历：假日周最多晚一天入库，不会把进行中的周线写进过去 asOf。
    """

    def _raw_bar(self, day, close=1.5):
        import datetime
        import timeutil
        d = datetime.datetime(day.year, day.month, day.day,
                              tzinfo=timeutil.et_tz())
        ms = int(d.timestamp() * 1000)
        return {"time_key": ms, "open": 1.0, "high": 2.0, "low": 0.5,
                "close": close}

    def _load(self, fetched_at, raw_bars, now=None):
        import bars as bar_io
        doc = {"fetched_at": fetched_at, "bars": raw_bars}
        with mock.patch.object(bar_io.l2_in, "kline_doc", return_value=doc) as rd, \
             mock.patch.object(bar_io.timeutil, "now_iso", return_value=now or fetched_at):
            out, gap = bar_io.load_bars("US.X", "weekly")
        return out, gap, rd

    def test_weekly_close_is_friday_16_et(self):
        import bars as bar_io
        import timeutil
        monday = timeutil.parse("2026-12-28T16:00:00-05:00")
        self.assertEqual(bar_io.weekly_close(monday).isoformat(),
                         "2027-01-01T16:00:00-05:00")

    def test_in_progress_week_is_dropped_before_friday_close(self):
        import datetime
        raw = [self._raw_bar(datetime.date(2026, 12, 21), 1.1),
               self._raw_bar(datetime.date(2026, 12, 28), 1.5)]
        # 周三收盘后抓的：本周五 16:00 还没到，本周那根不算收完
        out, gap, rd = self._load("2026-12-31T04:07:10.241Z", raw)
        self.assertIsNone(gap)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["ts"], "2026-12-21T16:00:00-05:00")
        rd.assert_called_once_with("US.X", "weekly")

    def test_finished_week_is_admitted(self):
        import datetime
        raw = [self._raw_bar(datetime.date(2026, 12, 21), 1.1),
               self._raw_bar(datetime.date(2026, 12, 28), 1.5)]
        # 周五收盘后抓的：两根都收完
        out, gap, _ = self._load("2027-01-02T01:00:00Z", raw)
        self.assertIsNone(gap)
        self.assertEqual([b["ts"] for b in out],
                         ["2026-12-21T16:00:00-05:00",
                          "2026-12-28T16:00:00-05:00"])

    def test_all_in_progress_returns_no_closed_bar(self):
        import datetime
        raw = [self._raw_bar(datetime.date(2026, 12, 28), 1.5)]
        out, gap, _ = self._load("2026-12-31T04:07:10.241Z", raw)
        self.assertEqual(out, [])
        self.assertEqual(gap, "no_closed_bar")


class TestWeeklyFactAheadIsGap(unittest.TestCase):
    """旧规则留下的进行中周线行（asOf 比已收盘源还新）→ 报缺，不重写旧行。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._old_root = l2_out.FACTS_ROOT
        l2_out.FACTS_ROOT = self.tmp
        self.addCleanup(lambda: setattr(l2_out, "FACTS_ROOT", self._old_root))

    def test_weekly_fact_ahead_of_source_is_gap_without_rewrite(self):
        ts = "2026-12-28T16:00:00-05:00"      # 旧规则写进去的“本周”行
        row = {k: 0 for k in l2_out.CORE_FIELDS}
        row.update(asOf=ts, bars=1, distBlueUpper=1.0)
        path = l2_out.facts_path("weekly", "US.X")
        with _open_fact_write(path) as f:
            f.write(json.dumps(row) + "\n")
        before = _read_text(path)
        closed = [{"ts": "2026-12-21T16:00:00-05:00", "open": 1.0,
                   "high": 2.0, "low": 0.5, "close": 1.5}]
        with mock.patch.object(scan.bar_io, "load_bars",
                               return_value=(closed, None)), \
             mock.patch.object(scan, "scan_history") as full:
            facts, mode, gap = scan.scan_fill("US.X", "weekly")
        self.assertEqual(mode, "none")
        self.assertEqual(facts, [])
        self.assertEqual(gap, "weekly_fact_ahead_of_source")
        full.assert_not_called()
        self.assertEqual(_read_text(path), before)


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


class TestShortHistoryIncompleteIsGap(unittest.TestCase):
    """旧规则留下的"只有末尾一根"的短历史残表 → 报缺，不自动重建。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._old_root = l2_out.FACTS_ROOT
        l2_out.FACTS_ROOT = self.tmp
        self.addCleanup(lambda: setattr(l2_out, "FACTS_ROOT", self._old_root))

    def _bars(self, n):
        import datetime
        out = []
        for k in range(n):
            d = datetime.date(2026, 1, 1) + datetime.timedelta(days=k)
            out.append({"ts": d.isoformat() + "T16:00:00-05:00",
                        "open": 100.0 + k, "high": 101.0 + k,
                        "low": 99.0 + k, "close": 100.5 + k})
        return out

    def test_incremental_fill_reports_gap_and_leaves_short_table(self):
        bars = self._bars(scan.MIN_BARS - 13)
        path = l2_out.facts_path("daily", "US.X")
        row = {k: None for k in l2_out.CORE_FIELDS}
        row["asOf"] = bars[-1]["ts"]
        with _open_fact_write(path) as f:
            f.write(json.dumps(row) + "\n")
        before = _read_text(path)

        with mock.patch.object(scan.bar_io, "load_bars",
                               return_value=(bars, None)), \
             mock.patch.object(scan, "scan_history") as full:
            r = scan.fill("daily", ["US.X"])

        self.assertEqual(r["gap"]["US.X"], "short_history_incomplete")
        self.assertEqual(r["written"], 0)
        self.assertEqual(r["full"], [])
        self.assertEqual(r["incr"], [])
        full.assert_not_called()
        self.assertEqual(_read_text(path), before)


class TestFactReadErrors(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._old_root = l2_out.FACTS_ROOT
        l2_out.FACTS_ROOT = self.tmp
        self.addCleanup(lambda: setattr(l2_out, "FACTS_ROOT", self._old_root))

    def test_read_fact_rows_bad_json_raises(self):
        """坏 JSON 行不能静默跳过、不能当成没数据。"""
        path = l2_out.facts_path("daily", "US.BAD")
        with _open_fact_write(path) as f:
            f.write('{"asOf":"2026-12-04T16:00:00-05:00"}\n{not json\n')
        with self.assertRaises(json.JSONDecodeError):
            l2_out.read_fact_rows("daily", "US.BAD")


if __name__ == "__main__":
    unittest.main()
