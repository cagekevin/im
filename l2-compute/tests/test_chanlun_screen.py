"""缠论选股摘要/判据契约测试（PLAN-32）。

守的契约：
1. pair_hits / triple_hits / single_hit / pair_signals / triple_signals 真值表
   （含前置条件、背驰只认 pz/qs、三周期只认 1/2 类、严格 >）。
2. 快照 build_level：JSON 形状、原子写、路径可 patch。
"""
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

import l2_out
import chanlun
import chanlun_screen as cs  # noqa: E402


def _cfg():
    with open(os.path.join(_ROOT, "l3-analysis", "trading_system", "config",
                           "chanlun.json"), encoding="utf-8") as f:
        return json.load(f)


def _spy_bars(level="daily"):
    rows = l2_out.read_fact_rows(level, "US.SPY")
    return [{"ts": r["asOf"], "o": r["open"], "h": r["high"],
             "l": r["low"], "c": r["close"]} for r in rows]


def _line(type_="down", mmds=None, bcs=None):
    return {"type": type_, "mmds": list(mmds or []), "bcs": list(bcs or [])}


def _state(has_xd=True, has_bi=True, xd=None, bi=None, bis=None):
    return {"has_xd": has_xd, "has_bi": has_bi, "xd": xd, "bi": bi,
            "bis": list(bis or [])}


class TestLevelStateReal(unittest.TestCase):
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

    def test_empty_bars_position_keys_are_none(self):
        st = cs.level_state([], _cfg())
        for key in ("active_zs", "close_zone", "dist_zg_atr",
                    "zs_qualified", "sell_recent5", "buy_recent3"):
            self.assertIsNone(st[key], key)

    def test_close_zone_of_enum_and_none(self):
        zs = {"zd": 100.0, "zg": 115.0}
        self.assertEqual(cs.close_zone_of(105.0, zs),
                         {"enum": "inside", "pos_in_zs_pct": 33.33,
                          "dist_to_zg_pct": -8.7})
        self.assertEqual(cs.close_zone_of(120.0, zs)["enum"], "above_zg")
        self.assertEqual(cs.close_zone_of(90.0, zs)["enum"], "below_zd")
        self.assertIsNone(cs.close_zone_of(None, zs))
        self.assertIsNone(cs.close_zone_of(105.0, None))

    def test_level_state_position_facts_need_daily_anchors(self):
        cfg = _cfg()
        bars = _spy_bars("daily")
        bare = cs.level_state(bars, cfg)
        self.assertIsInstance(bare["active_zs"], dict)
        for key in ("close_zone", "dist_zg_atr", "zs_qualified"):
            self.assertIsNone(bare[key], key)
        self.assertIsInstance(bare["sell_recent5"], bool)
        self.assertIsInstance(bare["buy_recent3"], bool)

        last = l2_out.read_fact_rows("daily", "US.SPY")[-1]
        st = cs.level_state(bars, cfg, close_ref=last["close"],
                            atr_pct=last["se_atr14_pct"])
        self.assertIsInstance(st["active_zs"], dict)
        self.assertIn(st["active_zs"]["zg_locked"], (True, False))
        self.assertIn(st["close_zone"]["enum"], ("above_zg", "inside", "below_zd"))
        self.assertEqual(st["dist_zg_atr"],
                         cs._r2(st["close_zone"]["dist_to_zg_pct"] / last["se_atr14_pct"]))
        self.assertEqual(st["zs_qualified"],
                         cs.zs_qualified(st["active_zs"],
                                         last["close"] * last["se_atr14_pct"] / 100))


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
            with mock.patch.object(l2_out, "chanlun_screen_path", return_value=out):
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
            for key in ("active_zs", "close_zone", "dist_zg_atr",
                        "zs_qualified", "sell_recent5", "buy_recent3"):
                self.assertIn(key, st, key)

    def test_empty_symbol_written_as_empty_state(self):
        cfg = _cfg()
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "daily.json")
            with mock.patch.object(l2_out, "chanlun_screen_path", return_value=out):
                cs.build_level("daily", ["US.NO_SUCH"], cfg)
            doc = json.load(open(out, encoding="utf-8"))
            self.assertEqual(doc["symbols"]["US.NO_SUCH"]["bars"], 0)
            self.assertFalse(doc["symbols"]["US.NO_SUCH"]["has_bi"])


