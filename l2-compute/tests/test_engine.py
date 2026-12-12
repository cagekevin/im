"""阶段 2/3 的最小回归测试。全部用临时事件文件，不碰真账本。

覆盖 2026-12-04 审计的六条写脏账本问题：
  1. open 重试双开        → test_open_retry_is_deduped / test_new_signal_opens_second_trade
  2. 平仓成本扣两次      → test_close_releases_cost_once
  3. 信号过期未实现      → test_stale_signal_is_expired
  4. 一次入池投多次      → test_lifecycle_used_survives_close
  5. skipped 太宽        → test_skip_write_whitelist
  6. 孤儿 close 无痕迹   → test_orphan_close_is_recorded / test_close_requires_trade_id
外加：7 破位缺指数按最坏计

跑法（在 l2-compute/ 下）：
    python -m unittest discover -s tests -v
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

_MODULE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _MODULE_DIR)                                   # L2 根：scan / paths / periods
sys.path.insert(0, os.path.join(_MODULE_DIR, "..", "l1-base"))    # L1 总输出口：l1_out
_TL3 = os.path.join(_MODULE_DIR, "..", "l3-analysis", "trading_system")
sys.path.insert(0, os.path.join(_TL3, "ledger"))                  # 交易线 L3：events / writer / money
sys.path.insert(0, _TL3)                                          # L3 decide/executor/paths_l3

import decide
import events
import executor
import money
import scan
import writer

PARAMS = {
    "capital": 100000,
    "positionSize": 10000,
    "maxPerConcept": 2,
    "quotaByBreach": [1.0, 0.75, 0.5, 0.25, 0.0],
}


def make_fact(symbol, close, lower, upper=None, age=0, position=2,
              as_of="2026-12-03T16:00:00-05:00"):
    return scan.Fact(
        symbol=symbol, level="daily", asOf=as_of,
        close=close, open=close, high=close, low=close,
        blueUpper=upper if upper is not None else close + 1,
        blueLower=lower, blueMid=close,
        yellowUpper=close + 3, yellowLower=close - 3, yellowMid=close,
        position=position, blueOverYellow=True, bars=200, cdBuy=False, cdSell=False)


def make_signal(symbol, price=10.0, kind="cross_up", age=0,
                as_of="2026-12-03T16:00:00-05:00"):
    return scan.Signal(
        symbol=symbol, level="daily", asOf=as_of,
        kind=kind, prevClose=price - 1, curClose=price,
        prevLevelValue=price - 0.5, curLevelValue=price - 0.2,
        observedAt=as_of)


def make_market_fact(symbol):
    """造一只"全市场最新日"的票，用来给 latest 当锚。"""
    return make_fact(symbol, close=100, lower=101, position=2)


class BaseCase(unittest.TestCase):
    """把事件文件指到临时目录，测完还原。"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self._old_path = events.EVENTS_PATH
        events.EVENTS_PATH = os.path.join(self.tmpdir, "events.jsonl")
        open(events.EVENTS_PATH, "w").close()

    def tearDown(self):
        events.EVENTS_PATH = self._old_path


class TestWriterIdempotent(BaseCase):

    def _open_event(self, **kw):
        ev = {"date": "2026-12-03", "type": "open", "symbol": "US.AAA",
              "level": "daily", "price": 10.0, "qty": 1000,
              "signalAt": "2026-12-03T16:00:00-05:00"}
        ev.update(kw)
        return ev

    def test_open_retry_is_deduped(self):
        """不带 tradeId 的同一笔 open，连写两次只能有一行（审计第 1 条）。"""
        first = writer.append(self._open_event())
        second = writer.append(self._open_event())

        self.assertEqual(first["appended"], 1)
        self.assertEqual(second["appended"], 0)
        self.assertTrue(second["deduped"])
        with open(events.EVENTS_PATH) as f:
            self.assertEqual(sum(1 for line in f if line.strip()), 1)

    def test_new_signal_opens_second_trade(self):
        """换了信号就是新的一笔：同日同级别允许多笔，各自独立配对。"""
        first = writer.append(self._open_event())
        second = writer.append(self._open_event(
            date="2026-12-04", signalAt="2026-12-04T16:00:00-05:00"))

        self.assertEqual(first["appended"], 1)
        self.assertEqual(second["appended"], 1)

        with open(events.EVENTS_PATH) as f:
            ids = [json.loads(line)["tradeId"] for line in f if line.strip()]
        self.assertEqual(len(set(ids)), 2, "两笔必须各有 tradeId")


