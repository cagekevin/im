"""tick 的判据：档位窗口 + 撞上锁要明说。

窗口是整份计划唯一的"该不该跑"判据，所以它必须是纯函数、能单独测。
锁那条钉的是"不静默"：撞上要返回 busy，页面才能说"上一轮还在跑"。
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

_L2 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_L3 = os.path.abspath(os.path.join(_L2, "..", "l3-analysis", "trading_system"))
sys.path.insert(0, _L2)
sys.path.insert(0, _L3)

import decide  # noqa: E402
import notify_discord  # noqa: E402
import tick  # noqa: E402
from types import SimpleNamespace  # noqa: E402


def _sample_b():
    """一轮判定的最小形状。字段名和 executor.build 的返回保持一致。"""
    return {
        "today": "2026-12-04",
        "as_of": "2026-12-04T16:00:00-05:00",
        "params": {"quotaByBreach": [1.0, 0.75, 0.5, 0.25, 0.0]},
        "breach": {"effective": 2, "total": 4},
        "state": {
            "watchlist": [{"symbol": "US.QQQ", "level": "daily",
                           "cdDate": "2026-12-02"}],
            "positions": [],
            "ledger": [], "anomalies": [],
        },
        "fact_index": {
            ("US.QQQ", "daily"): SimpleNamespace(
                close=512.3, chg=1.24, distBlueUpper=-0.67),
        },
        "decisions": [SimpleNamespace(action="open")],
        "anomalies": [],
    }


class TestWindow(unittest.TestCase):
    """窗口 = 档位时刻 + tickDelay，宽 15 分钟。"""

    def test_window_starts_after_delay(self):
        """16:00 那一档，16:00 本身还没到（数据延迟 3 分钟），16:03 才开始。"""
        self.assertIsNone(tick.in_window("16:02"))
        self.assertEqual(tick.in_window("16:03"), "16:00")
        self.assertEqual(tick.in_window("16:18"), "16:00")
        self.assertIsNone(tick.in_window("16:19"))

    def test_sleep_hours_are_closed(self):
        """11:30 那一档的窗口关了之后，到 16:00 之前一个请求都不该有。"""
        for hhmm in ("11:49", "12:00", "13:47", "15:59"):
            with self.subTest(hhmm=hhmm):
                self.assertIsNone(tick.in_window(hhmm))

    def test_delay_is_a_parameter(self):
        """改 delayMinutes，窗口整体后移——验收第 5 条靠它。"""
        self.assertIsNone(tick.in_window("16:09", delay=10))
        self.assertEqual(tick.in_window("16:10", delay=10), "16:00")


class TestScheduleIsConfig(unittest.TestCase):
    """档位表只能来自 intent.json。写死在代码里就是又开了一个分叉。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="intent-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.path = os.path.join(self.tmp, "intent.json")
        patcher = mock.patch.object(decide.paths, "intent_path", return_value=self.path)
        patcher.start()
        self.addCleanup(patcher.stop)
        decide._INTENT_CACHE.clear()
        self.addCleanup(decide._INTENT_CACHE.clear)

    def _write(self, schedule, market="大盘"):
        # 延迟现在住在 schedule 里（2026-12-06 从 params.json 搬来）。
        # 夹具不补它的话，下面每条"拒绝"的测试都会先撞上"缺 delayMinutes"。
        schedule = dict(schedule)
        schedule.setdefault("delayMinutes", 3)
        schedule.setdefault("notifyAt", ["16:00"])
        doc = {"version": "test", "defaultLevel": "daily", "schedule": schedule}
        if market is not None:
            doc["marketConcept"] = market
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(doc, f)

    def test_reads_slots_from_config(self):
        self._write({
            "slots": ["10:00", "11:30", "16:00"],
            "windowMinutes": 15,
        })
        sked = decide.intent()["schedule"]
        self.assertEqual(sked["slots"], ("10:00", "11:30", "16:00"))
        self.assertEqual(sked["windowMinutes"], 15)

    def test_rejects_bad_window(self):
        self._write({
            "slots": ["16:00"],
            "windowMinutes": 0,
        })
        with self.assertRaises(ValueError):
            decide.intent()

    def test_window_uses_configured_slots(self):
        """改配置就改窗口，代码里没有内置档位兜底。"""
        sked = {"slots": ("09:33", "16:00"), "windowMinutes": 15}
        with mock.patch.object(tick, "_schedule", return_value=sked), \
                mock.patch.object(tick, "_delay_minutes", return_value=3):
            self.assertEqual(tick.in_window("09:36"), "09:33")
            self.assertIsNone(tick.in_window("10:06"))


