"""缠论选股摘要/判据契约测试（PLAN-32）。

守的契约：
1. 判据来源锁死：常量与参考仓库 xuangu.py:21-35,61-96,222-272 一致；不自己加阈值。
2. level_state 与引擎 getter 同源：type/mmds/bcs、全部笔 end_ts + mmds、终点分型首 K 时间。
3. pair_hits / triple_hits 真值表（含前置条件、背驰只认 pz/qs、三周期只认 1/2 类、严格 >）。
4. 快照 build_level：JSON 形状、原子写、路径可 patch。
"""
import datetime
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

_L2 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_ROOT = os.path.dirname(_L2)
if _L2 not in sys.path:
    sys.path.insert(0, _L2)

import chanlun_screen as cs  # noqa: E402


def _cfg():
    with open(os.path.join(_ROOT, "l3-analysis", "trading_system", "config",
                           "chanlun.json"), encoding="utf-8") as f:
        return json.load(f)


def _spy_bars(level="daily"):
    path = os.path.join(_L2, "output", "facts", level, "US.SPY.jsonl")
    rows = [json.loads(x) for x in open(path, encoding="utf-8") if x.strip()]
    return [{"ts": r["asOf"], "o": r["open"], "h": r["high"],
             "l": r["low"], "c": r["close"]} for r in rows]


def _line(type_="down", mmds=None, bcs=None):
    return {"type": type_, "mmds": list(mmds or []), "bcs": list(bcs or [])}


def _state(has_xd=True, has_bi=True, xd=None, bi=None, bis=None):
    return {"has_xd": has_xd, "has_bi": has_bi, "xd": xd, "bi": bi,
            "bis": list(bis or [])}


class TestConstants(unittest.TestCase):
    def test_literal_sets_locked(self):
        self.assertEqual(cs.BUY_DIRECTION, "down")
        self.assertEqual(cs.SELL_DIRECTION, "up")
        self.assertEqual(cs.BUY_MMDS, ("1buy", "2buy", "3buy", "l2buy", "l3buy"))
        self.assertEqual(cs.SELL_MMDS, ("1sell", "2sell", "3sell", "l2sell", "l3sell"))
        self.assertEqual(cs.BC_TYPES, ("pz", "qs"))
        self.assertEqual(cs.TRIPLE_BUY_MMDS, ("1buy", "2buy"))
        self.assertEqual(cs.TRIPLE_SELL_MMDS, ("1sell", "2sell"))


class TestLevelStateReal(unittest.TestCase):
    def test_matches_engine_getters(self):
        import chanlun
        import chanlun_core
        bars = _spy_bars("daily")
        cfg = _cfg()
        st = cs.level_state(bars, cfg)
        cd = chanlun_core.CL(config=dict(cfg))
        cd.process_klines(chanlun.inputs(bars))
        epochs = [int(datetime.datetime.fromisoformat(b["ts"]).timestamp())
                  for b in bars]
        self.assertEqual(st["asOf"], bars[-1]["ts"])
        self.assertEqual(st["bars"], len(bars))
        xds, bis = cd.get_xds(), cd.get_bis()
        self.assertEqual(st["has_xd"], bool(xds))
        self.assertEqual(st["has_bi"], bool(bis))
        if xds:
            xd = xds[-1]
            self.assertEqual(st["xd"], {
                "type": xd.type,
                "mmds": sorted(xd.line_mmds("|")),
                "bcs": sorted(xd.line_bcs("|")),
            })
        if bis:
            bi = bis[-1]
            self.assertEqual(st["bi"]["type"], bi.type)
            self.assertEqual(st["bi"]["mmds"], sorted(bi.line_mmds("|")))
            self.assertEqual(st["bi"]["bcs"], sorted(bi.line_bcs("|")))
            self.assertEqual(st["bi"]["end_fx_start_ts"],
                             epochs[bi.end.klines[0].date])
        self.assertEqual(len(st["bis"]), len(bis))
        for got, bi in zip(st["bis"], bis):
            self.assertEqual(got["end_ts"], epochs[bi.end.k.date])
            self.assertEqual(got["mmds"], sorted(bi.line_mmds("|")))

    def test_empty_bars(self):
        st = cs.level_state([], _cfg())
        self.assertEqual(st["asOf"], None)
        self.assertEqual(st["bars"], 0)
        self.assertFalse(st["has_xd"])
        self.assertFalse(st["has_bi"])
        self.assertIsNone(st["xd"])
        self.assertIsNone(st["bi"])
        self.assertEqual(st["bis"], [])

    def test_missing_bar_field_raises(self):
        bars = _spy_bars("daily")[:5]
        del bars[2]["ts"]
        with self.assertRaises(ValueError):
            cs.level_state(bars, _cfg())


