"""多周期共振：并列计数（2026-12-05 用户定的口径）。

覆盖两件事：
  1. 算法口径 —— 数"几个周期同时出信号"，不是"从大级别起算连续几层"
  2. 窗口口径 —— 每个周期看自己"5 个交易日"的根数，不是同一根 Bar

以及一个被这次改动暴露出来的老 bug：
  `decide.sort_key` 里 `0 if r is None else 1` 写反了，
  让"共振算不出"排到了所有票前面。
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (HERE, os.path.join(HERE, "..", "l1-base"),
          os.path.join(HERE, "..", "l3-analysis", "trading_system")):
    if p not in sys.path:
        sys.path.insert(0, p)

import periods
import resonance


class TestWindowSizes(unittest.TestCase):
    """窗口 = 该级别"5 个交易日"的根数。PRD 2.4 定死：周1/日5/4h10/2h20/30m65。"""

    def test_prd_values(self):
        want = {"weekly": 1, "daily": 5, "4h": 10, "2h": 20, "30m": 65}
        for lv, n in want.items():
            self.assertEqual(
                periods.bars_per_5_days(lv), n,
                "%s 的 5 日窗口应该是 %d 根" % (lv, n))

    def test_not_derived_from_minutes(self):
        """不能用 6.5 小时 ÷ 周期分钟数 推——实测 4h 一天 2 根，不是 1.6 根。

        按分钟推：4h → 5*390//240 = 8 根；实测应为 10 根。
        这个测试守的就是"别把公式写回按分钟推"。
        """
        self.assertNotEqual(
            periods.bars_per_5_days("4h"), 5 * 390 // 240,
            "4h 窗口又变回按分钟推了（实测每天 2 根，5 天 10 根）")
        self.assertNotEqual(
            periods.bars_per_5_days("2h"), 5 * 390 // 120,
            "2h 窗口又变回按分钟推了（实测每天 4 根，5 天 20 根）")


class TestCDFeedSize(unittest.TestCase):
    """CD 计算要喂多少根：预热 + 窗口，再乘预留。

    为什么这不是"优化"而是正确性（2026-12-05）：
      · 只喂窗口根数 → 算出来的信号和全历史完全不同
        （实测 PLmain 全历史 19 次 CD，只喂最后 5 根算出 0 次）
      · 喂全历史 → 对，但浪费（日线 747 根，其中 500+ 根对结果没影响）

    实测依据（123 只日线标的）：
      喂 100 根 → 1 只不一致（US.MSTR）
      喂 150 根 → 0 只不一致   ← 预热取这个
      喂 232 根（150+5，×1.5）→ 0 只不一致，且只读 747 根的 31%
    """

    def test_warmup_is_measured_not_guessed(self):
        """预热根数必须够大：实测 100 根不够（MSTR 会错），150 根才够。"""
        self.assertGreaterEqual(
            periods.CD_WARMUP_BARS, 150,
            "预热 < 150 根时 US.MSTR 的 CD 结果与全历史不一致")

    def test_feed_covers_window_plus_warmup(self):
        """喂的根数必须 ≥ 预热 + 窗口。"""
        for lv in ("weekly", "daily", "4h", "2h", "30m"):
            win = periods.bars_per_5_days(lv)
            need = periods.cd_bars_needed(lv)
            self.assertGreaterEqual(
                need, periods.CD_WARMUP_BARS + win,
                "%s 喂 %d 根，不够 预热%d+窗口%d" % (lv, need, periods.CD_WARMUP_BARS, win))

    def test_never_feeds_only_window(self):
        """**不许退回"只喂窗口"**——那是错的，不是省内存。"""
        for lv in ("daily", "30m"):
            win = periods.bars_per_5_days(lv)
            need = periods.cd_bars_needed(lv)
            self.assertGreater(
                need, win * 2,
                "%s 只喂了 %d 根（窗口 %d）——CD 是 MACD 类公式，必须带预热"
                % (lv, need, win))

    def test_reserve_is_applied(self):
        """预留系数必须 > 1（给极端行情和数据缺口留余量）。"""
        self.assertGreater(periods.CD_RESERVE, 1.0,
                           "预留系数必须大于 1，否则「实测刚够」没有余量")


class TestCounting(unittest.TestCase):
    """并列计数：有几个周期命中就是几级。"""

    def test_single_level(self):
        n, chain = resonance.count({"daily": [{"kind": "cd_buy"}]})
        self.assertEqual(n, 1)

    def test_three_levels(self):
        sigs = {"daily": [{"kind": "cd_buy"}],
                "4h": [{"kind": "cd_buy"}],
                "2h": [{"kind": "cd_buy"}]}
        n, chain = resonance.count(sigs)
        self.assertEqual(n, 3, "三个周期命中就是 3 级")

    def test_big_level_absent_does_not_block(self):
        """**这是口径的核心**：周线没有 CD，不该让日线+4h 的共振变成 0。

        PRD 原文是"大级别过滤，断了就停"，用户改成并列计数。
        这个测试守的就是"没有层级过滤"。
        """
        sigs = {"daily": [{"kind": "cd_buy"}], "4h": [{"kind": "cd_buy"}]}
        n, _ = resonance.count(sigs)
        self.assertEqual(n, 2,
                         "weekly 没命中不该阻断 daily+4h —— 现在是并列计数，不是层级过滤")

    def test_all_five(self):
        sigs = {lv: [{"kind": "cd_buy"}] for lv in resonance.DEFAULT_LEVELS}
        n, chain = resonance.count(sigs)
        self.assertEqual(n, 5)

    def test_direction_separated(self):
        """抄底链只跟抄底链共振，卖出链只跟卖出链共振。"""
        sigs = {"daily": [{"kind": "cd_buy"}],
                "4h": [{"kind": "cd_sell"}]}
        self.assertEqual(resonance.count(sigs, "buy")[0], 1)
        self.assertEqual(resonance.count(sigs, "sell")[0], 1)

    def test_zero_when_nothing(self):
        n, chain = resonance.count({})
        self.assertEqual(n, 0)
        self.assertEqual(len(chain), len(resonance.DEFAULT_LEVELS))


class TestSortPutsUnknownLast(unittest.TestCase):
    """共振级算不出的票必须排**最后**，不许排最前面。

    2026-12-05 发现的真 bug：`0 if r is None else 1` 让 None 变成第一组，
    排在了所有算得出的前面。之前看不出来是因为 resonance 一直是 None，
    所有票都在同一组，排序退化后不影响结果。

    ⚠️ 这个测试**必须调真的 decide()**，不能复刻排序逻辑——
    复刻的话，代码里的 bug 和测试里的"正确版本"互不相干，改坏了也不会红。
    （第一版就是复刻的，故意把 decide.py 改回 bug 版本，测试照样绿。那是假测试。）
    """

    def setUp(self):
        import decide
        self.decide = decide

    def _make(self, symbol, resonance_value, cd_date="2026-12-01"):
        """造一个能走到排序阶段的场景：信号 + Fact + 观察池条目。"""
        import scan
        sig = scan.Signal(
            symbol=symbol, level="daily", asOf="2026-12-01T16:00:00-05:00",
            kind="cross_up", prevClose=9.0, curClose=11.0,
            prevLevelValue=10.0, curLevelValue=10.5,
            observedAt="2026-12-01T16:00:00-05:00")
        fact = scan.Fact(
            symbol=symbol, level="daily", asOf="2026-12-01T16:00:00-05:00",
            close=11.0, open=10.0, high=11.2, low=9.9,
            blueUpper=10.5, blueLower=9.5, blueMid=10.0,
            yellowUpper=12.0, yellowLower=9.0, yellowMid=10.5,
            position=2, blueOverYellow=False, bars=300)
        watch = {"symbol": symbol, "level": "daily", "cdDate": cd_date,
                 "direction": "buy", "source": "cd", "resonance": resonance_value}
        return sig, fact, watch

    def _run(self, specs):
        """specs = [(symbol, resonance), ...] → 按 rank 排好的 symbol 列表。"""
        signals, facts, watchlist = [], [], []
        for sym, r in specs:
            sig, fact, w = self._make(sym, r)
            signals.append(sig)
            facts.append(fact)
            watchlist.append(w)
        state = {"watchlist": watchlist, "positions": [], "ledger": [], "anomalies": []}
        params = {"capital": 100000, "positionSize": 10000, "maxPerConcept": 2,
                  "quotaByBreach": [1.0, 0.75, 0.5, 0.25, 0.0], "staleDaysLimit": 3,
                  "commission": {"perOrder": 1.0}}
        out = self.decide.decide(
            date="2026-12-01", facts=facts, signals=signals, state=state,
            params=params, breach_count=0, concepts={},
            observed_at="2026-12-01T17:00:00-05:00")
        # rank 只在 quota_insufficient 的 skip 上有；这里改成看决策顺序：
        # 前面的会开仓（rank 空），后面的会因额度不足被拒（带 rank）
        return [d.symbol for d in out if d.action in ("open", "skip")
                and d.reason != "not_in_pool"]

    def test_unknown_sorts_last(self):
        """共振算不出的排最后：额度只够开 1 笔时，先开共振 1 级的那只。"""
        order = self._run([("US.UNKNOWN", None), ("US.KNOWN", 1)])
        self.assertEqual(
            order[0], "US.KNOWN",
            "共振 1 级应该先开，'算不出'的排后面（实际顺序：%s）" % order)

    def test_higher_resonance_first(self):
        order = self._run([("US.R1", 1), ("US.R3", 3)])
        self.assertEqual(order[0], "US.R3", "共振 3 级应该先开（实际：%s）" % order)

    def test_full_order(self):
        order = self._run([("US.C", None), ("US.B", 1), ("US.A", 3)])
        self.assertEqual(order[:2], ["US.A", "US.B"],
                         "顺序应是 3级 → 1级 → 算不出（实际：%s）" % order)


if __name__ == "__main__":
    unittest.main()