class TestDelayHasNoFallback(unittest.TestCase):
    """延迟缺了要报错，不能静默按 3 分钟跑。

    **它现在住在 intent.json 的 schedule 里**（2026-12-06 从 params.json 搬来）——
    所以"缺键报错"这条口径的守处也搬了：不在 tick，在 decide 的校验里。
    """

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="intent-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.path = os.path.join(self.tmp, "intent.json")
        patcher = mock.patch.object(decide.paths, "intent_path", return_value=self.path)
        patcher.start()
        self.addCleanup(patcher.stop)
        decide._INTENT_CACHE.clear()
        self.addCleanup(decide._INTENT_CACHE.clear)

    def _write(self, delay=None):
        schedule = {
            "slots": ["16:00"],
            "notifyAt": ["16:00"],
            "windowMinutes": 15,
        }
        if delay is not None:
            schedule["delayMinutes"] = delay
        doc = {"version": "test", "defaultLevel": "daily",
               "marketConcept": "大盘", "schedule": schedule}
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(doc, f)

    def test_missing_delay_is_refused(self):
        """schedule 缺 delayMinutes → 拒绝启动，不兜 3。"""
        self._write()
        with self.assertRaises(ValueError):
            decide.intent()

    def test_delay_is_read_from_schedule(self):
        self._write(delay=7)
        self.assertEqual(tick._delay_minutes(), 7)


class TestSkipped(unittest.TestCase):

    def test_busy_is_reported_not_silent(self):
        """撞上正在跑的那轮 → busy。页面据此提示"稍后再试"。"""
        with mock.patch.object(tick.filelock, "exclusive",
                               side_effect=tick.filelock.LockBusy("占着")):
            r = tick.tick("manual")
        self.assertEqual(r["skipped"], "busy")

    def test_paused_scheduler_does_nothing(self):
        """开关关了：连锁都不拿，直接退。"""
        with mock.patch.object(tick.scheduler, "is_enabled", return_value=False), \
                mock.patch.object(tick.filelock, "exclusive") as lock:
            r = tick.tick("scheduler")
        self.assertEqual(r["skipped"], "paused")
        lock.assert_not_called()

    def test_scheduler_outside_window_skips_before_lock(self):
        """14:00 醒来：不在任何档位 → 连锁都不拿，零请求。"""
        with mock.patch.object(tick.scheduler, "is_enabled", return_value=True), \
                mock.patch.object(tick, "_delay_minutes", return_value=3), \
                mock.patch.object(tick, "_round") as run, \
                mock.patch.object(tick.filelock, "exclusive") as lock:
            r = tick.tick("scheduler", "2026-12-04T14:00:00-05:00")
        self.assertEqual(r["skipped"], "no_slot")
        run.assert_not_called()
        lock.assert_not_called()