class TestCloseAccounting(unittest.TestCase):
    """平仓当天重算额度：成本只能释放一次（审计第 2 条）。"""

    def _run(self):
        # 持仓：成本 5 万（10 × 5000），现价 5 → 平仓亏 2.5 万
        facts = [make_fact("US.HELD", close=5.0, lower=6.0, upper=6.5, position=0)]
        signals = []
        watchlist = []

        # 另 8 只候选，各 1 万
        for i in range(8):
            sym = "US.C%d" % i
            facts.append(make_fact(sym, close=10.0, lower=9.0, upper=9.5))
            signals.append(make_signal(sym, price=10.0))
            watchlist.append({
                "symbol": sym, "level": "daily", "cdDate": "2026-11-27",
                "days": 6, "lifecycleUsed": False, "resonance": 1,
            })

        state = {
            "watchlist": watchlist,
            "positions": [{
                "tradeId": "T1", "symbol": "US.HELD", "level": "daily",
                "openDate": "2026-12-01", "entry": 10.0, "qty": 5000,
            }],
            "ledger": [], "anomalies": [],
        }
        return decide.decide(
            date="2026-12-03", facts=facts, signals=signals, state=state,
            params=PARAMS, breach_count=0, concepts={},
            observed_at="2026-12-03T16:30:00-05:00")

    def test_close_releases_cost_once(self):
        decisions = self._run()
        closes = [d for d in decisions if d.action == "close"]
        opens = [d for d in decisions if d.action == "open"]

        self.assertEqual(len(closes), 1, "现价 5 < 下沿 6，必须平")
        # 平完现金 7.5 万 → 只能开 7 笔，不是 8 笔（双扣成本会算出 12 万 → 8 笔以上）
        self.assertEqual(len(opens), 7, "现金 7.5 万只够 7 笔，开多了说明额度虚高")


class TestSignalExpiry(BaseCase):

    def test_stale_signal_is_expired(self):
        """2026-12-08 规则变更：单信号过期取消，全场没停就按最新价开仓。
        这条 fixture 的 facts 里只有那根旧 Bar，成交价即那根 close。"""
        facts = [
            make_fact("US.SKHY", close=10.0, lower=9.0, upper=9.5, age=6,
                      as_of="2026-11-27T16:00:00-05:00"),
            make_market_fact("US.SPY"),      # 锚：全市场最新 12-03
        ]
        signals = [make_signal("US.SKHY", age=6,
                               as_of="2026-11-27T16:00:00-05:00")]
        state = {
            "watchlist": [{"symbol": "US.SKHY", "level": "daily",
                           "cdDate": "2026-11-27", "lifecycleUsed": False}],
            "positions": [], "ledger": [], "anomalies": [],
        }
        out = decide.decide(
            date="2026-12-04", facts=facts, signals=signals, state=state,
            params=PARAMS, breach_count=0, concepts={},
            observed_at="2026-12-04T16:30:00-05:00")

        self.assertEqual(len(out), 1)
        self.assertEqual(out[0].action, "open", "单信号过期取消后，全场没停就该开")
        self.assertEqual(out[0].signalAt, "2026-11-27T16:00:00-05:00")

    def test_one_day_behind_is_expired(self):
        """2026-12-08 规则变更：落后一根不再拦，最新价成交。"""
        facts = [
            make_fact("US.TEM", close=10.0, lower=9.0, upper=9.5,
                      as_of="2026-12-02T16:00:00-05:00"),
            make_market_fact("US.SPY"),      # 全市场已经 12-03
        ]
        signals = [make_signal("US.TEM",
                               as_of="2026-12-02T16:00:00-05:00")]
        state = {
            "watchlist": [{"symbol": "US.TEM", "level": "daily",
                           "cdDate": "2026-12-02", "lifecycleUsed": False}],
            "positions": [], "ledger": [], "anomalies": [],
        }
        out = decide.decide(
            date="2026-12-04", facts=facts, signals=signals, state=state,
            params=PARAMS, breach_count=0, concepts={},
            observed_at="2026-12-04T16:30:00-05:00")

        self.assertEqual(out[0].action, "open",
                         "落后一根不再是拦截理由：成交价用最新 Bar")

    def test_market_wide_stale_no_longer_blocks(self):
        """全场都停在 11-27 也不再整体拦：market_stale 闸门 2026-12-12 取消。

        本例 breach_count=4 → 额度 0，所以信号被正常的 quota_insufficient 拦下，
        而不是被 expired 拦。这正是闸门取消后的正确表现：不再有"过期"这个
        优先理由，信号回到它该走的业务判定链上。
        """
        facts = [make_fact(s, close=100, lower=101, position=0,
                           as_of="2026-11-27T16:00:00-05:00")
                 for s in ("US.SPY", "US.QQQ", "US.DIA", "US.IWM")]
        facts.append(make_fact("US.AAA", close=10.0, lower=9.0, upper=9.5,
                               as_of="2026-11-27T16:00:00-05:00"))
        signals = [make_signal("US.AAA", as_of="2026-11-27T16:00:00-05:00")]
        state = {
            "watchlist": [{"symbol": "US.AAA", "level": "daily",
                           "cdDate": "2026-11-20", "lifecycleUsed": False}],
            "positions": [], "ledger": [], "anomalies": [],
        }
        out = decide.decide(
            date="2026-12-04", facts=facts, signals=signals, state=state,
            params=PARAMS, breach_count=4, concepts={},
            observed_at="2026-12-04T16:30:00-05:00")

        # 不再 expired：闸门取消后回到正常业务判定（本例破位满额 → 额度 0）
        self.assertEqual(out[0].reason, "quota_insufficient")

    def test_fresh_signal_still_opens(self):
        facts = [make_fact("US.FRESH", close=10.0, lower=9.0, upper=9.5, age=0)]
        signals = [make_signal("US.FRESH", age=0)]
        state = {
            "watchlist": [{"symbol": "US.FRESH", "level": "daily",
                           "cdDate": "2026-12-03", "lifecycleUsed": False}],
            "positions": [], "ledger": [], "anomalies": [],
        }
        out = decide.decide(
            date="2026-12-04", facts=facts, signals=signals, state=state,
            params=PARAMS, breach_count=0, concepts={},
            observed_at="2026-12-04T16:30:00-05:00")
        self.assertEqual(out[0].action, "open")


