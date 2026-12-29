"""外部大盘健康 / 全市场 RS 的落盘、读取与投影。

守的契约：
- 路径归 l1_out，按日一个文件，同日覆盖；
- 读不到就是 None，不抛、不填 0；
- 外部快照永远取最新一期，历史日 ctx 也一样；
- 全站展示字段只从 health_payload 出，首页 payload 不混入。
"""
import importlib.util
import os
import shutil
import sys
import tempfile
import unittest

L2 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(L2)
L1 = os.path.join(ROOT, "l1-base")
L3 = os.path.join(ROOT, "l3-analysis", "trading_system")
for _p in (L2, os.path.join(L3, "ledger"), os.path.join(L3, "server"), L3, L1):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import data_ctx      # noqa: E402
import l1_out        # noqa: E402
import read_model    # noqa: E402


def _adapter():
    path = os.path.join(L1, "stock-screener", "adapter.py")
    spec = importlib.util.spec_from_file_location("stock_screener_adapter", path)
    mod = importlib.util.module_from_spec(spec)
    previous_path = sys.path[:]
    sys.path.insert(0, os.path.dirname(path))
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path[:] = previous_path
    return mod


def _mh(date, score=50.0):
    return {
        "date": date,
        "benchmark_symbol": "SPY",
        "exposure_score": score,
        "stance": "Confirmed Uptrend",
        "distribution_day_count": 3,
        "trend": "up",
        "cycle_state": "correction",
        "rally_day": None,
        "follow_through_date": None,
        "vix": 18.0,
        "breadth_divergence": {"flagged": False},
        "ftd_quality": None,
        "components": {"base": 50.0, "ma_alignment": 8.0},
        "history": [{
            "date": date, "exposure_score": score,
            "stance": "Confirmed Uptrend", "cycle_state": "correction",
            "rally_day": None, "follow_through": False, "failed_ftd": False,
        }],
    }


def _rs(date, by_symbol, universe=5000):
    return {"date": date, "universe": universe, "bySymbol": by_symbol}


def _breadth(date):
    return {
        "market": "US",
        "current": {"date": date, "stocks_up_4pct": 123, "stocks_down_4pct": 239},
        "history_90d": [{"date": date, "stocks_up_4pct": 123}],
        "chart_data": [{"date": date, "stocks_up_4pct": 123}],
        "spy_overlay": [{"date": date, "close": 697.43}],
    }


