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
from types import SimpleNamespace  # noqa: E402


def _sample_b():
    """一轮判定的最小形状。字段名和 executor.build 的返回保持一致。"""
    return {
        "today": "2026-12-04",
        "as_of": "2026-12-04T16:00:00-05:00",
        "params": {},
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
        text = self._text(notify_discord.compose(_sample_b()))
        self.assertIn("数据截止 2026-12-04T16:00", text)
        self.assertIn("开仓 1", text)

    def test_no_config_is_a_skip_not_a_crash(self):
        with mock.patch.object(notify_discord, "_read_config", return_value=None):
            r = notify_discord.push(_sample_b())
        self.assertEqual(r["skipped"], "no_config")

    def test_send_failure_returns_result(self):
        cfg = {"token": "t", "channelId": "c"}
        with mock.patch.object(notify_discord, "_read_config", return_value=cfg), \
                mock.patch.object(notify_discord, "_post", return_value=(False, "HTTP 400")):
            r = notify_discord.push(_sample_b())
        self.assertFalse(r["ok"])

    def test_push_sends_embed(self):
        cfg = {"token": "t", "channelId": "c"}
        with mock.patch.object(notify_discord, "_read_config", return_value=cfg), \
                mock.patch.object(notify_discord, "_post",
                                  return_value=(True, "HTTP 200")) as post:
            r = notify_discord.push(_sample_b())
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
            notify_discord.push(_sample_b())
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
