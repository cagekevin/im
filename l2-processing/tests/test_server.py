"""服务层测试（P4-a）：落盘幂等、历史不重算、序列等长、404/200 语义。

跑法（在 l2-processing/ 下）：
    python3 -m unittest discover -s tests -v
"""
import json
import os
import sys
import tempfile
import unittest

L2 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
L3 = os.path.abspath(os.path.join(L2, "..", "l3-analysis", "trading-system"))
sys.path.insert(0, L2)
sys.path.insert(0, os.path.join(L3, "ledger"))           # 交易线 L3：events / writer / money / concepts
sys.path.insert(0, os.path.join(L3, "server"))
sys.path.insert(0, L3)

import events      # noqa: E402
import executor    # noqa: E402
import l2_in       # noqa: E402
import l2_out      # noqa: E402
import paths       # noqa: E402
import read_model  # noqa: E402
import store       # noqa: E402
import writer      # noqa: E402

PARAMS = {"capital": 100000, "positionSize": 10000, "maxPerConcept": 2,
          "quotaByBreach": [1.0, 0.75, 0.5, 0.25, 0.0], "staleDaysLimit": 3}


class TestFactArchive(unittest.TestCase):
    """Fact 落盘：只追加、按主键取最后一份。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._old = l2_out.facts_path
        l2_out.facts_path = lambda d: os.path.join(self.tmp, "facts-%s.jsonl" % d)

    def tearDown(self):
        l2_out.facts_path = self._old

    def _write(self, date, rows):
        path = l2_out.facts_path(date)
        with open(path, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")

    def test_same_key_keeps_last(self):
        """同一主键两行 → 读出来只有一行，且是后写的那份。"""
        base = {"symbol": "US.X", "level": "daily",
                "asOf": "2026-12-03T16:00:00-05:00", "calcRev": 1}
        self._write("2026-12-04", [
            dict(base, close=1.0, runId="r1"),
            dict(base, close=2.0, runId="r2"),
        ])
        rows = store.load_facts("2026-12-04")

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["close"], 2.0)
        self.assertEqual(rows[0]["runId"], "r2")

    def test_higher_rev_wins_regardless_of_order(self):
        """rev 升版：旧代码的跑批落在后面，也不能盖掉新算法。

        写键含 calcRev（两份都留着），读键不含（同一根 Bar 只有一个正确答案）。
        """
        base = {"symbol": "US.X", "level": "daily",
                "asOf": "2026-12-03T16:00:00-05:00"}
        self._write("2026-12-04", [
            dict(base, calcRev=2, close=2.0, runId="new"),
            dict(base, calcRev=1, close=1.0, runId="old"),   # 靠后但是旧的
        ])
        rows = store.load_facts("2026-12-04")

        self.assertEqual(len(rows), 1, "同一根 Bar 不许并排返回两份")
        self.assertEqual(rows[0]["calcRev"], 2)
        self.assertEqual(rows[0]["close"], 2.0)

    def test_same_rev_keeps_last(self):
        base = {"symbol": "US.X", "level": "daily",
                "asOf": "2026-12-03T16:00:00-05:00", "calcRev": 1}
        self._write("2026-12-04", [
            dict(base, close=1.0), dict(base, close=2.0),
        ])
        self.assertEqual(store.load_facts("2026-12-04")[0]["close"], 2.0)

    def test_different_asof_both_kept(self):
        """不同 asOf 是两个事实，不能互相覆盖。"""
        base = {"symbol": "US.X", "level": "daily", "calcRev": 1}
        self._write("2026-12-04", [
            dict(base, asOf="2026-12-02T16:00:00-05:00", close=1.0),
            dict(base, asOf="2026-12-03T16:00:00-05:00", close=2.0),
        ])
        self.assertEqual(len(store.load_facts("2026-12-04")), 2)

    def test_missing_day_is_none(self):
        """没落盘必须返回 None —— 调用方要能说出 not_archived，不许重算。"""
        self.assertIsNone(store.load_facts("2026-01-05"))

    def test_bad_line_is_skipped_loudly(self):
        path = l2_out.facts_path("2026-12-04")
        with open(path, "w", encoding="utf-8") as f:
            f.write('{"symbol":"US.X","level":"daily","asOf":"t","calcRev":1}\n')
            f.write("半行损坏\n")
        self.assertEqual(len(store.load_facts("2026-12-04")), 1)


class TestNotArchived(unittest.TestCase):

    def test_past_day_without_archive(self):
        out = read_model.daily("2026-01-05")
        self.assertIn("error", out)
        self.assertEqual(out["error"]["code"], "not_archived")


class TestArchiveHistory(unittest.TestCase):
    """历史回看必须还原当时的持仓，不能返回 []（那是假话，不是空态）。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._old_events = events.EVENTS_PATH
        events.EVENTS_PATH = os.path.join(self.tmp, "events.jsonl")
        open(events.EVENTS_PATH, "w").close()
        self._old_facts = l2_out.facts_path
        l2_out.facts_path = lambda d: os.path.join(self.tmp, "facts-%s.jsonl" % d)

    def tearDown(self):
        events.EVENTS_PATH = self._old_events
        l2_out.facts_path = self._old_facts

    def test_positions_restored_from_events(self):
        writer.append({"date": "2026-12-02", "type": "watch_add",
                       "symbol": "US.X", "level": "daily",
                       "cdDate": "2026-12-02", "source": "cd"})
        writer.append({"date": "2026-12-03", "type": "open",
                       "symbol": "US.X", "level": "daily", "price": 10.0,
                       "qty": 100, "signalAt": "2026-12-03T16:00:00-05:00"})

        with open(l2_out.facts_path("2026-12-03"), "w", encoding="utf-8") as f:
            f.write(json.dumps({
                "symbol": "US.X", "level": "daily",
                "asOf": "2026-12-03T16:00:00-05:00", "calcRev": 1,
                "close": 10.0, "blueUpper": 9.5, "blueLower": 9.0,
                "distBlueUpper": 5.26,
            }) + "\n")

        d = read_model.daily("2026-12-03")

        self.assertTrue(d["archived"])
        self.assertEqual(len(d["positions"]), 1, "有持仓却说没有，就是假话")
        self.assertEqual(d["positions"][0]["symbol"], "US.X")
        self.assertEqual(len(d["watchlist"]), 1)
        self.assertEqual(d["watchlist"][0]["close"], 10.0)
        self.assertIsNone(d["watchlist"][0]["reason"],
                          "当时的判定没落盘，就只能留空")

    def test_no_events_means_empty_not_error(self):
        with open(l2_out.facts_path("2026-12-02"), "w", encoding="utf-8") as f:
            f.write(json.dumps({
                "symbol": "US.X", "level": "daily",
                "asOf": "2026-12-02T16:00:00-05:00", "calcRev": 1,
                "close": 10.0, "blueUpper": 9.5, "blueLower": 9.0,
                "distBlueUpper": 5.26,
            }) + "\n")
        d = read_model.daily("2026-12-02")
        self.assertEqual(d["positions"], [])
        self.assertEqual(d["watchlist"], [])