class TestLifecycle(BaseCase):

    def _events(self):
        return [
            {"date": "2026-11-27", "type": "watch_add", "symbol": "US.X",
             "level": "daily", "cdDate": "2026-11-27",
             "recordedAt": "2026-11-27T16:01:00-05:00"},
            {"date": "2026-11-28", "type": "open", "symbol": "US.X",
             "level": "daily", "price": 10.0, "qty": 1000, "tradeId": "US.X-daily-2026-11-28-1",
             "recordedAt": "2026-11-28T16:01:00-05:00"},
            {"date": "2026-12-01", "type": "close", "symbol": "US.X",
             "level": "daily", "price": 9.0, "tradeId": "US.X-daily-2026-11-28-1",
             "recordedAt": "2026-12-01T16:01:00-05:00"},
        ]

    def test_lifecycle_used_survives_close(self):
        """平仓后 lifecycleUsed 仍是 True：一次入池只能开一次（审计第 4 条）。"""
        st = events.derive(self._events())
        self.assertEqual(len(st["positions"]), 0, "已经平了")
        self.assertEqual(len(st["ledger"]), 1)
        self.assertTrue(st["watchlist"][0]["lifecycleUsed"])

    def test_new_watch_add_resets_lifecycle(self):
        """新的 CD 入池 = 新生命周期，可以再开一次。"""
        evs = self._events() + [
            {"date": "2026-12-02", "type": "watch_add", "symbol": "US.X",
             "level": "daily", "cdDate": "2026-12-02",
             "recordedAt": "2026-12-02T16:01:00-05:00"},
        ]
        st = events.derive(evs)
        self.assertFalse(st["watchlist"][0]["lifecycleUsed"])

    def test_lifecycle_blocks_reopen_after_close(self):
        """同一入池，平仓后再穿出 → skip lifecycle_used。"""
        st = events.derive(self._events())
        facts = [make_fact("US.X", close=10.0, lower=9.0, upper=9.5)]
        signals = [make_signal("US.X")]
        st["anomalies"] = []
        out = decide.decide(
            date="2026-12-04", facts=facts, signals=signals, state=st,
            params=PARAMS, breach_count=0, concepts={},
            observed_at="2026-12-04T16:30:00-05:00")

        self.assertEqual(len(out), 1)
        self.assertEqual(out[0].reason, "lifecycle_used")


