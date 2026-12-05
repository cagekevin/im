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

import tick  # noqa: E402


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