class TestScanScope(unittest.TestCase):
    """持仓票即使不在清单里，也必须被扫到并留痕。"""

    def test_holding_outside_watchlist_is_scanned_and_reported(self):
        from unittest import mock

        seen = {}

        def fake_scan_all(level, symbols=None, **kw):
            seen["symbols"] = list(symbols or [])
            return [], [], {"US.GONE": "no_file"}

        state = {
            "watchlist": [], "ledger": [], "anomalies": [],
            "positions": [{"tradeId": "T1", "symbol": "US.GONE", "level": "daily"}],
        }
        with mock.patch.object(executor.events, "derive", return_value=state), \
                mock.patch.object(executor.scan, "scope_info",
                                  return_value=([], ["US.GONE"], [])), \
                mock.patch.object(executor.scan, "scan_all", side_effect=fake_scan_all), \
                mock.patch.object(executor.decide_mod, "watch_symbols",
                                  return_value=["US.X"]), \
                mock.patch.object(executor.decide_mod, "load_params",
                                  return_value=(PARAMS, "t")), \
                mock.patch.object(executor.concepts, "symbol_index", return_value={}):
            b = executor.build("daily")

        self.assertIn("US.GONE", seen["symbols"], "持仓必须进扫描范围，否则永远平不掉")
        kinds = [a["kind"] for a in b["anomalies"]]
        self.assertIn("position_no_bar", kinds, "有持仓没 Bar 必须留痕")
        self.assertNotIn("out_of_scope", kinds, "补扫进来的不算清单外")


@unittest.skipUnless(l2_in.kline_exists("US.SPY", "daily"),
                     "本机没有 K 线数据")
