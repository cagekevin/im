"""设置页的读与写：**口径锁**。

每条都对应一个"写进去会坏东西"的后果，说不清就不写：

| 守什么 | 违反会出什么错 |
|---|---|
| 时刻必须是 HH:MM | 那一档永远不开（窗口算不出来） |
| 写完能读回来 | 配置写坏了没人知道 |
| token 永不回显 | 凭据落在 DOM / 截图 / 浏览器历史里 |
| 只写 channelId 不动 token | 改个频道号把 bot 弄坏 |

跑法：在 l2-compute/ 下 `python3 -m unittest discover -s tests`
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
import envfile  # noqa: E402
import paths_l3 as paths  # noqa: E402
import settings  # noqa: E402

# patch 之前留一份原函数：测试里要把路径钉到临时文件，但仍走真实读写实现。
_real_envfile = mock.Mock(read=envfile.read, update=envfile.update)

_SLOTS = ["10:00", "16:00"]


def _payload(slots=None, notify_at=None):
    return {"slots": list(slots if slots is not None else _SLOTS),
            "notifyAt": list(notify_at if notify_at is not None else ["16:00"])}


def _intent(slots=None, window=15, delay=3):
    return {
        "version": "test",
        "defaultLevel": "daily",
        "marketConcept": "大盘",
        "schedule": {
            "slots": list(slots if slots is not None else _SLOTS),
            "notifyAt": ["16:00"],
            "windowMinutes": window,
            "delayMinutes": delay,
        },
    }


class TestSettings(unittest.TestCase):
    """读 + 写。都走临时文件，**不碰真配置**。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="settings-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.intent = os.path.join(self.tmp, "intent.json")
        self.env = os.path.join(self.tmp, ".env")

        p1 = mock.patch.object(paths, "intent_path", return_value=self.intent)
        # 走真实的 envfile 读写实现，只把路径钉到临时文件——不碰仓库根的真 .env。
        p2 = mock.patch.object(envfile, "read",
                               side_effect=lambda *a, **k: _real_envfile.read(self.env))
        p3 = mock.patch.object(envfile, "update",
                               side_effect=lambda changes: _real_envfile.update(
                                   changes, path=self.env))
        p1.start(); p2.start(); p3.start()
        self.addCleanup(p1.stop); self.addCleanup(p2.stop); self.addCleanup(p3.stop)
        decide._INTENT_CACHE.clear()
        self.addCleanup(decide._INTENT_CACHE.clear)

        self._write_intent(_intent())

    def _write_intent(self, doc):
        with open(self.intent, "w", encoding="utf-8") as f:
            json.dump(doc, f)
        decide._INTENT_CACHE.clear()

    def _write_discord(self, doc):
        changes = {}
        if "token" in doc:
            changes["DISCORD_TOKEN"] = doc["token"]
        if "channelId" in doc:
            changes["DISCORD_CHANNEL_ID"] = str(doc["channelId"])
        _real_envfile.update(changes, path=self.env)

    def _read_discord(self):
        d = _real_envfile.read(self.env)
        return {"token": d.get("DISCORD_TOKEN"),
                "channelId": d.get("DISCORD_CHANNEL_ID")}

    # ---- 校验：每一条都要拦住 ----

    def test_rejects_what_would_break_things(self):
        """时刻写坏了，那一档永远不开。"""
        cases = [
            ("时刻不是 HH:MM", _payload(["25:00"])),
            ("空表", _payload([])),
            ("推送时刻不是 HH:MM", _payload(notify_at=["9:00"])),
        ]
        for name, payload in cases:
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    settings.write("schedule", payload)

    def test_unknown_section_is_refused(self):
        with self.assertRaises(ValueError):
            settings.write("trading", {})

    # ---- 写：能落盘、能读回、说得清改了什么 ----

    def test_write_round_trip(self):
        """写完读回来一样（配置写坏了没人知道，所以这条要有）。"""
        settings.write("schedule",
                       _payload(["09:00", "11:30", "16:00"], ["11:30", "16:30"]))
        got = settings.read()["schedule"]
        self.assertEqual(got["slots"], ["09:00", "11:30", "16:00"])
        self.assertEqual(got["notifyAt"], ["11:30", "16:30"])

    def test_diff_says_what_changed(self):
        """页面要靠 diff 显示"已保存，改了这些"。"""
        r = settings.write("schedule", _payload(["10:00", "15:00", "16:00"], ["17:00"]))
        fields = [d["field"] for d in r["diff"]]
        self.assertEqual(fields, ["slots", "notifyAt"])

    def test_same_values_produce_empty_diff(self):
        self.assertEqual(settings.write("schedule", _payload())["diff"], [])

    def test_no_change_does_not_stamp_changed_at(self):
        """没改就不写 —— 写一遍会把 changedAt 刷成"最后点击保存的时间"，
        而它要表达的是"最后一次真正改动"。"""
        settings.write("schedule", _payload(["10:00", "15:00", "16:00"]))
        with open(self.intent, encoding="utf-8") as f:
            first = json.load(f)["schedule"]["changedAt"]
        self.assertTrue(first)

        self.assertEqual(settings.write("schedule",
                                        _payload(["10:00", "15:00", "16:00"]))["diff"], [])
        with open(self.intent, encoding="utf-8") as f:
            second = json.load(f)["schedule"]["changedAt"]
        self.assertEqual(first, second)

    def test_changed_at_is_stamped_but_version_is_not(self):
        """留痕用 changedAt，**不给 intent.version 造读者**。"""
        settings.write("schedule", _payload(["10:00", "14:00", "16:00"]))
        with open(self.intent, encoding="utf-8") as f:
            doc = json.load(f)
        self.assertTrue(doc["schedule"].get("changedAt"))
        self.assertEqual(doc["version"], "test")

    # ---- 通知段：token 只写不读 ----

    def test_token_is_never_echoed(self):
        """凭据一旦显示就落在 DOM / 截图 / 浏览器历史里。"""
        self._write_discord({"token": "SECRET-TOKEN", "channelId": "1581174922137309224"})
        got = settings.read()["notify"]
        self.assertTrue(got["tokenConfigured"])
        self.assertNotIn("SECRET-TOKEN", json.dumps(got, ensure_ascii=False))

    def test_writing_channel_id_keeps_the_token(self):
        """改个频道号不该把 bot 弄坏。"""
        self._write_discord({"token": "SECRET-TOKEN", "channelId": "111"})
        settings.write("notify", {"channelId": "222"})
        self.assertEqual(self._read_discord()["token"], "SECRET-TOKEN")
        self.assertEqual(self._read_discord()["channelId"], "222")

    def test_writing_token_never_returns_it(self):
        self._write_discord({"channelId": "111"})
        r = settings.write("notify", {"token": "SECRET-TOKEN"})
        self.assertNotIn("SECRET-TOKEN", json.dumps(r, ensure_ascii=False))

    def test_empty_token_is_refused(self):
        self._write_discord({"channelId": "111"})
        with self.assertRaises(ValueError):
            settings.write("notify", {"token": ""})


if __name__ == "__main__":
    unittest.main()
