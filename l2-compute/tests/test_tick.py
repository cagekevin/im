"""tick 的判据：档位窗口 + 撞上锁要明说。

窗口是整份计划唯一的"该不该跑"判据，所以它必须是纯函数、能单独测。
锁那条钉的是"不静默"：撞上要返回 busy，页面才能说"上一轮还在跑"。
"""
import os
import sys
import unittest
from unittest import mock

_L2 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_L3 = os.path.abspath(os.path.join(_L2, "..", "l3-analysis", "trading_system"))
sys.path.insert(0, _L2)
sys.path.insert(0, _L3)

import notify_telegram  # noqa: E402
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
                           "cdDate": "2026-12-02", "resonanceLevels": ["daily"]}],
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
        """16:03 那一档，16:03 本身还没到（数据延迟 3 分钟），16:06 才开始。"""
        self.assertIsNone(tick.in_window("16:05"))
        self.assertEqual(tick.in_window("16:06"), "16:03")
        self.assertEqual(tick.in_window("16:21"), "16:03")
        self.assertIsNone(tick.in_window("16:22"))

    def test_sleep_hours_are_closed(self):
        """11:33 那一档的窗口关了之后，到 16:03 之前一个请求都不该有。"""
        for hhmm in ("11:52", "12:00", "13:47", "15:59"):
            with self.subTest(hhmm=hhmm):
                self.assertIsNone(tick.in_window(hhmm))

    def test_delay_is_a_parameter(self):
        """改 tickDelayMinutes，窗口整体后移——验收第 5 条靠它。"""
        self.assertIsNone(tick.in_window("16:06", delay=10))
        self.assertEqual(tick.in_window("16:20", delay=10), "16:03")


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


class TestTelegram(unittest.TestCase):
    """发到 Telegram 的消息：数字要对、HTML 要转义、失败不许炸掉这一轮。"""

    def test_message_carries_the_numbers(self):
        text = notify_telegram.compose(_sample_b(), "16:03")
        self.assertIn("破位 2/4", text)
        self.assertIn("额度 50%", text)
        self.assertIn("开仓 1", text)
        self.assertIn("QQQ", text)
        self.assertIn("+1.24%", text)
        self.assertIn("16:03", text)

    def test_escapes_html(self):
        b = _sample_b()
        b["state"]["watchlist"][0]["symbol"] = "US.A&B"
        self.assertIn("A&amp;B", notify_telegram.compose(b))

    def test_no_config_is_a_skip_not_a_crash(self):
        with mock.patch.object(notify_telegram, "_read_config", return_value=None):
            r = notify_telegram.push(_sample_b())
        self.assertEqual(r["skipped"], "no_config")

    def test_send_failure_returns_result(self):
        cfg = {"token": "t", "chatId": "c"}
        with mock.patch.object(notify_telegram, "_read_config", return_value=cfg), \
                mock.patch.object(notify_telegram, "send", return_value=(False, "HTTP 400")):
            r = notify_telegram.push(_sample_b(), "16:03")
        self.assertFalse(r["ok"])

    def test_caption_is_capped(self):
        """Telegram 附件说明上限 1024，超了整条被拒收。"""
        long = "\n".join("第 %d 行" % i for i in range(400))
        cut = notify_telegram._caption(long)
        self.assertLessEqual(len(cut), 1024)
        self.assertTrue(cut.endswith("（截断）"))

    def test_document_used_when_given(self):
        """有当天快照就发附件，没有就发纯文本。"""
        import tempfile
        cfg = {"token": "t", "chatId": "c"}
        with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False) as f:
            f.write("<html></html>")
            path = f.name
        self.addCleanup(os.unlink, path)

        with mock.patch.object(notify_telegram, "_read_config", return_value=cfg), \
                mock.patch.object(notify_telegram, "send_document",
                                  return_value=(True, "HTTP 200")) as doc, \
                mock.patch.object(notify_telegram, "send") as text:
            r = notify_telegram.push(_sample_b(), "16:03", document=path)

        self.assertEqual(r["sent"], "document")
        doc.assert_called_once()
        text.assert_not_called()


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