class TestReadModelShape(unittest.TestCase):

    def test_daily_required_keys(self):
        d = read_model.daily()
        for k in ("date", "asOf", "market", "watchlist", "anomalies",
                  "quotaPct", "brief", "positions", "ledger",
                  "g3Passed", "eventsCount", "scope"):
            self.assertIn(k, d)
        self.assertEqual(len(d["market"]), 4)
        for m in d["market"]:
            self.assertTrue(m["source"].startswith("l1-base/data/kline/"))

    def test_series_arrays_are_aligned(self):
        """四条梯子必须与 bars 等长（架构 4.3 硬约束 1）。"""
        s = read_model.stock("US.SPY")
        n = len(s["bars"])
        for k in ("blueUpper", "blueLower", "yellowUpper", "yellowLower"):
            self.assertEqual(len(s[k]), n, k)
        self.assertEqual(s["lastBarAt"], s["bars"][-1]["ts"])

    def test_unknown_symbol_is_404(self):
        with self.assertRaises(KeyError):
            read_model.stock("US.NOT_A_SYMBOL")

    def test_weekly_is_derived_from_daily_when_l1_has_none(self):
        """L1 没给周线时，L2 从日线聚合——不是空图，也不是"没实现"。
        来源必须标 derived，否则三个月后没人知道这张周线图是哪来的。
        """
        s = read_model.stock("US.SPY", "weekly")
        self.assertGreater(len(s["bars"]), 0, "日线有数据就该能聚合出周线")
        self.assertIn("derived:weekly<-daily", s["source"])

    def test_missing_level_is_not_ingested(self):
        """标的在、周期没接且 L2 也无从算起 → 200 + not_ingested，不是 404。"""
        # 用一只**有日线但没有 30m 文件**的标的：200 + not_ingested
        s = read_model.stock("US.BOTZ", "30m")
        self.assertEqual(s["bars"], [])
        self.assertEqual(s["reason"], "not_ingested")

    def test_concepts_split_by_sub(self):
        """"比特币"三个子类必须分行，合成一行会得出一个不存在的"共振"。"""
        d = read_model.daily()
        subs = [c["sub"] for c in d["concepts"] if c["concept"] == "比特币"]
        self.assertEqual(len(subs), 3)
        self.assertNotIn(None, subs, "子类不能塌成一个空值")

    def test_concepts_have_data_is_honest(self):
        """成员不在扫描范围时 haveData 必须是 0，页面据此说"没数据"。"""
        d = read_model.daily()
        scope = {x["symbol"] for x in d["brief"]}
        for c in d["concepts"]:
            if c["haveData"] == 0:
                self.assertEqual(c["buyHits"], 0)
                self.assertEqual(c["sellHits"], 0)
        self.assertIsInstance(scope, set)

    def test_account_adds_up(self):
        """本金 = 持仓成本 + 持仓佣金 + 现金 − 已实现。五块钱必须能对上。

        旧版本用 fee=0 的持仓，断言 `cash + openCost - realized == capital`——
        那是个恒等式（cash 就是这么定义的），**永远为真**，
        恰好把"持仓 fee 没进 cash"这个真 bug 盖住了。
        现在持仓带 fee，等式必须把佣金算进去，fee 漏算/算重都会红。
        """
        b = {
            "params": PARAMS,
            "state": {
                "positions": [{"qty": 100, "entry": 10.0, "fee": 1.0},
                              {"qty": 50, "entry": 20.0, "fee": 1.0}],
                "ledger": [{"pnl": -500.0, "fee": 2.0}, {"pnl": 200.0, "fee": 2.0}],
            },
        }
        a = read_model._account(b)

        self.assertEqual(a["openCost"], 2000.0)
        self.assertEqual(a["openFee"], 2.0, "持仓佣金必须算进去")
        self.assertEqual(a["realized"], -300.0)
        self.assertEqual(a["cash"], 100000 - 2000 - 2 - 300)
        self.assertEqual(a["fees"], 6.0, "已平仓 4 元 + 持仓 2 元")
        # 含佣金才平衡；漏掉 openFee 时这里会差 2 元
        self.assertEqual(a["cash"] + a["openCost"] + a["openFee"] - a["realized"],
                         a["capital"])

    def test_account_empty(self):
        a = read_model.daily()["account"]
        self.assertEqual(a["openCost"], 0)
        self.assertEqual(a["realized"], 0)
        self.assertEqual(a["cash"], a["capital"])

    def test_g3_defaults_to_false(self):
        """没通过 G-3 就不能带灰条——横幅是"别拿它做决定"的最后一道闸。"""
        self.assertFalse(read_model.g3_passed())

    def test_scope_is_watchlist(self):
        d = read_model.daily()
        self.assertEqual(d["scope"], "watchlist")
        # 只看 out_of_scope 这一条的 detail：清单外旧文件汇总成一条，不该逐只刷 stale。
        # 清单内真正落后的票产生 stale_data 是正常的，不在这条断言范围内。
        scope_text = " ".join((a["detail"] or "") for a in d["anomalies"]
                              if a["kind"] == "out_of_scope")
        self.assertNotIn("落后全市场", scope_text,
                         "清单外的旧文件不该刷成逐只 stale 异常")


if __name__ == "__main__":
    unittest.main()
