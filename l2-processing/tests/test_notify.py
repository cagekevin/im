"""P5-a：Message 生成与幂等。

四条必须有的（用户 2026-12-04 指定）+ 两条补充：
  1 只有 skip 时 0 条
  2 造 watch_add US.BOTZ 后 1 条
  3 连跑 3 次仍 1 条
  4 改标题仍 1 条
  5 info 类异常不发、warn 类发
  6 不接受历史日期
"""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

_L2 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _L2)
sys.path.insert(0, os.path.join(os.path.abspath(os.path.join(_L2, "..", "l3-analysis", "trading-system")), "ledger"))
sys.path.insert(0, os.path.abspath(os.path.join(_L2, "..", "l3-analysis", "trading-system")))

import decide
import events
import notify
import paths_l3 as paths
import timeutil
import writer


class MsgCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._old_events = events.EVENTS_PATH
        events.EVENTS_PATH = os.path.join(self.tmp, "events.jsonl")
        open(events.EVENTS_PATH, "w").close()

        self._old_msgs = paths.messages_path
        paths.messages_path = lambda: os.path.join(self.tmp, "messages.jsonl")

    def tearDown(self):
        events.EVENTS_PATH = self._old_events
        paths.messages_path = self._old_msgs

    def rows(self):
        p = paths.messages_path()
        if not os.path.exists(p):
            return []
        with open(p, encoding="utf-8") as f:
            return [json.loads(l) for l in f if l.strip()]


class TestNoiseFiltering(MsgCase):

    def test_only_skip_generates_nothing(self):
        """今天 9 条穿出全是 not_in_pool → 0 条消息。"""
        info = notify.run()
        self.assertEqual(info["open"], 0)
        self.assertEqual(info["close"], 0)
        self.assertEqual(info["total"], 0, "skip 不许变成通知")
        self.assertEqual(self.rows(), [])

    def test_info_anomaly_not_pushed_but_warn_is(self):
        b = {
            "today": "2026-12-04",
            "as_of": "2026-12-03T16:00:00-05:00",
            "decisions": [],
            "anomalies": [
                {"kind": "out_of_scope", "symbol": None,
                 "detail": "41 只不在清单"},
                {"kind": "position_no_bar", "symbol": "US.X",
                 "detail": "持仓但无 Bar"},
            ],
        }
        msgs = notify.from_build(b)

        kinds = [(m["severity"], m["kind"]) for m in msgs]
        self.assertEqual(len(msgs), 1, "info 类异常不该推")
        self.assertEqual(kinds[0], ("warn", "anomaly"))
        self.assertEqual(msgs[0]["symbol"], "US.X")

    def test_unknown_anomaly_kind_defaults_to_warn(self):
        """新加的异常类型不能因为没登记就静默。"""
        self.assertEqual(notify.severity_of("brand_new_kind"), "warn")


class TestDecisionMessages(MsgCase):
    """测消息生成与去重，不测行情——build 用固定判定，避免依赖本机 K 线的当下状态。"""

    def setUp(self):
        super().setUp()
        self._botz_open = decide.Decision(
            date="2026-11-27", symbol="US.BOTZ", level="daily",
            action="open", reason="cross_up", price=31.44,
            signalAt="2026-11-27T16:00:00-05:00", detail="穿出上沿",
        )
        fixed_b = {
            "today": timeutil.today(), "runId": "test-fixed",
            "as_of": "2026-11-27T16:00:00-05:00",
            "decisions": [self._botz_open],
            "anomalies": [],
        }
        self._build_patch = mock.patch.object(notify.executor, "build", return_value=fixed_b)
        self._build_patch.start()
        self.addCleanup(self._build_patch.stop)

    def test_watch_add_then_open_generates_one(self):
        """造样本：BOTZ 今天真穿出，入池后应开 1 笔 → 1 条消息。"""
        writer.append({"date": "2026-11-27", "type": "watch_add",
                       "symbol": "US.BOTZ", "level": "daily",
                       "cdDate": "2026-11-27", "source": "cd"})

        info = notify.run()
        self.assertEqual(info["open"], 1)
        self.assertEqual(info["total"], 1)

        rows = self.rows()
        self.assertEqual(len(rows), 1)
        msg = rows[0]
        self.assertEqual(msg["type"], "message")
        self.assertEqual(msg["kind"], "open")
        self.assertEqual(msg["symbol"], "US.BOTZ")
        self.assertEqual(msg["level"], "daily")
        self.assertEqual(msg["severity"], "action")
        self.assertIn("BOTZ", msg["title"])
        self.assertTrue(msg["id"].startswith("msg-"))
        self.assertIn("open|US.BOTZ|daily|", msg["dedupKey"])

    def test_three_runs_still_one(self):
        writer.append({"date": "2026-11-27", "type": "watch_add",
                       "symbol": "US.BOTZ", "level": "daily",
                       "cdDate": "2026-11-27", "source": "cd"})
        for _ in range(3):
            notify.run()

        rows = self.rows()
        self.assertEqual(len(rows), 1, "连跑 3 次只能有 1 条")
        self.assertEqual(len({r["id"] for r in rows}), 1)

    def test_title_change_does_not_duplicate(self):
        """键里没有标题：改文案不该产生第二条。"""
        base = {"type": "message", "kind": "open", "symbol": "US.BOTZ",
                "level": "daily", "severity": "action",
                "dedupKey": "open|US.BOTZ|daily|2026-12-03T16:00:00-05:00",
                "read": False}
        first = dict(base, title="BOTZ 开仓")
        second = dict(base, title="BOTZ 穿出上沿（文案改了）")

        notify.append([first])
        info = notify.append([second])

        self.assertEqual(info["appended"], 0)
        self.assertEqual(info["deduped"], 1)
        self.assertEqual(len(self.rows()), 1)