class TestFactsCard(unittest.TestCase):
    """facts_card：纯事实、确定性、精确合并、显式截断、零形容词。"""
    @staticmethod
    def _series():
        bars = [{"ts": "2026-11-%02dT16:00:00-05:00" % d, "o": 100, "h": 110,
                 "l": 90, "c": 105} for d in range(1, 21)]
        cl = {
            "bis": [{"points": [{"time": 0, "price": 100.0}, {"time": 5, "price": 120.0}],
                     "linestyle": "0"}],
            "xds": [],
            "bi_zss": [{"points": [{"time": 2, "price": 115.0},
                                   {"time": 8, "price": 100.0}], "linestyle": "1"}],
            "mmds": [{"points": {"time": 5, "price": 120.0}, "text": "笔:2B"}],
            "bcs": [{"points": {"time": 5, "price": 120.0}, "text": "笔:QS,PZ"}],
        }
        return {"daily": {"asOf": bars[-1]["ts"], "bars": bars,
                          "indicators": {"chanlun": cl}},
                "4h": {"asOf": bars[-1]["ts"], "bars": bars,
                       "indicators": {"chanlun": cl}}}

    def test_deterministic_and_pure_fact_keys(self):
        s = self._series()
        a = cs.facts_card(s, "US.T", rs={"rs": 70, "rs1m": 94, "rs3m": 29, "rs12m": 96})
        b = cs.facts_card(s, "US.T", rs={"rs": 70, "rs1m": 94, "rs3m": 29, "rs12m": 96})
        self.assertEqual(a, b)
        self.assertEqual(sorted(a.keys()),
                         ["anchor_price_map", "cross_tf_equalities", "meta",
                          "recent_events_diff", "rs", "timeframe_state"])
        self.assertEqual(a["rs"]["rs"], 70)
        self.assertEqual(a["meta"]["closeRef"], 105.0)
        self.assertEqual(a["meta"]["source"], "facts")
        self.assertEqual(a["timeframe_state"]["daily"]["mmds"]["mode"], "batch")
        self.assertIsNone(a["timeframe_state"]["daily"]["mmds"]["items"][0]["first_seen_ts"])
        self.assertEqual(a["recent_events_diff"]["daily"]["mode"], "batch")

    def test_price_ladder_sorted_and_dist_pct(self):
        a = cs.facts_card(self._series(), "US.T")
        ladder = a["anchor_price_map"]
        prices = [x["price"] for x in ladder]
        self.assertEqual(prices, sorted(prices, reverse=True))
        top = ladder[0]
        self.assertEqual(top["price"], 120.0)
        self.assertEqual(top["dist_abs"], 15.0)
        self.assertEqual(top["dist_pct"], round(15.0 / 105.0 * 100, 2))
        self.assertIn("daily.mmd[笔:2B（二买）]", top["sources"])
        self.assertIn("4h.mmd[笔:2B（二买）]", top["sources"])

    def test_cross_tf_exact_equalities(self):
        a = cs.facts_card(self._series(), "US.T")
        eq = a["cross_tf_equalities"]
        self.assertEqual(eq["identical_active_zs"],
                         [{"zd": 100.0, "zg": 115.0, "levels": ["4h", "daily"]}])
        self.assertTrue(any(x["price"] == 120.0 for x in eq["shared_price_anchors"]))

    def test_translate_tag_and_close_zone_enum(self):
        self.assertEqual(cs._translate_tag("笔:2B"), "笔:2B（二买）")
        self.assertEqual(cs._translate_tag("笔:QS,PZ"), "笔:QS（趋势背驰）、PZ（盘整背驰）")
        self.assertEqual(cs._translate_tag("笔:BI/段:XD"),
                         "笔:BI（笔背驰） / 段:XD（段背驰）")
        a = cs.facts_card(self._series(), "US.T")
        self.assertEqual(a["timeframe_state"]["daily"]["close_zone"]["enum"], "inside")
        self.assertEqual(a["timeframe_state"]["daily"]["mmds"]["items"][0]["rule_tag"],
                         "笔:2B（二买）")

    def test_close_ref_and_close_zone_use_daily_close_not_stale_weekly(self):
        """周线旧收盘不得污染参考收盘、各周期 close_zone 与价位阶梯距离。"""
        s = self._series()
        weekly_bars = [dict(b, c=120) for b in s["daily"]["bars"]]
        s["weekly"] = {"asOf": s["daily"]["asOf"], "bars": weekly_bars,
                       "indicators": {"chanlun": s["daily"]["indicators"]["chanlun"]}}
        a = cs.facts_card(s, "US.T")
        self.assertEqual(a["meta"]["closeRef"], 105.0)
        self.assertEqual(a["meta"]["asOfTs"], s["daily"]["asOf"])
        for lv in ("weekly", "daily", "4h"):
            self.assertEqual(a["timeframe_state"][lv]["close_zone"]["enum"], "inside")
            self.assertEqual(a["timeframe_state"][lv]["close_zone"]["pos_in_zs_pct"], 33.33)
        self.assertEqual(a["anchor_price_map"][0]["dist_abs"], 15.0)

    def test_truncation_flag_explicit(self):
        s = self._series()
        st = s["daily"]["indicators"]["chanlun"]
        st["mmds"] = [{"points": {"time": 5, "price": 120.0 + i}, "text": "笔:2B"}
                      for i in range(20)]
        a = cs.facts_card(s, "US.T")
        ev = a["timeframe_state"]["daily"]["mmds"]
        self.assertTrue(ev["truncated"])
        self.assertEqual(ev["shown"], 14)
        self.assertEqual(ev["total"], 20)

    def test_cent_level_price_align(self):
        """仅合并 |价差| <= 0.01 的分币噪声，不合并更远的价位。"""
        s = self._series()
        d = s["daily"]["indicators"]["chanlun"]
        d["mmds"] = [
            {"points": {"time": 5, "price": 255.45}, "text": "笔:2B"},
            {"points": {"time": 6, "price": 255.46}, "text": "笔:3B"},
            {"points": {"time": 7, "price": 255.50}, "text": "笔:1B"},
        ]
        s["4h"] = {"asOf": s["daily"]["asOf"], "bars": s["daily"]["bars"],
                   "indicators": {"chanlun": {"bis": [], "xds": [], "bi_zss": [],
                                              "xd_zss": [], "mmds": d["mmds"], "bcs": []}}}
        a = cs.facts_card(s, "US.T")
        ladder = a["anchor_price_map"]
        prices = [r["price"] for r in ladder]
        self.assertIn(255.46, prices)      # 255.45 与 255.46 合并到代表价 255.46
        self.assertNotIn(255.45, prices)
        self.assertIn(255.50, prices)      # 差 0.04 不合并
        row = next(r for r in ladder if r["price"] == 255.46)
        self.assertIn("daily.mmd[笔:2B（二买）]", row["sources"])
        self.assertIn("4h.mmd[笔:3B（三买）]", row["sources"])
        # 连续 1 分钱 11.13/11.12/11.11 全并到簇首 11.13（贪心吸收会漏掉 11.11）
        s2 = self._series()
        d2 = s2["daily"]["indicators"]["chanlun"]
        d2["mmds"] = [
            {"points": {"time": 5 + i, "price": 11.13 - 0.01 * i}, "text": "笔:2B"}
            for i in range(3)
        ]
        a2 = cs.facts_card(s2, "US.T")
        p2 = [r["price"] for r in a2["anchor_price_map"]]
        self.assertIn(11.13, p2)
        self.assertNotIn(11.12, p2)
        self.assertNotIn(11.11, p2)

    def test_no_adjective_in_rule_tags(self):
        a = cs.facts_card(self._series(), "US.T")
        blob = json.dumps(a, ensure_ascii=False)
        for word in ("阻力", "支撑", "看空", "看多", "入场", "强势", "弱势", "洗盘"):
            self.assertNotIn(word, blob)

    def test_replay_fields_on_real_bars(self):
        """给 config 时逐根回放补 first_seen_ts / lag_bars / evidence / DD·GG / diff。"""
        import chanlun
        bars = _spy_bars("daily")
        cfg = _cfg()
        cl = chanlun.compute(bars, cfg)
        s = {"daily": {"asOf": bars[-1]["ts"], "bars": bars,
                       "indicators": {"chanlun": cl}}}
        a = cs.facts_card(s, "US.SPY", config=cfg)
        m = a["meta"]
        self.assertEqual(m["configHash"], cs._config_hash(cfg))
        self.assertTrue(m["asOfTs"].endswith(m["tz"]))
        self.assertEqual(m["engineVersion"], "chanlun-pro-replica@a0f49c0")
        self.assertIn("c", m["levels"]["daily"]["latestBar"])
        st = a["timeframe_state"]["daily"]
        self.assertEqual(st["mmds"]["mode"], "replay")
        self.assertEqual(a["recent_events_diff"]["daily"]["mode"], "replay")
        self.assertIn("dd", st["active_zs"])
        self.assertIn("gg", st["active_zs"])
        self.assertIn("lines", st["active_zs"])
        self.assertIn("zg_locked", st["active_zs"])
        self.assertIn("zg_cap", st["active_zs"])
        self.assertIn("zd_locked", st["active_zs"])
        self.assertIn("zd_cap", st["active_zs"])
        # zg_locked 是布尔、zg_cap 是数值且 >= zg（已锁死时相等、半静态时给封顶）
        self.assertIsInstance(st["active_zs"]["zg_locked"], bool)
        self.assertGreaterEqual(st["active_zs"]["zg_cap"], st["active_zs"]["zg"])
        # 与 ZG 对称：zd_locked 是布尔、zd_cap <= zd（已锁死时相等、半静态时给封底）
        self.assertIsInstance(st["active_zs"]["zd_locked"], bool)
        self.assertLessEqual(st["active_zs"]["zd_cap"], st["active_zs"]["zd"])
        # 有信号的事件必须带 anchor_ts / first_seen_ts / lag_bars
        ev = st["mmds"]["items"][-1]
        self.assertIsNotNone(ev["anchor_ts"])
        self.assertIsNotNone(ev["first_seen_ts"])
        self.assertIsInstance(ev["lag_bars"], int)
        self.assertGreaterEqual(ev["lag_bars"], 0)
        # 背驰事件带力度证据
        bcev = st["bcs"]["items"][-1]
        self.assertIsNotNone(bcev["evidence"])
        self.assertIn("bc", bcev["evidence"][0])
        # 无形容词（含回放字段整体）
        blob = json.dumps(a, ensure_ascii=False)
        for word in ("阻力", "支撑", "看空", "看多", "入场", "强势", "弱势", "洗盘"):
            self.assertNotIn(word, blob)

    def test_zg_lock_two_states(self):
        """_zg_lock：前三笔锁死 vs 第3笔未完且 H3<min(H1,H2) 的半静态封顶。"""
        class _L:
            def __init__(self, high, done):
                self.zs_high = high
                self._done = done

            def is_done(self):
                return self._done

        class _Z:
            def __init__(self, lines, zg):
                self.lines = lines
                self.zg = zg

        # 第3笔未完成、H3=640 < min(H1,H2)=645 → 半静态，封顶 645
        half = _Z([_L(700, True), _L(650, True), _L(645, True), _L(640, False)], 640.0)
        self.assertEqual(chanlun._zg_lock(half), (False, 645.0))
        # 第3笔已完成 → 锁死，zg_cap = 当前 zg
        done = _Z([_L(700, True), _L(650, True), _L(645, True), _L(640, True)], 640.0)
        self.assertEqual(chanlun._zg_lock(done), (True, 640.0))
        # 第3笔未完成但 H3 已越过 min(H1,H2) → 已锁死在封顶值
        over = _Z([_L(700, True), _L(650, True), _L(645, True), _L(648, False)], 645.0)
        self.assertEqual(chanlun._zg_lock(over), (True, 645.0))
        # 构成笔不足 → 不造值
        self.assertEqual(chanlun._zg_lock(_Z([_L(1, True)] * 3, 1.0)), (None, None))

    def test_zd_lock_two_states(self):
        """_zd_lock：与 _zg_lock 对称，前三笔锁死 vs 第3笔未完且 L3>max(L1,L2) 的半静态封底。"""
        class _L:
            def __init__(self, low, done):
                self.zs_low = low
                self._done = done

            def is_done(self):
                return self._done

        class _Z:
            def __init__(self, lines, zd):
                self.lines = lines
                self.zd = zd

        # 第3笔未完成、L3=140 > max(L1,L2)=130 → 半静态，封底 130
        half = _Z([_L(100, True), _L(125, True), _L(130, True), _L(140, False)], 140.0)
        self.assertEqual(chanlun._zd_lock(half), (False, 130.0))
        # 第3笔已完成 → 锁死，zd_cap = 当前 zd
        done = _Z([_L(100, True), _L(125, True), _L(130, True), _L(140, True)], 140.0)
        self.assertEqual(chanlun._zd_lock(done), (True, 140.0))
        # 第3笔未完成但 L3 已跌破 max(L1,L2) → 已锁死在封底值
        over = _Z([_L(100, True), _L(125, True), _L(130, True), _L(120, False)], 130.0)
        self.assertEqual(chanlun._zd_lock(over), (True, 130.0))
        # 构成笔不足 → 不造值
        self.assertEqual(chanlun._zd_lock(_Z([_L(1, True)] * 3, 1.0)), (None, None))

    def test_norm_tag_matches_chart_maps(self):
        """引擎 name/type 推导到 chart 缩写，中文表只留一份。"""
        import chanlun_chart
        # 用 chart 源码里的映射表核对（不另抄一份）
        with open(chanlun_chart.__file__, encoding="utf-8") as f:
            src = f.read()
        for name, abbr in (
            ("1buy", "1B"), ("2buy", "2B"), ("l2buy", "L2B"), ("3buy", "3B"),
            ("l3buy", "L3B"), ("1sell", "1S"), ("2sell", "2S"), ("l2sell", "L2S"),
            ("3sell", "3S"), ("l3sell", "L3S"),
            ("bi", "BI"), ("xd", "XD"), ("zsd", "ZSD"), ("qsd", "QSD"),
            ("pz", "PZ"), ("qs", "QS"),
        ):
            self.assertEqual(cs._norm_tag(name), abbr)
            self.assertIn('"%s": "%s"' % (name, abbr), src)
            self.assertIn(abbr, cs._TAG_CN)
        self.assertEqual(cs._translate_tag("2B"), "2B（二买）")
        self.assertEqual(cs._translate_tag("笔:QS,PZ"), "笔:QS（趋势背驰）、PZ（盘整背驰）")

    def test_new_fact_fields_and_diff_no_bare_tokens(self):
        """纯事实补充字段到位，增量 diff 原地翻译、不露裸 bar 下标/缩写。"""
        import chanlun
        bars = _spy_bars("daily")
        cfg = _cfg()
        cl = chanlun.compute(bars, cfg)
        s = {"daily": {"asOf": bars[-1]["ts"], "bars": bars,
                       "indicators": {"chanlun": cl}}}
        a = cs.facts_card(s, "US.SPY", config=cfg)
        st = a["timeframe_state"]["daily"]
        self.assertIn("active_xd_zs", st)
        self.assertIn("xd_strokes", st)
        self.assertIn("xd_zss", st["counts"])
        ev = st["mmds"]["items"][-1]
        self.assertIn("bars_ago", ev)
        self.assertIsInstance(ev["bars_ago"], int)
        if ev["ref_anchor"] is not None:
            self.assertIn("zd", ev["ref_anchor"][0])
        bcev = st["bcs"]["items"][-1]
        for key in ("curr_bars", "curr_range_pct", "curr_macd_hist_sum",
                    "compare_bars", "compare_range_pct", "macd_hist_up_sum", "macd_hist_down_sum"):
            self.assertIn(key, bcev["evidence"][0])
        # 黄白线（DIF/DEA）末端与区间数值随背驰力度证据下发
        for key in ("curr_dif", "curr_dea", "dif", "dea"):
            self.assertIn(key, bcev["evidence"][0])
            for k in ("end", "max", "min"):
                self.assertIn(k, bcev["evidence"][0][key])
        # lag_bars 非负（= 首现前缀 - 锚点），is_done 为 bool/None
        for kind in ("mmds", "bcs"):
            for x in st[kind]["items"]:
                if x["lag_bars"] is not None:
                    self.assertGreaterEqual(x["lag_bars"], 0)
                self.assertIn(x["is_done"], (True, False, None))
        self.assertIn("dist_to_zg_pct", st["close_zone"])
        # 增量 diff 项只含 anchor_ts / rule_tag / from_ts / to_ts，无裸 text/anchor/from/to
        d = a["recent_events_diff"]["daily"]
        for key in ("added", "removed"):
            for x in d[key]:
                self.assertEqual(sorted(x.keys()), ["anchor_ts", "rule_tag"])
                if x["rule_tag"] != "—":
                    self.assertIn("（", x["rule_tag"])
        for x in d["mutated"]:
            self.assertEqual(sorted(x.keys()), ["from_ts", "to_ts"])
        # 价位阶梯来源标签已原地翻译，且每行带 in_window 布尔
        self.assertIn("in_window", a["anchor_price_map"][0])
        self.assertEqual(a["meta"]["ladderWindowPct"], cs._LADDER_WINDOW_PCT)
        ladder_src = json.dumps(a["anchor_price_map"], ensure_ascii=False)
        self.assertNotIn("mmd[笔:2B]", ladder_src)


if __name__ == "__main__":
    unittest.main()
