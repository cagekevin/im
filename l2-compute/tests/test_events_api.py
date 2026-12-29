"""P6-a 写入口：人写的 open 必须与机器人逐字段相同。

核心不是"点一下能写进去"，是四条会静默错的地方：
1. 人机字段分叉（多一个少一个都不报错，G-6a ② 直接红）
2. 同一根 Bar 连点 → 应该 deduped 200，而不是掺一个假的 already_open 422
3. 推进 Bar 后叠仓 → 必须 already_open 422
4. 移出不在池的票 → 原来会写成功但状态没变（"页面说移出了，其实没移"）

跑法（在 l2-compute/ 下）：
    python3 -m unittest tests.test_events_api -v
"""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

L2 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
L3 = os.path.abspath(os.path.join(L2, "..", "l3-analysis", "trading_system"))
sys.path.insert(0, L2)
sys.path.insert(0, os.path.join(L3, "ledger"))           # 交易线 L3：events / writer / money / concepts
sys.path.insert(0, os.path.join(L3, "server"))
sys.path.insert(0, L3)

import decide       # noqa: E402
import events       # noqa: E402
import executor     # noqa: E402
import writer       # noqa: E402

PARAMS = {"capital": 100000, "positionSize": 10000, "maxPerConcept": 2,
          "commission": {"perOrder": 1.0}}

SYM = "US.TESTX"
SIG = "2026-12-03T16:00:00-05:00"
DAY = "2026-12-04"


class Fact(object):
    """最小 Fact 替身。open_event 只读 asOf。"""

    def __init__(self, symbol, level, as_of):
        self.symbol, self.level, self.asOf = symbol, level, as_of


def make_b(decisions, watchlist=None, positions=None, today=DAY,
           observed_at="2026-12-04T16:05:00-05:00", as_of=SIG):
    facts = [Fact(SYM, "daily", SIG)]
    return {
        "params": PARAMS, "version": "test", "concepts": {},
        "facts": facts, "signals": [], "gaps": {},
        "state": {"watchlist": watchlist or [], "positions": positions or [],
                  "ledger": [], "anomalies": []},
        "observed_at": observed_at, "today": today, "fresh_cd": [],
        "decisions": decisions,
        "fact_index": {(f.symbol, f.level): f for f in facts},
        "as_of": as_of, "latest": as_of,
        "runId": "run-test", "scope": "watchlist", "anomalies": [],
    }


def open_decision(signal_at=SIG, price=10.0):
    # detail 与 decide 真实产出的格式一致（decide.py:290）
    return decide.Decision(date=DAY, symbol=SYM, level="daily", action="open",
                           reason="cross_up", rank=1, resonance=3,
                           price=price, signalAt=signal_at, concept="测试概念",
                           detail="CD 2026-12-01 · 共振 3 级")


def already_open_decision(signal_at=SIG, price=10.0):
    return decide.Decision(date=DAY, symbol=SYM, level="daily", action="skip",
                           reason="already_open", price=price, signalAt=signal_at)