class TestAnomalyKeyHasDate(MsgCase):
    """异常键带日期：同一天一次，跨天两次。

    不带日期的话，异常修好后又复发永远不会再提醒——那比天天吵更糟。
    """

    def _msg(self, date, kind="position_no_bar", sym="US.X"):
        return {
            "type": "message", "kind": "anomaly", "symbol": sym,
            "level": "daily", "severity": "warn",
            "title": kind, "body": "test",
            "dedupKey": "anomaly|%s|%s|%s" % (kind, sym, date),
            "read": False,
        }

    def test_same_day_three_runs_one_message(self):
        for _ in range(3):
            notify.append([self._msg("2026-12-04")])
        self.assertEqual(len(self.rows()), 1)

    def test_next_day_is_a_new_message(self):
        notify.append([self._msg("2026-12-04")])
        notify.append([self._msg("2026-12-05")])
        self.assertEqual(len(self.rows()), 2, "跨天必须重新提醒")

    def test_recovered_then_relapsed_is_new_message(self):
        """12-04 出现、12-05 没出现、12-06 又出现 → 12-06 要再提醒一次。"""
        notify.append([self._msg("2026-12-04")])
        notify.append([self._msg("2026-12-06")])
        self.assertEqual(len(self.rows()), 2)


class TestIdSequence(MsgCase):
    """同一秒两次 append 各有新消息，id 不许撞。"""

    def test_ids_do_not_collide(self):
        stamp = "2026-12-04T16:05:00-05:00"
        a = {"type": "message", "kind": "open", "symbol": "US.A", "level": "daily",
             "severity": "action", "title": "A", "body": "",
             "dedupKey": "open|US.A|daily|x", "read": False}
        b = {"type": "message", "kind": "open", "symbol": "US.B", "level": "daily",
             "severity": "action", "title": "B", "body": "",
             "dedupKey": "open|US.B|daily|x", "read": False}

        notify.append([a], now=stamp)
        notify.append([b], now=stamp)

        ids = [r["id"] for r in self.rows()]
        self.assertEqual(len(ids), 2)
        self.assertEqual(len(set(ids)), 2, "同一秒的 id 撞了：%s" % ids)
        self.assertTrue(ids[1].endswith("-02"), ids)


class TestOrderAfterExecutor(MsgCase):
    """notify 必须吃 executor 的同一份 build。

    这条测试就是在证明：executor 写完再 run()，一定是 0 条。
    同样 mock 掉 build，避免依赖本机 K 线的当下状态。
    """

    def setUp(self):
        super().setUp()
        today = timeutil.today()
        self._d = decide.Decision(
            date="2026-11-27", symbol="US.BOTZ", level="daily",
            action="open", reason="cross_up", price=31.44,
            signalAt="2026-11-27T16:00:00-05:00", detail="穿出上沿",
        )
        self._before = {"today": today, "runId": "test-before",
                        "as_of": "2026-11-27T16:00:00-05:00",
                        "decisions": [self._d], "anomalies": []}
        self._after = {"today": today, "runId": "test-after",
                       "as_of": "2026-11-27T16:00:00-05:00",
                       "decisions": [], "anomalies": []}  # 写完 open 后再 build = already_open
        self._build_patch = mock.patch.object(notify.executor, "build")
        self._mock_build = self._build_patch.start()
        self.addCleanup(self._build_patch.stop)

    def test_run_after_executor_sees_nothing(self):
        writer.append({"date": "2026-11-27", "type": "watch_add",
                       "symbol": "US.BOTZ", "level": "daily",
                       "cdDate": "2026-11-27", "source": "cd"})

        # 第一次 build：executor 写事件前，有 1 条开仓
        self._mock_build.return_value = self._before
        b = notify.executor.build("daily")
        self.assertEqual(len(notify.from_build(b)), 1,
                         "同一份 build 里确实有 1 条开仓")

        # executor 把 open 写进事件流；再 build 会看到 already_open → 无 open 判定
        writer.append({"date": timeutil.today(), "type": "open", "symbol": "US.BOTZ",
                       "level": "daily", "price": 31.44, "qty": 318.0,
                       "signalAt": "2026-12-03T16:00:00-05:00"})
        self._mock_build.return_value = self._after

        info = notify.run()
        self.assertEqual(info["total"], 0,
                         "executor 之后再 run() 必然是 0 条——所以 tick 里不许用它")
        self.assertGreaterEqual(info["afterExecutor"], 1,
                                "这种情况必须显式报警，不能静默 0 条")


class TestTodayOnly(MsgCase):

    def test_past_date_rejected(self):
        """带历史日期 = 用今天的行情生成昨天的消息，必须拒绝。"""
        with self.assertRaises(ValueError):
            notify.run(date="2026-01-05")

    def test_zero_is_explained(self):
        """0 条也要说清楚为什么，不许静默。"""
        info = notify.run()
        text = notify.explain(info)
        self.assertIn("生成 0 条", text)
        self.assertIn("skip", text)


if __name__ == "__main__":
    unittest.main()