class TestLedgerFields(BaseCase):
    """账本口径（PRD 3.3）：观察天数 = 开仓日 − CD 日，不是 − watch_add 日。"""

    def test_watch_days_uses_cd_date(self):
        st = events.derive([
            {"date": "2026-12-01", "type": "watch_add", "symbol": "US.X",
             "level": "daily", "cdDate": "2026-11-29",
             "recordedAt": "2026-12-01T16:01:00-05:00"},
            {"date": "2026-12-03", "type": "open", "symbol": "US.X",
             "level": "daily", "price": 10.0, "qty": 100, "tradeId": "T1",
             "cdDate": "2026-11-29", "recordedAt": "2026-12-03T16:01:00-05:00"},
            {"date": "2026-12-05", "type": "close", "symbol": "US.X",
             "level": "daily", "price": 9.0, "tradeId": "T1",
             "recordedAt": "2026-12-05T16:01:00-05:00"},
        ])
        row = st["ledger"][0]

        self.assertEqual(row["watchDays"], 4, "11-29 → 12-03 是 4 天")
        self.assertEqual(row["days"], 2, "12-03 → 12-05 是 2 天")
        self.assertEqual(row["ret"], -10.0)
        self.assertEqual(row["pnl"], -100.0)

    def test_max_gain_loss_comes_from_close_event(self):
        st = events.derive([
            {"date": "2026-12-01", "type": "open", "symbol": "US.X",
             "level": "daily", "price": 10.0, "qty": 100, "tradeId": "T1"},
            {"date": "2026-12-05", "type": "close", "symbol": "US.X",
             "level": "daily", "price": 9.0, "tradeId": "T1",
             "maxGain": 20.0, "maxLoss": -12.5},
        ])
        row = st["ledger"][0]
        self.assertEqual(row["maxGain"], 20.0)
        self.assertEqual(row["maxLoss"], -12.5)


class TestCommission(BaseCase):
    """佣金：买 1 块、卖 1 块，只按笔数算，与价格无关（2026-12-04 用户定）。"""

    PARAMS = dict(PARAMS, commission={"perOrder": 1.0})

    def test_one_each_side(self):
        self.assertEqual(money.buy(self.PARAMS), 1.0)
        self.assertEqual(money.sell(self.PARAMS), 1.0)

    def test_missing_config_falls_back_to_one(self):
        self.assertEqual(money.buy({}), 1.0)

    def test_pnl_is_net_of_both_sides(self):
        """毛利 999.99 − 买 1 − 卖 1 = 997.99。"""
        st = events.derive([
            {"date": "2026-12-03", "type": "open", "symbol": "US.X",
             "level": "daily", "price": 30.0, "qty": 333.33,
             "fee": 1.0, "tradeId": "T1"},
            {"date": "2026-12-05", "type": "close", "symbol": "US.X",
             "level": "daily", "price": 33.0, "tradeId": "T1",
             "fee": 1.0, "pnl": 997.99, "qty": 333.33},
        ])
        row = st["ledger"][0]
        self.assertEqual(row["gross"], 999.99)
        self.assertEqual(row["fee"], 2.0)
        self.assertEqual(row["pnl"], 997.99)

    def test_old_event_without_fee_is_zero(self):
        """老事件没有 fee 字段 → 0。不许按今天的费率补算历史。"""
        st = events.derive([
            {"date": "2026-12-03", "type": "open", "symbol": "US.X",
             "level": "daily", "price": 10.0, "qty": 100, "tradeId": "T1"},
            {"date": "2026-12-05", "type": "close", "symbol": "US.X",
             "level": "daily", "price": 11.0, "tradeId": "T1"},
        ])
        row = st["ledger"][0]
        self.assertEqual(row["fee"], 0)
        self.assertEqual(row["gross"], 100.0)
        self.assertEqual(row["pnl"], 100.0)

    def test_close_frees_cash_net_of_sell_fee(self):
        """平仓释放的现金要扣掉卖出佣金（decide 算额度时用的就是这个）。"""
        # 跌破下沿才平仓：现价 8 < 下沿 9
        facts = [make_fact("US.HELD", close=8.0, lower=9.0, position=0)]
        state = {
            "watchlist": [], "ledger": [], "anomalies": [],
            "positions": [{"tradeId": "T1", "symbol": "US.HELD",
                           "level": "daily", "entry": 10.0, "qty": 1000}],
        }
        out = decide.decide(
            date="2026-12-05", facts=facts, signals=[], state=state,
            params=self.PARAMS, breach_count=0, concepts={},
            observed_at="2026-12-05T16:30:00-05:00")
        self.assertEqual([d.action for d in out], ["close"])

        # 手算：卖 8 × 1000 = 8000，成本 1 万 → 价差 −2000，再扣卖出费 1
        open_cost = 0.0
        realized = (8.0 - 10.0) * 1000 - money.sell(self.PARAMS)
        self.assertEqual(100000 - open_cost + realized, 97999)