class Case(unittest.TestCase):
    """每个用例一个隔离账本，真账本一个字节都不动。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        patcher = mock.patch.object(executor.paths, "round_lock",
                                    return_value=os.path.join(self.tmp, "round.lock"))
        patcher.start()
        self.addCleanup(patcher.stop)
        self._old = events.EVENTS_PATH
        events.EVENTS_PATH = os.path.join(self.tmp, "events.jsonl")
        open(events.EVENTS_PATH, "w").close()

    def tearDown(self):
        events.EVENTS_PATH = self._old

    def post(self, body, b, entries=None):
        """直接调路由函数（不启服务）：校验逻辑全在函数里，起 uvicorn 只是多一层噪音。"""
        from app import api_events

        async def fake_json():
            return body

        class Req(object):
            async def json(self):
                return body

        with mock.patch.object(executor, "build", return_value=b):
            import asyncio
            return asyncio.get_event_loop().run_until_complete(api_events(Req()))

    def lines(self):
        with open(events.EVENTS_PATH, encoding="utf-8") as f:
            return [json.loads(x) for x in f if x.strip()]


class TestHumanSameShapeAsRobot(Case):
    """G-6a ② —— 比的是**两条完整路径落盘的两行**，不是同一个函数调两次。

    上一版写的是 `open_event(b, d, "user")` 对比 `open_event(b, d, "auto")`：
    两边调的是同一个函数，keys 永远相等，**这个测试永远不可能红**。
    那是把代码抄了一遍再断言它等于自己，等于没测。
    """

    def _robot_line(self, b):
        """走机器人的真路径：executor.run(write=True)。"""
        with mock.patch.object(executor, "build", return_value=b), \
                mock.patch.object(executor, "fill_facts"):  # 不写真事实表/缠论快照
            executor.run("daily", write=True)
        rows = [x for x in self.lines() if x["type"] == "open"]
        self.assertEqual(len(rows), 1, "机器人路径没写出 open，后面的比对没有意义")
        return rows[0]

    def test_two_real_paths_produce_identical_fields(self):
        b = make_b([open_decision()], watchlist=[{
            "symbol": SYM, "level": "daily", "cdDate": "2026-12-01"}])

        robot = self._robot_line(b)

        # 换一个干净账本，走人的真路径
        open(events.EVENTS_PATH, "w").close()
        r = self.post({"type": "open", "symbol": SYM, "level": "daily"}, b)
        self.assertTrue(r["ok"])
        human = self.lines()[0]

        self.assertEqual(set(robot), set(human),
                         "两条路径写出的字段集合不同：多 %s / 少 %s"
                         % (sorted(set(human) - set(robot)),
                            sorted(set(robot) - set(human))))
        diff = [k for k in robot if robot[k] != human[k]]
        # eventId / recordedAt 天然不同（每次写入生成的），不算字段分叉
        diff = [k for k in diff if k not in ("eventId", "recordedAt")]
        self.assertEqual(diff, ["source"],
                         "除 source 外还有字段不一致：%s" % diff)
        self.assertEqual((robot["source"], human["source"]), ("auto", "user"))

    def test_price_comes_from_the_decision(self):
        """价格必须来自判定那一刻的 Bar，不许被重算成"最新价"。

        这条能抓的错：拿 fact 里的最新收盘重算、或者干脆读错 fact。
        造一个 Decision.price 与 fact.close 不同的场景，事件必须跟 Decision 走。
        """
        b = make_b([open_decision(price=12.34)], watchlist=[{
            "symbol": SYM, "level": "daily", "cdDate": "2026-12-01"}])
        # fact.close 故意设成另一个值：说明两者不是同一个数
        b["fact_index"][(SYM, "daily")].close = 99.99

        r = self.post({"type": "open", "symbol": SYM, "level": "daily"}, b)

        self.assertEqual(r["price"], 12.34, "价格被重算成了另一个来源")
        row = self.lines()[0]
        self.assertEqual(row["price"], 12.34)
        self.assertEqual(row["qty"], round(10000 / 12.34, 6), "股数必须按同一价格算")


class TestNoBackdoor(Case):

    def test_price_in_body_is_rejected(self):
        b = make_b([open_decision()])
        r = self.post({"type": "open", "symbol": SYM, "level": "daily",
                       "price": 999.0}, b)
        self.assertEqual(r.status_code, 422)
        self.assertEqual(json.loads(r.body)["error"]["code"], "schema_invalid")
        self.assertEqual(self.lines(), [], "被拒的请求不许留下任何事件")

    def test_action_alias_is_rejected(self):
        """请求只收 type。两个名字都收，前端永远猜不对该传哪个。"""
        b = make_b([open_decision()])
        r = self.post({"action": "open", "symbol": SYM, "level": "daily"}, b)
        self.assertEqual(r.status_code, 422)
        self.assertEqual(json.loads(r.body)["error"]["code"], "schema_invalid")

    def test_review_is_not_accepted(self):
        b = make_b([open_decision()])
        r = self.post({"type": "review", "symbol": SYM, "level": "daily"}, b)
        self.assertEqual(r.status_code, 422)

    def test_no_signal_when_not_crossed(self):
        """在池但本轮没穿出 → no_signal，不是 not_in_pool（原因码要说真话）。"""
        b = make_b([], watchlist=[{"symbol": SYM, "level": "daily",
                                  "cdDate": "2026-12-01"}])
        r = self.post({"type": "open", "symbol": SYM, "level": "daily"}, b)
        self.assertEqual(r.status_code, 422)
        self.assertEqual(json.loads(r.body)["error"]["code"], "no_signal")

    def test_not_in_pool(self):
        b = make_b([])
        r = self.post({"type": "open", "symbol": SYM, "level": "daily"}, b)
        self.assertEqual(json.loads(r.body)["error"]["code"], "not_in_pool")

    def test_quota_reason_passes_through(self):
        """额度不够 → 原样回 decide 的原因码，不在 API 里重算一遍。"""
        d = decide.Decision(date=DAY, symbol=SYM, level="daily", action="skip",
                            reason="quota_insufficient", rank=6, quotaRemain=0.0,
                            price=10.0, signalAt=SIG)
        b = make_b([d], watchlist=[{"symbol": SYM, "level": "daily",
                                   "cdDate": "2026-12-01"}])
        r = self.post({"type": "open", "symbol": SYM, "level": "daily"}, b)
        self.assertEqual(r.status_code, 422)
        body = json.loads(r.body)["error"]
        self.assertEqual(body["code"], "quota_insufficient")
        self.assertEqual(body["message"], decide.REASONS["quota_insufficient"])


class TestDuplicateSubmit(Case):
    """同 Bar 连点 与 推进 Bar 叠仓 是两件事，必须分开测（Plan6 §1.3）。"""

    def _write_first(self):
        b = make_b([open_decision()], watchlist=[{
            "symbol": SYM, "level": "daily", "cdDate": "2026-12-01"}])
        r = self.post({"type": "open", "symbol": SYM, "level": "daily"}, b)
        self.assertTrue(r["ok"])
        return b

    def test_same_bar_twice_is_deduped_not_error(self):
        """同一根 Bar 的第二次提交本质是网络重试 → 200 deduped，不是 422。"""
        self._write_first()
        self.assertEqual(len(self.lines()), 1)

        pos = [{"tradeId": self.lines()[0]["tradeId"], "symbol": SYM,
                "level": "daily", "entry": 10.0, "qty": 1000}]
        b2 = make_b([already_open_decision(SIG)], watchlist=[{
            "symbol": SYM, "level": "daily", "cdDate": "2026-12-01"}],
            positions=pos)

        r = self.post({"type": "open", "symbol": SYM, "level": "daily"}, b2)

        self.assertFalse(isinstance(r, __import__("fastapi").responses.JSONResponse),
                         "同 Bar 重复提交不该是错误")
        self.assertTrue(r["deduped"])
        self.assertEqual(r["appended"], 0)
        self.assertEqual(len(self.lines()), 1, "重复提交不许增加第二行")

    def test_new_bar_after_advance_is_already_open(self):
        """推进一根 Bar 后想叠仓 → 422。拦住它的必须是"已持仓"，不是"同 tradeId"。"""
        self._write_first()

        new_sig = "2026-12-04T16:00:00-05:00"
        pos = [{"tradeId": self.lines()[0]["tradeId"], "symbol": SYM,
                "level": "daily", "entry": 10.0, "qty": 1000}]
        b2 = make_b([already_open_decision(new_sig)], watchlist=[{
            "symbol": SYM, "level": "daily", "cdDate": "2026-12-01"}],
            positions=pos)

        r = self.post({"type": "open", "symbol": SYM, "level": "daily"}, b2)

        self.assertEqual(r.status_code, 422)
        self.assertEqual(json.loads(r.body)["error"]["code"], "already_open")
        self.assertEqual(len(self.lines()), 1, "不许叠仓")


class TestWatchRemove(Case):

    def _pool(self):
        return make_b([], watchlist=[{"symbol": SYM, "level": "daily",
                                     "cdDate": "2026-12-01"}])

    def test_reason_required(self):
        r = self.post({"type": "watch_remove", "symbol": SYM, "level": "daily",
                       "reason": "   "}, self._pool())
        self.assertEqual(r.status_code, 422)
        self.assertEqual(self.lines(), [])

    def test_not_in_pool_is_rejected_not_silently_written(self):
        """不在池的票原来会写成功但状态不变 —— 页面说"已移出"，其实没移。"""
        r = self.post({"type": "watch_remove", "symbol": SYM, "level": "daily",
                       "reason": "不想看了"}, make_b([]))
        self.assertEqual(r.status_code, 422)
        self.assertEqual(json.loads(r.body)["error"]["code"], "not_in_pool")
        self.assertEqual(self.lines(), [], "没移出就不许留一条假记录")

    def test_removed_twice_is_deduped(self):
        """早就不在了 → deduped，不是错误（人可能刷新后又点了一次）。"""
        writer.append({"date": "2026-12-03", "type": "watch_add",
                       "symbol": SYM, "level": "daily",
                       "cdDate": "2026-12-01", "source": "cd"})
        first = self.post({"type": "watch_remove", "symbol": SYM, "level": "daily",
                           "reason": "破下沿"}, self._pool())
        self.assertTrue(first["ok"])

        second = self.post({"type": "watch_remove", "symbol": SYM, "level": "daily",
                            "reason": "破下沿"}, make_b([]))
        self.assertTrue(second["ok"])
        self.assertTrue(second["deduped"])
        self.assertEqual(len([e for e in self.lines()
                              if e["type"] == "watch_remove"]), 1)

    def test_remove_keeps_position_rule_untouched(self):
        """移出只影响"能不能开新仓"，不动已有持仓（PRD 3.1 / 4.6）。"""
        self.post({"type": "watch_remove", "symbol": SYM, "level": "daily",
                   "reason": "不想看了"}, self._pool())
        row = self.lines()[0]
        self.assertEqual(row["type"], "watch_remove")
        self.assertEqual(row["reason"], "不想看了")
        self.assertEqual(row["source"], "user")
        self.assertNotIn("price", row, "移出不是平仓，不该带价格")


class TestLedgerExplainsWhy(Case):
    """账本一行必须能回答：为什么买、什么信号、什么时候、哪一轮写的、花多少钱。

    2026-12-05 用户指出「账本里连个买入理由都没有」——
    只有 price/qty 的账本，事后只能看出"买了"，看不出"凭什么买"。
    """

    def _closed_round_trip(self):
        b = make_b([open_decision()], watchlist=[{
            "symbol": SYM, "level": "daily", "cdDate": "2026-12-01"}])
        op = executor.open_event(b, open_decision(), source="auto")
        # 走真 writer：tradeId 是它生成的，账本配对靠这个
        tid = writer.append(op)["tradeId"]
        writer.append({"date": "2026-12-08", "type": "close", "symbol": SYM,
                       "level": "daily", "price": 11.0,
                       "tradeId": tid, "reason": "break_down"})
        return events.derive()

    def test_ledger_row_answers_why(self):
        """断言**值**，不断言"字段存在"——字段表抄一遍只是把代码重复一遍。"""
        st = self._closed_round_trip()
        self.assertEqual(len(st["ledger"]), 1)
        row = st["ledger"][0]

        self.assertEqual(row["buyReason"], "cross_up")
        self.assertEqual(row["buyDetail"], "CD 2026-12-01 · 共振 3 级")
        self.assertEqual(row["signalAt"], SIG)
        self.assertEqual(row["filledAt"], "2026-12-04T16:05:00-05:00")
        self.assertEqual(row["lagMin"], 1445, "16:05 那天减去 12-03 16:00")
        self.assertEqual(row["runId"], "run-test")
        self.assertEqual(row["source"], "auto")
        self.assertEqual(row["amount"], 10000)
        self.assertEqual(row["buyFee"], 1.0)
        self.assertEqual(row["cdDate"], "2026-12-01")
        self.assertEqual(row["watchDays"], 3, "开仓日 − CD 日 = 12-04 − 12-01")
        self.assertEqual(row["rank"], 1)
        self.assertEqual(row["concept"], "测试概念")

    def test_position_row_answers_why_too(self):
        """持仓表也不能只有数字：不然拿着票不知道这笔是怎么来的。"""
        b = make_b([open_decision()], watchlist=[{
            "symbol": SYM, "level": "daily", "cdDate": "2026-12-01"}])
        writer.append(executor.open_event(b, open_decision(), source="user"))

        pos = events.derive()["positions"][0]

        self.assertEqual(pos["buyReason"], "cross_up")
        self.assertEqual(pos["source"], "user")
        self.assertEqual(pos["signalAt"], SIG)
        self.assertEqual(pos["fee"], 1.0)

    def test_read_model_translates_reason_code(self):
        """码给机器，人话给人。翻译只发生在 read_model 一处。"""
        from read_model import _with_text

        row = _with_text({"buyReason": "cross_up", "reason": "break_down"})
        self.assertEqual(row["buyReasonText"], decide.REASONS["cross_up"])
        self.assertEqual(row["closeReasonText"], decide.REASONS["break_down"])

    def test_unknown_code_is_shown_not_swallowed(self):
        """新增原因码还没翻译时，原码要露出来——不能变成空字符串。"""
        from read_model import _with_text

        self.assertEqual(_with_text({"buyReason": "brand_new"})["buyReasonText"],
                         "brand_new")

    def test_old_event_falls_back_to_recorded_at(self):
        """老事件只有 recordedAt：就用它当 filledAt，不编一个当前时间。"""
        writer.append({"date": "2026-12-03", "type": "open", "symbol": SYM,
                       "level": "daily", "price": 10.0, "qty": 1000,
                       "signalAt": "2026-12-02T16:00:00-05:00",
                       "recordedAt": "2026-12-03T16:05:00-05:00",
                       "tradeId": "T1"})

        pos = events.derive()["positions"][0]

        self.assertEqual(pos["filledAt"], "2026-12-03T16:05:00-05:00")
        self.assertEqual(pos["lagMin"], 1445, "现算，不猜")

    def test_mixed_naive_aware_does_not_crash(self):
        """纯日期 + 带偏移相减会 TypeError。算不出就 None，不许整条推导崩掉。"""
        row = events._buy_side({"date": "2026-12-03", "type": "open",
                                "price": 10.0,
                                "recordedAt": "2026-12-03T16:05:00-05:00"})
        self.assertIsNone(row["lagMin"])


class TestPositionCarriesBuyFee(Case):
    """买入佣金必须跟着持仓走，否则现金虚高、账本页显示"佣金 0"。"""

    def test_derive_keeps_fee_on_position(self):
        writer.append({"date": "2026-12-03", "type": "open", "symbol": SYM,
                       "level": "daily", "price": 10.0, "qty": 1000,
                       "fee": 1.0, "signalAt": SIG})

        pos = events.derive()["positions"]

        self.assertEqual(len(pos), 1)
        self.assertEqual(pos[0]["fee"], 1.0,
                         "derive 丢掉 fee，read_model 的 openFee 就恒为 0")

    def test_old_event_without_fee_is_zero_not_guessed(self):
        """老事件没有 fee → 0，不按今天的费率补算历史。"""
        writer.append({"date": "2026-12-03", "type": "open", "symbol": SYM,
                       "level": "daily", "price": 10.0, "qty": 1000,
                       "signalAt": SIG})

        self.assertEqual(events.derive()["positions"][0]["fee"], 0)


class TestLagIsExplained(Case):

    def test_lag_and_signal_are_both_present(self):
        """盘中点日线：回显必须能说出"按哪根 Bar 成交、滞后多久"。"""
        b = make_b([open_decision()], watchlist=[{
            "symbol": SYM, "level": "daily", "cdDate": "2026-12-01"}])
        r = self.post({"type": "open", "symbol": SYM, "level": "daily"}, b)

        self.assertEqual(r["signalAt"], SIG)
        self.assertIsNotNone(r["lagMin"], "lagMin 不能是 None")
        self.assertGreater(r["lagMin"], 0)

    def test_signal_and_lag_use_the_same_value(self):
        """signalAt 有回退、lagMin 没有 → 会出现"有 signalAt 却 lagMin=None"。"""
        d = open_decision(signal_at=None)
        b = make_b([d], watchlist=[{"symbol": SYM, "level": "daily",
                                   "cdDate": "2026-12-01"}])
        ev = executor.open_event(b, d, source="user")

        self.assertEqual(ev["signalAt"], SIG)
        self.assertIsNotNone(ev["lagMin"], "signalAt 回退了，lagMin 也必须跟着算")


if __name__ == "__main__":
    unittest.main()