class TestDiscord(unittest.TestCase):
    """发到 Discord 的 embed：数字要对、特殊字符原样、失败不许炸掉这一轮。"""

    def setUp(self):
        # push() 会先发纪律提示——mock 掉，测试绝不往真频道发消息
        self.advice = mock.patch.object(notify_discord, "push_advice",
                                        return_value={"skipped": "test"})
        self.advice.start()
        self.addCleanup(self.advice.stop)

    def _text(self, embed):
        return embed["title"] + "\n" + "\n".join(
            f["name"] + "\n" + f["value"] for f in embed["fields"])

    def test_message_carries_the_numbers(self):
        text = self._text(notify_discord.compose(_sample_b(), "16:03"))
        self.assertIn("破位 2/4", text)
        self.assertIn("额度 50%", text)
        self.assertIn("开仓 1", text)
        self.assertIn("QQQ", text)
        self.assertIn("+1.24%", text)
        self.assertIn("16:03", text)

    def test_special_chars_kept_as_is(self):
        """Discord embed 是纯文本，票名里的 & < > 不用转义。"""
        b = _sample_b()
        b["state"]["watchlist"][0]["symbol"] = "US.A&B"
        self.assertIn("US.A&B", self._text(notify_discord.compose(b)))

    def test_no_config_is_a_skip_not_a_crash(self):
        with mock.patch.object(notify_discord, "_read_config", return_value=None):
            r = notify_discord.push(_sample_b())
        self.assertEqual(r["skipped"], "no_config")

    def test_send_failure_returns_result(self):
        cfg = {"token": "t", "channelId": "c"}
        with mock.patch.object(notify_discord, "_read_config", return_value=cfg), \
                mock.patch.object(notify_discord, "_post", return_value=(False, "HTTP 400")):
            r = notify_discord.push(_sample_b(), "16:03")
        self.assertFalse(r["ok"])

    def test_document_arg_is_accepted_but_ignored(self):
        """Discord 不上传 HTML 附件；document 参数只为兼容调用方，收到即忽略。"""
        cfg = {"token": "t", "channelId": "c"}
        with mock.patch.object(notify_discord, "_read_config", return_value=cfg), \
                mock.patch.object(notify_discord, "_post",
                                  return_value=(True, "HTTP 200")) as post:
            r = notify_discord.push(_sample_b(), "16:03", document="/tmp/snap.html")
        self.assertEqual(r["sent"], "embed")
        post.assert_called_once()
        args = post.call_args[0]
        self.assertEqual(len(args[0]), 1, "只发 embed，不上传附件")
        self.assertEqual(args[1], cfg)

    def test_advice_is_read_from_file_not_hardcoded(self):
        """纪律提示来自 config/advice.txt，代码里不写死内容。"""
        import tempfile
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, "advice.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write("测试纪律：先看4小时\n别上头")
        with mock.patch.object(notify_discord.paths, "advice_path", return_value=path):
            self.assertEqual(notify_discord.advice_text(), "测试纪律：先看4小时\n别上头")

    def test_advice_missing_is_skip(self):
        """没有提示文件就跳过——不硬编码兜底文案、不报错。"""
        with mock.patch.object(notify_discord.paths, "advice_path",
                               return_value="/tmp/no-such-advice-file.txt"):
            self.assertIsNone(notify_discord.advice_text())

    def test_push_sends_advice_before_body(self):
        """每次推送：先发纪律提示，再发正文。"""
        cfg = {"token": "t", "channelId": "c"}
        order = []
        def fake_advice(c):
            order.append("advice")
            return {"ok": True}
        with mock.patch.object(notify_discord, "push_advice", side_effect=fake_advice), \
                mock.patch.object(notify_discord, "_read_config", return_value=cfg), \
                mock.patch.object(notify_discord, "_post",
                                  side_effect=lambda e, c: order.append("body") or (True, "ok")):
            notify_discord.push(_sample_b(), "16:03")
        self.assertEqual(order, ["advice", "body"], "纪律提示必须在正文之前发")


class TestLogWhitelist(unittest.TestCase):
    """`/api/log` 收参数，拼路径就是目录穿越。只认白名单。"""

    def test_only_known_logs(self):
        import paths_l3
        self.assertTrue(paths_l3.log_path("tick").endswith("tick.log"))
        self.assertTrue(paths_l3.log_path("server").endswith("server.log"))

    def test_rejects_other_names(self):
        import paths_l3
        for bad in ("../../etc/passwd", "events", "tick.log", ""):
            with self.subTest(name=bad):
                with self.assertRaises(ValueError):
                    paths_l3.log_path(bad)


if __name__ == "__main__":
    unittest.main()