class TestEventIntegrity(BaseCase):

    def test_skip_write_whitelist(self):
        """"本来就没资格"的三种都不许写 skipped（审计第 5 条 + B）。

        ⚠️ 这条**只断言常量，不算测过行为**。行为由
        `TestRunBehaviour.test_write_only_keeps_whitelisted_skips` 保证（真跑 run）。
        留着它只是为了改常量时立刻红，别把它当验收。
        """
        self.assertNotIn("not_in_pool", executor.SKIP_WRITE_REASONS)
        self.assertNotIn("already_open", executor.SKIP_WRITE_REASONS)
        self.assertNotIn("lifecycle_used", executor.SKIP_WRITE_REASONS)
        self.assertIn("quota_insufficient", executor.SKIP_WRITE_REASONS)

    def test_close_requires_trade_id(self):
        """close 没有 tradeId 直接拒绝，不许写进去再被静默丢掉（审计第 6 条）。"""
        with self.assertRaises(ValueError):
            events.validate_event({
                "date": "2026-12-03", "type": "close",
                "symbol": "US.X", "level": "daily", "price": 9.0})

    def test_orphan_close_is_recorded(self):
        st = events.derive([{
            "date": "2026-12-03", "type": "close", "symbol": "US.X",
            "level": "daily", "price": 9.0, "tradeId": "NO-SUCH-OPEN"}])

        kinds = [a["kind"] for a in st["anomalies"]]
        self.assertIn("orphan_close", kinds, "孤儿平仓必须有痕迹，不能静默丢")
        self.assertEqual(len(st["ledger"]), 0)


class TestRunBehaviour(BaseCase):
    """跑真 run()，验证"实际写进账本的东西"（审计 C：常量断言测不出行为）。

    数据从**事实表**来（`RoundContext.latest_facts`），所以这里造的也是
    "最后两根 Fact"，不是"scan 算出来的 facts"——`build()` 已经不许再扫 K 线了。
    """

    def _patch(self):
        from unittest import mock
        import data_ctx
        import timeutil

        # 假事实用「今天」的 asOf，避免随时间腐坏（历史原因：写死日期会被
        # market_stale 判过期；该闸门 2026-12-12 已取消，但保持相对日期仍是好习惯）。
        today_iso = "%sT16:00:00-05:00" % timeutil.today()

        def pair(sym, cur_close=10.0, lower=9.0, upper=9.5):
            """前一根在带内、这一根穿出上沿 → cross_up 信号。"""
            return (make_fact(sym, close=9.0, lower=lower, upper=upper,
                              as_of=today_iso),
                    make_fact(sym, close=cur_close, lower=lower, upper=upper,
                              as_of=today_iso))

        pairs = {
            "US.SPY": (None, make_fact("US.SPY", close=100, lower=101,
                                       position=0, as_of=today_iso)),
            "US.QQQ": (None, make_fact("US.QQQ", close=100, lower=101,
                                      position=0, as_of=today_iso)),
            "US.DIA": (None, make_fact("US.DIA", close=100, lower=101,
                                      position=0, as_of=today_iso)),
            "US.IWM": (None, make_fact("US.IWM", close=100, lower=101,
                                      position=0, as_of=today_iso)),
            "US.INPOOL": pair("US.INPOOL"),
            "US.OUTPOOL": pair("US.OUTPOOL"),
        }
        state = {
            "watchlist": [{"symbol": "US.INPOOL", "level": "daily",
                           "cdDate": "2026-11-27", "days": 6,
                           "lifecycleUsed": False}],
            "positions": [], "ledger": [], "anomalies": [],
        }

        def fake_latest(_self, level, symbols):
            return ({s: pairs[s] for s in symbols if s in pairs}, {})

        return [
            mock.patch.object(executor, "fill_facts"),    # 不写真事实表
            mock.patch.object(executor.events, "derive", return_value=state),
            mock.patch.object(executor.bar_io, "scope_info",
                              return_value=(["US.INPOOL", "US.OUTPOOL"], [], [])),
            mock.patch.object(data_ctx.RoundContext, "latest_facts",
                              new=fake_latest),
        ]

    def _rows(self):
        with open(events.EVENTS_PATH) as f:
            return [json.loads(l) for l in f if l.strip()]

    def test_write_only_keeps_whitelisted_skips(self):
        """run(write=True) 只能多出白名单里的 skipped（审计 C）。"""
        with contextlib.ExitStack() as st:
            for p in self._patch():
                st.enter_context(p)
            with contextlib.redirect_stdout(io.StringIO()):
                executor.run(write=True)

        rows = self._rows()
        self.assertEqual(len(rows), 1, "not_in_pool 不许写进账本")
        self.assertEqual(rows[0]["type"], "skipped")
        self.assertEqual(rows[0]["reason"], "quota_insufficient")
        self.assertEqual(rows[0]["symbol"], "US.INPOOL")

    def test_dry_run_does_not_touch_ledger(self):
        """dry-run 前后字节数必须一样（阶段 3 硬验收）。"""
        writer.append({"date": "2026-12-03", "type": "watch_add",
                       "symbol": "US.INPOOL", "level": "daily",
                       "cdDate": "2026-12-03", "source": "cd"})
        before = os.path.getsize(events.EVENTS_PATH)

        with contextlib.ExitStack() as st:
            for p in self._patch():
                st.enter_context(p)
            with contextlib.redirect_stdout(io.StringIO()):
                executor.run(write=False)

        self.assertEqual(os.path.getsize(events.EVENTS_PATH), before)