class TestPairHits(unittest.TestCase):
    def _high(self, **kw):
        xd = kw.pop("xd", _line("down", ["3buy"]))
        return _state(xd=xd, bi=_line("down", ["3buy"]), **kw)

    def _low(self, **kw):
        bi = kw.pop("bi", _line("down", ["2buy"]))
        return _state(xd=_line("down"), bi=bi, **kw)

    def test_buy_requires_both_sides_down_and_signal(self):
        self.assertEqual(cs.pair_hits(self._high(), self._low()),
                         {"buy": True, "sell": False})

    def test_sell_side(self):
        h = self._high(xd=_line("up", [], ["qs"]))
        l = self._low(bi=_line("up", [], ["pz"]))
        # low 的 xd/bi 仍非空（前置照她：两个周期 xds 与 bis 都非空）
        self.assertEqual(cs.pair_hits(h, l), {"buy": False, "sell": True})

    def test_precondition_both_xd_and_bi_nonempty(self):
        h = self._high(has_xd=False)
        self.assertFalse(cs.pair_hits(h, self._low())["buy"])
        l = self._low(has_xd=False)          # 低级别也要求 xds 非空（xuangu.py:81）
        self.assertFalse(cs.pair_hits(self._high(), l)["buy"])
        l2 = self._low(has_bi=False)
        self.assertFalse(cs.pair_hits(self._high(), l2)["buy"])

    def test_bc_only_pz_qs_counts_for_pair(self):
        h = self._high(xd=_line("down", [], ["bi"]))   # 笔背驰不算双周期条件
        l = self._low(bi=_line("down", [], ["pz"]))
        self.assertFalse(cs.pair_hits(h, l)["buy"])

    def test_mmd_types_scoped_by_direction(self):
        h = self._high(xd=_line("down", ["1sell"]))
        l = self._low(bi=_line("down", ["3buy"]))
        self.assertFalse(cs.pair_hits(h, l)["buy"])
        h2 = self._high(xd=_line("down", ["l2buy"]))
        self.assertTrue(cs.pair_hits(h2, l)["buy"])

    def test_direction_must_match_between_levels(self):
        h = self._high(xd=_line("up", ["3buy"]))
        self.assertFalse(cs.pair_hits(h, self._low())["buy"])


