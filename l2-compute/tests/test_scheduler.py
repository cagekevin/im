"""定时开关的契约（2026-12-06 用户要求前端右上角播放/暂停）。

钉三条，都是"错了会自己开仓"的方向：
1. 文件不存在 = 暂停（默认不许自动跑）
2. 切一下立刻生效（写进去的必须读得出来）
3. 坏文件 = 暂停（fail-closed，不许把"读不懂"当成"开着"）

跑法（在 l2-compute/ 下）：
    python3 -m unittest discover -s tests -v
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

L2 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
L3 = os.path.abspath(os.path.join(L2, "..", "l3-analysis", "trading_system"))
sys.path.insert(0, L2)
sys.path.insert(0, L3)

import scheduler  # noqa: E402


class TestSchedulerSwitch(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="sched-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        env = mock.patch.dict(os.environ, {"TRADING_STATE_DIR": self.tmp})
        env.start()
        self.addCleanup(env.stop)

    def test_default_is_paused(self):
        """没点过 = 暂停。默认开启等于"没人操作也在自动交易"。"""
        self.assertFalse(scheduler.is_enabled())
        self.assertFalse(scheduler.status()["enabled"])

    def test_toggle_takes_effect_immediately(self):
        """切完立刻能读到，并留下 changedAt。"""
        on = scheduler.set_enabled(True)
        self.assertTrue(on["enabled"])
        self.assertTrue(on["changedAt"])
        self.assertTrue(scheduler.is_enabled())

        off = scheduler.set_enabled(False)
        self.assertFalse(off["enabled"])
        self.assertFalse(scheduler.is_enabled())

    def test_broken_file_fails_closed(self):
        """坏 JSON / 形状不对 → 暂停，不猜。"""
        path = scheduler.paths.scheduler_path()
        for content in ('{"enabled": tru', '{"enabled": "true"}', "[]", ""):
            with self.subTest(content=content):
                with open(path, "w", encoding="utf-8") as f:
                    f.write(content)
                self.assertFalse(scheduler.is_enabled())

    def test_rejects_non_bool(self):
        """`"false"` 是字符串不是 false——猜错就是"想关却开了"。"""
        with self.assertRaises(TypeError):
            scheduler.set_enabled("false")

    def test_file_is_valid_json(self):
        """落盘的东西必须能被别的进程/人直接读，不是内部格式。"""
        scheduler.set_enabled(True)
        with open(scheduler.paths.scheduler_path(), encoding="utf-8") as f:
            doc = json.load(f)
        self.assertIs(doc["enabled"], True)


if __name__ == "__main__":
    unittest.main()