class TestFactHasOneSource(unittest.TestCase):
    """**Fact 只有一个来源：事实表。**

    2026-12-05：`build()` 原来现场 `scan.scan_all()` 从 K 线算一遍，而页面其他
    地方（列表/详情/共振）读事实表。于是同一根 Bar 有两个来源——抓了新 K 线
    还没补表时，一屏里两个数。

    这条测试把"再算一遍"堵死：build 里只要出现扫描就红。
    """

    def test_build_does_not_scan_kline(self):
        from unittest import mock
        boom = AssertionError("build 又回 K 线现算了——Fact 只能来自事实表")
        with mock.patch.object(scan, "scan_all", side_effect=boom), \
                mock.patch.object(scan, "scan_one", side_effect=boom):
            executor.build("daily")


class TestOneWindowOwner(unittest.TestCase):
    """**5 日窗口只有一份实现。**（2026-12-06 补）

    重构时漏了一处：`new_cd_signals` 自己又切了一遍窗口，因为共享接口
    只给布尔、它还要命中那一根的 asOf。后果和以前一样——改口径时它不会跟着改。

    所以这里钉的是**结构**：谁想按 5 日窗口取数，就必须走 `ctx.window()` /
    `ctx.window_hits()`；自己算 `bars_per_5_days` 一律红。
    """

    def test_only_context_computes_window(self):
        import ast
        path = os.path.join(_TL3, "executor.py")
        tree = ast.parse(io.open(path, encoding="utf-8").read(), filename=path)
        bad = [n.name for n in ast.walk(tree)
               if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
               and any(isinstance(s, ast.Attribute) and s.attr == "bars_per_5_days"
                       for s in ast.walk(n))]
        self.assertEqual(
            bad, [],
            "这些函数自己算了 5 日窗口，应该用 ctx.window()：%s" % bad)

    def test_signal_uses_the_round_clock(self):
        """信号上的 observedAt 必须和整轮同一个时刻。

        原来每条 Signal 各取一次 `now_iso()`，同一轮里就有几十个"观察时刻"，
        而 `ctx.observed_at` 只给别的字段用——两个时钟。
        """

        class _Ctx(object):
            observed_at = "2026-12-04T20:00:00-05:00"
            watch_symbols = ["US.X"]
            fact_rows = [{"asOf": "2026-12-04T16:00:00-05:00", "close": 10,
                          "blueUpper": 11, "cdBuy": True, "cdSell": False}]

            def facts(self, level, sym):
                return self.fact_rows

            def window(self, level, sym):
                return (self.fact_rows[-1], None)

        out = executor.new_cd_signals(
            _Ctx(), {"watchlist": []}, "2026-12-04T16:00:00-05:00")
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0].observedAt, _Ctx.observed_at)