class TestTripleHits(unittest.TestCase):
    def _high(self, type_="down", mmds=None, bcs=None, start=100):
        bi = _line(type_, mmds, bcs)
        bi["end_fx_start_ts"] = start
        return _state(xd=None, has_xd=False, bi=bi,
                      bis=[{"end_ts": 50, "mmds": ["1buy"]}])

    def _low(self, bis):
        return _state(xd=None, has_xd=False,
                      bi=_line("down", []),
                      bis=bis)

    def test_buy_any_mmd_or_bc_on_high(self):
        # 高级别任意背驰/买卖点都算（不筛类型）
        for mmds, bcs in ((["1buy"], []), ([], ["bi"]), (["3sell"], [])):
            h = self._high(mmds=mmds, bcs=bcs, start=100)
            l1 = self._low([{"end_ts": 100, "mmds": ["1buy"]}])   # == start 不算
            l2 = self._low([{"end_ts": 101, "mmds": ["2buy"]}])
            self.assertEqual(cs.triple_hits(h, l1, l2),
                             {"buy": True, "sell": False}, (mmds, bcs))

    def test_high_needs_some_signal(self):
        h = self._high(mmds=[], bcs=[], start=100)
        l = self._low([{"end_ts": 101, "mmds": ["1buy"]}])
        self.assertFalse(cs.triple_hits(h, l, self._low([]))["buy"])

    def test_low_only_1_2_mmd(self):
        h = self._high(mmds=["3buy"], start=100)
        l = self._low([{"end_ts": 101, "mmds": ["3buy", "l3buy"]}])
        self.assertFalse(cs.triple_hits(h, l, self._low([]))["buy"])
        l_ok = self._low([{"end_ts": 101, "mmds": ["2buy"]}])
        self.assertTrue(cs.triple_hits(h, l_ok, self._low([]))["buy"])

    def test_left_time_strictly_greater(self):
        h = self._high(mmds=["1buy"], start=100)
        l = self._low([{"end_ts": 100, "mmds": ["1buy"]}])
        self.assertFalse(cs.triple_hits(h, l, self._low([]))["buy"])

    def test_low_requires_has_bi(self):
        h = self._high(mmds=["1buy"], start=100)
        l = _state(has_xd=False, has_bi=False, bi=None,
                   bis=[{"end_ts": 101, "mmds": ["1buy"]}])
        self.assertFalse(cs.triple_hits(h, l, self._low([]))["buy"])

    def test_high_does_not_require_xd(self):
        h = self._high(mmds=["1buy"], start=100)
        self.assertFalse(h["has_xd"])
        l = self._low([{"end_ts": 101, "mmds": ["2buy"]}])
        self.assertTrue(cs.triple_hits(h, l, self._low([]))["buy"])

    def test_sell_side_uses_high_bi_type(self):
        h = self._high(type_="up", mmds=[], bcs=["qs"], start=200)
        l = self._low([{"end_ts": 201, "mmds": ["1sell"]}])
        self.assertEqual(cs.triple_hits(h, l, self._low([])),
                         {"buy": False, "sell": True})
        # 高笔向下时只认 1buy/2buy，不认 1sell
        hd = self._high(type_="down", mmds=["1buy"], start=200)
        self.assertFalse(cs.triple_hits(hd, l, self._low([]))["sell"])

    def test_one_of_two_lows_suffices(self):
        h = self._high(mmds=["1buy"], start=100)
        l1 = self._low([{"end_ts": 90, "mmds": ["1buy"]}])  # 在 start 之前
        l2 = self._low([{"end_ts": 101, "mmds": ["1buy"]}])
        self.assertTrue(cs.triple_hits(h, l1, l2)["buy"])
        self.assertTrue(cs.triple_hits(h, l2, l1)["buy"])


