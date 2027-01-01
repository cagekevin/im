"""通知相关测试：/api/log 白名单。

（原 Discord push/compose 测试随 notify.py / compose/push 删除一并移除。）
"""
import os
import sys
import unittest


_L2 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_L3 = os.path.abspath(os.path.join(_L2, "..", "l3-analysis", "trading_system"))
sys.path.insert(0, _L2)
sys.path.insert(0, _L3)


class TestLogWhitelist(unittest.TestCase):
    """`/api/log` 收参数，拼路径就是目录穿越。只认白名单。"""

    def test_only_known_logs(self):
        import paths_l3
        self.assertTrue(paths_l3.log_path("server").endswith("server.log"))

    def test_rejects_other_names(self):
        import paths_l3
        for bad in ("../../etc/passwd", "events", "tick", "tick.log", ""):
            with self.subTest(name=bad):
                with self.assertRaises(ValueError):
                    paths_l3.log_path(bad)


if __name__ == "__main__":
    unittest.main()