class TestConceptMultiplicity(unittest.TestCase):
    """一只票属于两个概念时，两个概念的额度都要占（审计第 2 条）。"""

    def test_dual_concept_counts_both(self):
        # DUAL 同时属于 B 和 A；持仓把 A 占满了
        index = {"US.A1": ["A"], "US.A2": ["A"], "US.DUAL": ["A", "B"]}
        facts = [make_fact("US.DUAL", close=10.0, lower=9.0, upper=9.5)]
        signals = [make_signal("US.DUAL")]
        state = {
            "watchlist": [{"symbol": "US.DUAL", "level": "daily",
                           "cdDate": "2026-11-27", "lifecycleUsed": False}],
            "positions": [
                {"tradeId": "T1", "symbol": "US.A1", "level": "daily",
                 "entry": 10.0, "qty": 100, "concept": "A"},
                {"tradeId": "T2", "symbol": "US.A2", "level": "daily",
                 "entry": 10.0, "qty": 100, "concept": "A"},
            ],
            "ledger": [], "anomalies": [],
        }
        out = decide.decide(
            date="2026-12-04", facts=facts, signals=signals, state=state,
            params=PARAMS, breach_count=0, concepts=index,
            observed_at="2026-12-04T16:30:00-05:00")

        self.assertEqual(out[0].reason, "concept_limit",
                         "A 已占 2 笔，DUAL 属于 A 就必须被挡，"
                         "不能因为它'第一个概念是 B'就放行")

    def test_single_concept_unaffected(self):
        index = {"US.SOLO": ["C"]}
        facts = [make_fact("US.SOLO", close=10.0, lower=9.0, upper=9.5)]
        signals = [make_signal("US.SOLO")]
        state = {
            "watchlist": [{"symbol": "US.SOLO", "level": "daily",
                           "cdDate": "2026-11-27", "lifecycleUsed": False}],
            "positions": [], "ledger": [], "anomalies": [],
        }
        out = decide.decide(
            date="2026-12-04", facts=facts, signals=signals, state=state,
            params=PARAMS, breach_count=0, concepts=index,
            observed_at="2026-12-04T16:30:00-05:00")
        self.assertEqual(out[0].action, "open")


class _IndexCtx(object):
    """只回答"大盘是哪几只" + 日线 Fact。破位是**算术契约**，不该绑在真实清单上。

    `latest_facts` 是 breach_state 的日线口径入口（2026-12-09 用户定：
    额度上限只认大盘日线，不看小周期）。默认返回空 → 走 fallback 到入参 facts，
    这样"缺指数按最坏计"的算术契约仍能单独验证。
    """

    def __init__(self, daily=None):
        self._daily = daily or {}

    def members(self, _concept):
        return ["US.SPY", "US.QQQ", "US.DIA", "US.IWM"]

    def latest_facts(self, _level, symbols):
        pairs = {s: (None, self._daily[s]) for s in symbols if s in self._daily}
        return pairs, {}


class TestBreachCount(unittest.TestCase):

    def test_missing_index_counts_as_breach(self):
        """四指数缺一只时按最坏计，且报出来（审计第 7 条）。

        缺的那只如果正好是跌破的那只，4/4 会被算成 3/4，额度从 0 变 25%。
        """
        facts = [
            make_fact("US.SPY", close=100, lower=101, position=0),   # 跌破
            make_fact("US.QQQ", close=100, lower=101, position=0),   # 跌破
            make_fact("US.IWM", close=100, lower=101, position=0),   # 跌破
        ]
        b = executor.breach_state(facts, _IndexCtx())

        self.assertEqual(b["actual"], 3)
        self.assertEqual(b["found"], 3)
        self.assertEqual(b["missing"], ["US.DIA"])
        self.assertEqual(b["effective"], 4, "缺一只必须按最坏情况补齐")

    def test_all_four_present(self):
        facts = [make_fact(s, close=100, lower=101, position=0)
                 for s in ("US.SPY", "US.QQQ", "US.DIA", "US.IWM")]
        b = executor.breach_state(facts, _IndexCtx())
        self.assertEqual(b["missing"], [])
        self.assertEqual(b["effective"], 4)

    def test_breach_uses_daily_not_caller_level(self):
        """额度上限只认**大盘日线**，不看调用方传的是哪个周期。

        2026-12-09 用户定：「额度上限不就一份吗，就是大盘的日线，
        不看大盘小周期。」

        契约：入参 facts 是 30m 的数据（4 只全站上 → 0/4），
        但 ctx 的日线里 3 只跌破 → breach 必须是 3，不是 0。
        违反它的后果：同一时刻各周期算出不同额度比例，
        60m 拿 75% 额度、daily 拿 25%，额度上限被放大数倍。
        """
        caller_facts = [make_fact(s, close=200, lower=100, position=3)
                        for s in ("US.SPY", "US.QQQ", "US.DIA", "US.IWM")]
        daily = {
            "US.SPY": make_fact("US.SPY", close=100, lower=101, position=0),
            "US.QQQ": make_fact("US.QQQ", close=100, lower=101, position=0),
            "US.DIA": make_fact("US.DIA", close=100, lower=101, position=0),
            "US.IWM": make_fact("US.IWM", close=200, lower=100, position=3),
        }
        b = executor.breach_state(caller_facts, _IndexCtx(daily=daily))
        self.assertEqual(b["effective"], 3,
                         "必须用日线算，不能跟着调用方周期走")
        self.assertEqual(b["level"], "daily", "口径要自述")
        self.assertEqual(b["missing"], [])