class TestPairSignals(unittest.TestCase):
    def test_all_pair_levels_high_to_low(self):
        pairs = cs.all_pair_levels(["weekly", "daily", "2h", "30m"])
        self.assertEqual(pairs, [
            ("weekly", "daily"), ("weekly", "2h"), ("weekly", "30m"),
            ("daily", "2h"), ("daily", "30m"), ("2h", "30m"),
        ])

    def test_pair_signals_buy_and_sell(self):
        buy_h = _state(xd=_line("down", ["3buy"]), bi=_line("down"))
        buy_l = _state(xd=_line("down"), bi=_line("down", ["2buy"]))
        sell_h = _state(xd=_line("up", ["2sell"]), bi=_line("up"))
        sell_l = _state(xd=_line("up"), bi=_line("up", ["3sell"]))
        snaps = {
            "weekly": {"asOf": "2026-12-25", "symbols": {"US.B": buy_h, "US.S": sell_h}},
            "daily": {"asOf": "2026-12-24", "symbols": {"US.B": buy_l, "US.S": sell_l}},
        }
        got = cs.pair_signals(snaps, symbols={"US.B", "US.S"})
        self.assertEqual([x["symbol"] for x in got["buy"]], ["US.B"])
        self.assertEqual([x["symbol"] for x in got["sell"]], ["US.S"])
        self.assertEqual(got["buy"][0]["high"] + "+" + got["buy"][0]["low"], "weekly+daily")
        self.assertEqual(got["pairs"], [["weekly", "daily"]])
        self.assertEqual(got["asOf"], "2026-12-24")

    def test_pair_signals_skips_missing_and_filters_symbols(self):
        ok = _state(xd=_line("down", ["3buy"]), bi=_line("down", ["2buy"]))
        snaps = {
            "weekly": {"asOf": "2026-12-25", "symbols": {"US.A": ok, "US.B": ok}},
            "4h": {"asOf": "2026-12-24", "symbols": {"US.A": ok}},  # US.B 缺 4h
        }
        got = cs.pair_signals(snaps)
        self.assertEqual([x["symbol"] for x in got["buy"]], ["US.A"])
        got2 = cs.pair_signals(snaps, symbols={"US.OTHER"})
        self.assertEqual(got2["buy"], [])
        self.assertEqual(got2["sell"], [])

    def test_single_hit_buy_and_sell(self):
        buy = _state(xd=_line("down"), bi=_line("down", ["3buy"]))
        sell = _state(xd=_line("up"), bi=_line("up", ["2sell"]))
        bc_buy = _state(xd=_line("down"), bi=_line("down", bcs=["pz"]))
        none = _state(xd=_line("down"), bi=_line("down"))
        self.assertTrue(cs.single_hit(buy, "buy"))
        self.assertFalse(cs.single_hit(buy, "sell"))
        self.assertTrue(cs.single_hit(sell, "sell"))
        self.assertFalse(cs.single_hit(sell, "buy"))
        self.assertTrue(cs.single_hit(bc_buy, "buy"))   # pz 背驰也算
        self.assertFalse(cs.single_hit(none, "buy"))
        self.assertFalse(cs.single_hit(None, "buy"))
        self.assertFalse(cs.single_hit(buy, "other"))

    def test_triple_signals_buy_and_sell(self):
        # 三周期：high 最后笔 down + 任意背驰；low 在 high 终点之后有 1buy
        high_b = _state(bi=_line("down", bcs=["pz"]))
        low_b = _state(bi=_line("down"),
                       bis=[{"end_ts": 200, "mmds": ["1buy"]}])
        high_s = _state(bi=_line("up", bcs=["qs"]))
        low_s = _state(bi=_line("up"),
                       bis=[{"end_ts": 200, "mmds": ["2sell"]}])
        high_b["bi"]["end_fx_start_ts"] = 100
        high_s["bi"]["end_fx_start_ts"] = 100
        snaps = {
            "weekly": {"asOf": "2026-12-25", "symbols": {"US.B": high_b, "US.S": high_s}},
            "daily": {"asOf": "2026-12-24", "symbols": {"US.B": low_b, "US.S": low_s}},
            "2h": {"asOf": "2026-12-23", "symbols": {"US.B": low_b, "US.S": low_s}},
        }
        got = cs.triple_signals(snaps, symbols={"US.B", "US.S"})
        self.assertEqual([x["symbol"] for x in got["buy"]], ["US.B"])
        self.assertEqual([x["symbol"] for x in got["sell"]], ["US.S"])
        self.assertEqual(got["buy"][0]["high"] + "+" + got["buy"][0]["low1"] + "+" + got["buy"][0]["low2"],
                         "weekly+daily+2h")
        self.assertEqual(got["triples"], [["weekly", "daily", "2h"]])
        self.assertEqual(got["asOf"], "2026-12-23")
        got2 = cs.triple_signals(snaps, symbols={"US.OTHER"})
        self.assertEqual(got2["buy"], [])
        self.assertEqual(got2["sell"], [])


class TestBuildLevel(unittest.TestCase):
    def test_snapshot_shape_and_atomic_write(self):
        cfg = _cfg()
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "chanlun-screen", "daily.json")
            with mock.patch.object(cs, "chanlun_screen_path", return_value=out):
                got = cs.build_level("daily", ["US.SPY"], cfg)
            self.assertEqual(got["level"], "daily")
            self.assertEqual(got["symbols"], 1)
            self.assertEqual(got["path"], out)
            self.assertTrue(os.path.exists(out))
            self.assertFalse(os.path.exists(out + ".tmp"))
            doc = json.load(open(out, encoding="utf-8"))
            self.assertEqual(doc["level"], "daily")
            self.assertIn("US.SPY", doc["symbols"])
            st = doc["symbols"]["US.SPY"]
            self.assertEqual(st["bars"], len(_spy_bars("daily")))
            self.assertTrue(st["has_bi"])
            self.assertIn("bis", st)
            for bi in st["bis"]:
                self.assertIsInstance(bi["end_ts"], int)
                self.assertIsInstance(bi["mmds"], list)

    def test_empty_symbol_written_as_empty_state(self):
        cfg = _cfg()
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "daily.json")
            with mock.patch.object(cs, "chanlun_screen_path", return_value=out):
                cs.build_level("daily", ["US.NO_SUCH"], cfg)
            doc = json.load(open(out, encoding="utf-8"))
            self.assertEqual(doc["symbols"]["US.NO_SUCH"]["bars"], 0)
            self.assertFalse(doc["symbols"]["US.NO_SUCH"]["has_bi"])


if __name__ == "__main__":
    unittest.main()