class TempData(unittest.TestCase):
    """把 l1_out 的数据根指到临时目录，避免测试污染真实产物。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._old_root = l1_out.data_root
        l1_out.data_root = lambda: self.tmp

    def tearDown(self):
        l1_out.data_root = self._old_root
        shutil.rmtree(self.tmp, ignore_errors=True)


class TestPaths(unittest.TestCase):

    def test_paths_under_l1_data(self):
        for path in (l1_out.market_health_path("2026-12-09"),
                     l1_out.breadth_path("2026-12-09"),
                     l1_out.rs_path("2026-12-09")):
            self.assertTrue(path.endswith("2026-12-09.json"))
            self.assertIn(os.path.join("l1-base", "data"), path)


class TestRoundTrip(TempData):

    def test_put_then_latest(self):
        obj = _mh("2026-12-09")
        l1_out.put_market_health("2026-12-09", obj)
        self.assertEqual(l1_out.latest_market_health(), obj)

        rs = _rs("2026-12-09", {"US.A": {"rs": 80}})
        l1_out.put_rs("2026-12-09", rs)
        self.assertEqual(l1_out.latest_rs(), rs)

        br = _breadth("2026-12-09")
        l1_out.put_breadth("2026-12-09", br)
        self.assertEqual(l1_out.latest_breadth(), br)

    def test_missing_returns_none(self):
        self.assertIsNone(l1_out.latest_market_health())
        self.assertIsNone(l1_out.latest_breadth())
        self.assertIsNone(l1_out.latest_rs())

    def test_same_day_overwrites_not_appends(self):
        l1_out.put_market_health("2026-12-09", _mh("2026-12-09", 10.0))
        l1_out.put_market_health("2026-12-09", _mh("2026-12-09", 90.0))
        self.assertEqual(l1_out.latest_market_health()["exposure_score"], 90.0)
        files = [n for n in os.listdir(l1_out.market_health_dir()) if n.endswith(".json")]
        self.assertEqual(files, ["2026-12-09.json"])

    def test_latest_picks_max_date(self):
        l1_out.put_rs("2026-12-08", _rs("2026-12-08", {"US.A": {"rs": 10}}))
        l1_out.put_rs("2026-12-09", _rs("2026-12-09", {"US.A": {"rs": 90}}))
        self.assertEqual(l1_out.latest_rs()["bySymbol"]["US.A"]["rs"], 90)

        l1_out.put_breadth("2026-12-08", _breadth("2026-12-08"))
        l1_out.put_breadth("2026-12-09", _breadth("2026-12-09"))
        self.assertEqual(l1_out.latest_breadth()["current"]["date"], "2026-12-09")


class TestContext(TempData):

    def test_context_reads_once(self):
        l1_out.put_market_health("2000-01-01", _mh("2000-01-01"))
        l1_out.put_rs("2000-01-01", _rs("2000-01-01", {"US.A": {"rs": 77}}))
        ctx = data_ctx.RoundContext("2000-01-01")
        self.assertIs(ctx.market_health, ctx.market_health)
        self.assertIs(ctx.rs, ctx.rs)
        self.assertEqual(ctx.rs_of("US.A"), 77)
        self.assertIsNone(ctx.rs_of("US.NOPE"))

    def test_today_uses_latest(self):
        import timeutil
        l1_out.put_rs("2000-01-01", _rs("2000-01-01", {"US.A": {"rs": 10}}))
        l1_out.put_rs("2000-01-02", _rs("2000-01-02", {"US.A": {"rs": 20}}))
        ctx = data_ctx.RoundContext(timeutil.today())
        payload = read_model.health_payload(ctx)
        self.assertEqual(payload["rs"]["asOf"], "2000-01-02")

    def test_health_payload_always_latest(self):
        l1_out.put_market_health("2000-01-01", _mh("2000-01-01", 11.0))
        l1_out.put_market_health("2000-01-02", _mh("2000-01-02", 22.0))
        l1_out.put_rs("2000-01-01", _rs("2000-01-01", {"US.A": {"rs": 61}}))
        l1_out.put_rs("2000-01-02", _rs("2000-01-02", {"US.A": {"rs": 99}}))

        ctx = data_ctx.RoundContext("2000-01-01")
        payload = read_model.health_payload(ctx)
        self.assertIn("marketHealth", payload)
        self.assertIn("rs", payload)
        self.assertEqual(payload["marketHealth"]["date"], "2000-01-02")
        self.assertEqual(payload["marketHealth"]["distributionDays"], 3)
        self.assertEqual(payload["marketHealth"]["history"][0]["exposureScore"], 22.0)
        self.assertEqual(payload["rs"]["asOf"], "2000-01-02")
        self.assertEqual(payload["rs"]["bySymbol"]["US.A"]["rs"], 99)


class TestGroups(TempData):

    def test_group_average_and_missing(self):
        ctx = data_ctx.RoundContext("2000-01-01")
        cards = {(n, s): syms for n, s, syms in ctx.by_subconcept()}
        (name, sub), syms = next(
            ((n, s), v) for (n, s), v in cards.items() if len(v) >= 2)
        by_symbol = {
            syms[0]: {"rs": 80, "rs1m": 70, "rs3m": 90, "rs12m": 85, "stage": 2},
            syms[1]: {"rs": 60, "rs1m": 50, "rs3m": 70, "rs12m": 65, "stage": 2},
        }
        l1_out.put_rs("2000-01-01", _rs("2000-01-01", by_symbol))
        groups = read_model._rs_groups(ctx)
        g = next(x for x in groups if x["name"] == name and x["sub"] == sub)
        self.assertEqual(g["rs"], 70)
        self.assertEqual(g["valid"], 2)
        self.assertEqual(g["total"], len(syms))

        picked = set(by_symbol)
        empty = next(x for x in groups
                     if not (set(cards[(x["name"], x["sub"])]) & picked))
        self.assertIsNone(empty["rs"])
        self.assertEqual(empty["valid"], 0)

    def test_groups_cover_all_cards(self):
        ctx = data_ctx.RoundContext("2000-01-01")
        l1_out.put_rs("2000-01-01", _rs("2000-01-01", {}))
        groups = read_model._rs_groups(ctx)
        cards = {(n, s) for n, s, _ in ctx.by_subconcept()}
        got = {(g["name"], g["sub"]) for g in groups}
        self.assertEqual(got, cards)
        self.assertEqual(len(groups), len(cards))
        self.assertTrue(any(g["sub"] for g in groups))


class TestAdapterSelection(unittest.TestCase):

    def test_only_wanted_with_rs(self):
        mod = _adapter()
        rows = [
            {"symbol": "AAA", "rs_rating": 80.0, "rs_rating_1m": 70.0,
             "rs_rating_3m": 90.0, "rs_rating_12m": 85.0, "stage": 2},
            {"symbol": "BBB", "rs_rating": None},
            {"symbol": "CCC", "rs_rating": 70.0},
        ]
        spec = importlib.util.spec_from_file_location(
            "rs_projection", os.path.join(L1, "stock-screener", "rs_projection.py"))
        rs_projection = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rs_projection)
        out = rs_projection.select_rows(rows, {"US.AAA", "US.BBB"})
        self.assertEqual(set(out), {"US.AAA"})
        got = out["US.AAA"]
        # 顶层 5 字段保持兼容；full 是对方该行全部字段（筛选器用）
        self.assertEqual({k: v for k, v in got.items() if k != "full"}, {
            "rs": 80, "rs1m": 70, "rs3m": 90, "rs12m": 85, "stage": 2,
        })
        self.assertEqual(got["full"], rows[0])


class TestHomePayloadDoesNotMixRS(unittest.TestCase):

    def test_daily_has_no_rs(self):
        from unittest import mock
        c = mock.MagicMock()
        c.events = []
        c.cd_breadth = []
        c.watch_symbols = []
        c.capable_levels = {}
        c.fact_levels = {}
        c.quotes = {}
        c.rs = None
        c.market_health = None
        c.facts.return_value = []
        c.window_hits.return_value = (False, False)
        c.by_subconcept.return_value = []
        c.rs_of.return_value = None
        c.concept_of.return_value = None
        c.chanlun_screen.return_value = {}
        c.symbol_name.return_value = "测试"
        c.members.return_value = []
        c.build.return_value = {
            "today": "2026-12-04", "as_of": "2026-12-04T16:00:00-05:00",
            "observed_at": "2026-12-04T16:00:00-05:00",
            "version": "test", "runId": "run-test", "scope": "watchlist",
            "state": {"watchlist": [], "positions": [], "ledger": []},
            "decisions": [], "fact_index": {}, "fresh_cd": [],
            "gaps": {}, "anomalies": [],
            "params": {"capital": 100000.0, "positionSize": 10000.0},
            "resonance": {},
        }
        with mock.patch.object(read_model, "_ctx", return_value=c):
            d = read_model.daily()
        self.assertNotIn("rs", d)
        self.assertNotIn("marketHealth", d)
        for row in d.get("brief") or []:
            self.assertNotIn("rs", row)
            self.assertNotIn("marketHealth", row)


class TestScannerExpr(unittest.TestCase):
    """筛选器表达式求值：照搬对方口径，缺值策略与 any/all 组合。"""

    @classmethod
    def setUpClass(cls):
        import scanner_expr as sx
        cls.sx = sx

    def test_field_mapping(self):
        sx = self.sx
        self.assertEqual(sx.column_of("rsRating"), "rs_rating")
        self.assertEqual(sx.column_of("perfDay"), "price_change_1d")
        self.assertEqual(sx.column_of("epsGrowth"), "eps_growth_qq")
        self.assertEqual(sx.column_of("minVolume"), "volume")
        self.assertIsNone(sx.column_of("noSuchField"))

    def test_range_missing_is_false(self):
        sx = self.sx
        cond = sx.normalize_condition("rsRating", "range", {"min": 90, "max": None})
        self.assertFalse(sx.evaluate_expression({}, [cond]))          # 缺值不算命中
        self.assertTrue(sx.evaluate_expression({"rs_rating": 95}, [cond]))
        self.assertFalse(sx.evaluate_expression({"rs_rating": 80}, [cond]))

    def test_boolean_and_categorical_exclude_missing(self):
        sx = self.sx
        b = sx.normalize_condition("vcpDetected", "boolean", True)
        self.assertTrue(sx.evaluate_expression({"vcp_detected": True}, [b]))
        self.assertFalse(sx.evaluate_expression({"vcp_detected": False}, [b]))
        self.assertFalse(sx.evaluate_expression({}, [b]))
        ex = sx.normalize_condition("gicsSector", "categorical",
                                    {"values": ["Tech"], "mode": "exclude"})
        self.assertTrue(sx.evaluate_expression({}, [ex]))             # exclude 缺值=true
        self.assertFalse(sx.evaluate_expression({"gics_sector": "Tech"}, [ex]))

    def test_groups_any_all(self):
        sx = self.sx
        a = sx.normalize_condition("rsRating", "range", {"min": 90})
        b = sx.normalize_condition("vcpDetected", "boolean", True)
        grp = {"match": "any", "conditions": [a, b]}
        self.assertTrue(sx.evaluate_expression({"rs_rating": 95, "vcp_detected": False},
                                               [], [grp], "any"))
        self.assertFalse(sx.evaluate_expression({"rs_rating": 80, "vcp_detected": False},
                                                [], [grp], "any"))

    def test_preset_filters_evaluate(self):
        sx = self.sx
        row = {"rs_rating": 95, "stage": 2, "ma_alignment": True, "minervini_score": 92}
        self.assertTrue(sx.evaluate_flat(row, {"stage": 2, "rsRating": {"min": 90}}))
        self.assertFalse(sx.evaluate_flat(row, {"stage": 1}))

    def test_min_volume_scalar_is_lower_bound(self):
        """minVolume 标量是下限（volume >= N），对齐对方 legacy_filters_to_expression。"""
        sx = self.sx
        cond = sx.normalize_condition("minVolume", "range", 100000000)
        self.assertEqual((cond["min"], cond["max"]), (100000000, None))
        self.assertTrue(sx.evaluate_expression({"volume": 200000000}, [cond]))
        self.assertFalse(sx.evaluate_expression({"volume": 99999999}, [cond]))

    def test_listing_special_fields(self):
        """listingSearch / listingAwareVolume 是计算字段，不在快照列里。"""
        sx = self.sx
        self.assertTrue(sx.evaluate_flat(
            {"symbol": "AAPL", "company_name": "Apple Inc"}, {"listingSearch": "apple"}))
        self.assertFalse(sx.evaluate_flat(
            {"symbol": "AAPL", "company_name": "Apple Inc"}, {"listingSearch": "MSFT"}))
        self.assertTrue(sx.evaluate_flat(
            {"volume": 200000000, "scan_mode": "full"}, {"minVolume": 100000000}))
        self.assertTrue(sx.evaluate_flat(
            {"volume": 200000000, "scan_mode": "full"},
            {"listingAwareVolume": {"min": 100000000}}))
        self.assertTrue(sx.evaluate_flat(
            {"volume": 1, "scan_mode": "listing_only"},
            {"listingAwareVolume": {"min": 100000000}}))

    def test_filters_to_expression_matches_flat(self):
        """预设转 canonical expression 后求值，与原扁平 filters 等价。"""
        sx = self.sx
        row = {"rs_rating": 95, "stage": 2, "ma_alignment": True, "minervini_score": 92}
        filters = {"stage": 2, "rsRating": {"min": 90}, "maAlignment": True}
        expr = sx.filters_to_expression(filters)
        self.assertEqual(expr["required"]["id"], "required")
        self.assertEqual(expr["group_join"], "any")
        self.assertEqual(expr["groups"], [])
        self.assertTrue(sx.evaluate_from_expression(row, expr))
        self.assertEqual(sx.evaluate_from_expression(row, expr),
                         sx.evaluate_flat(row, filters))

    def test_expression_field_is_snake_and_groups(self):
        """前端 canonical：field 用 snake 真列；groups any/all 生效；未知字段忽略。"""
        sx = self.sx
        expr = {
            "expression_version": 1,
            "required": {"id": "required", "conditions": [
                {"kind": "range", "field": "rs_rating", "min": 90},
                {"kind": "range", "field": "noSuchField", "min": 1},  # 忽略
            ]},
            "group_join": "any",
            "groups": [
                {"match": "all", "enabled": True, "conditions": [
                    {"kind": "boolean", "field": "vcp_detected", "value": True}]},
                {"match": "all", "enabled": True, "conditions": [
                    {"kind": "boolean", "field": "ma_alignment", "value": True}]},
            ],
        }
        self.assertTrue(sx.evaluate_from_expression(
            {"rs_rating": 95, "vcp_detected": True, "ma_alignment": False}, expr))
        self.assertFalse(sx.evaluate_from_expression(
            {"rs_rating": 80, "vcp_detected": True}, expr))          # required 不满足
        self.assertFalse(sx.evaluate_from_expression(
            {"rs_rating": 95, "vcp_detected": False, "ma_alignment": False}, expr))

    def test_boolean_value_must_be_bool(self):
        sx = self.sx
        self.assertIsNone(sx.condition_from_frontend(
            {"kind": "boolean", "field": "vcp_detected", "value": 1}))  # 非 bool 不猜


if __name__ == "__main__":
    unittest.main()