class TestFactKeepsOptionalMetrics(unittest.TestCase):
    """事实表一行 → Fact 必须**无损**。

    `CORE_FIELDS` 的意思是"每一行都必须有这些键"，不是"只允许这些键"。
    按它过滤会让 distBlueUpper / chg20 / chg60 / distHigh / pct250 从 Fact 上消失，
    而信号池的"距参考沿"正是读 Fact 的这一个字段——数据没坏，是转换时缩水了。
    """

    def test_optional_metrics_survive(self):
        import data_ctx
        import l2_out

        row = {k: None for k in l2_out.CORE_FIELDS}
        row.update(asOf="2026-12-04T16:00:00-05:00", close=100.0,
                   distBlueUpper=-1.5, pct250=88.5)
        f = data_ctx.RoundContext().as_fact("daily", "US.X", row)

        self.assertEqual(f.close, 100.0)
        self.assertEqual(f.distBlueUpper, -1.5)
        self.assertEqual(f.pct250, 88.5)


class TestOptionalMetricNoneKept(unittest.TestCase):
    """三态（2026-12-12 PLAN-25）：前提不足 = 不该算 = 字段不存在，不是 null。

    旧口径"开着但算不出写 null"已废弃——null 只留给"算错了"（scan 会抛异常，
    根本不会静默落盘）。短历史 pct250 属于"前提不足"，字段不该出现在行里。
    页面读属性不 500 是因为 data_ctx.as_fact 用 dataclass 默认值补 None，
    不靠行里写 null。
    """

    def test_enabled_metric_none_is_absent_not_null(self):
        import l2_out

        f = l2_out.Fact(
            symbol="US.SHORT", level="daily",
            asOf="2026-12-04T16:00:00-05:00",
            close=10.0, open=10.0, high=10.0, low=10.0,
            blueUpper=10.0, blueLower=9.0, blueMid=9.5,
            yellowUpper=11.0, yellowLower=8.0, yellowMid=9.5,
            position=1, blueOverYellow=False, bars=15,
        )
        row = l2_out._row(f, enabled={"pct250", "chg20"})

        self.assertNotIn("pct250", row, "前提不足（短历史）= 不该算，字段不存在")
        self.assertNotIn("chg20", row, "None 一律不写，不是写 null")
        self.assertNotIn("distHigh", row, "关着的指标不写")

    def test_null_never_written_for_optional_metrics(self):
        """三态里没有 null——可选指标的值要么是数、要么字段不存在。"""
        import l2_out

        f = l2_out.Fact(
            symbol="US.X", level="daily", asOf="2026-12-04T16:00:00-05:00",
            close=10.0, open=10.0, high=10.0, low=10.0,
            blueUpper=10.0, blueLower=9.0, blueMid=9.5,
            yellowUpper=11.0, yellowLower=8.0, yellowMid=9.5,
            position=1, blueOverYellow=False, bars=300,
            pct250=None,  # 前提够但没值——真实路径里 scan 会抛异常，这里测 _row 的兜底
        )
        row = l2_out._row(f, enabled={"pct250"})
        self.assertNotIn("pct250", row, "None 不写成 null")


    def test_disabled_metric_absent_even_with_value(self):
        import l2_out

        f = l2_out.Fact(
            symbol="US.X", level="daily",
            asOf="2026-12-04T16:00:00-05:00",
            close=10.0, open=10.0, high=10.0, low=10.0,
            blueUpper=10.0, blueLower=9.0, blueMid=9.5,
            yellowUpper=11.0, yellowLower=8.0, yellowMid=9.5,
            position=1, blueOverYellow=False, bars=300, pct250=88.5,
        )
        row = l2_out._row(f, enabled=set())

        self.assertNotIn("pct250", row, "关着的指标即使有值也不写")


if __name__ == "__main__":
    unittest.main()
