"""信号池隐藏：展示意图，不进账本、不进判定。

**为什么这样设计**：只写在 `read_model.hidden_ids()`（唯一真相源），
本文件只锁契约，不重复理由。改测试前先读那段。

核心契约（违反了会真坏东西）：
1. 隐藏按 eventId，不是 symbol —— 下一次 CD 是新编号，自动回到信号池
2. 写入只动 config/hidden.json —— events.jsonl 一个字节都不变
3. 入参校验：eventIds 非空字符串数组、hidden 必须是 bool

跑法（在 l2-compute/ 下）：
    python3 -m unittest tests.test_hidden_api -v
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
sys.path.insert(0, os.path.join(L3, "ledger"))
sys.path.insert(0, os.path.join(L3, "server"))
sys.path.insert(0, L3)

import events       # noqa: E402
import paths_l3 as paths  # noqa: E402
import read_model   # noqa: E402
import writer       # noqa: E402


def entry(sym, level, event_id, date="2026-12-08"):
    return {"symbol": sym, "level": level, "eventId": event_id,
            "date": date, "cdDate": date}


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.hidden_path = os.path.join(self.tmp, "hidden.json")
        self._patched = mock.patch.object(paths, "hidden_path",
                                          return_value=self.hidden_path)
        self._patched.start()
        self._old_events = events.EVENTS_PATH
        events.EVENTS_PATH = os.path.join(self.tmp, "events.jsonl")
        open(events.EVENTS_PATH, "w").close()

    def tearDown(self):
        self._patched.stop()
        events.EVENTS_PATH = self._old_events

    def post(self, body):
        import app
        import asyncio

        class Req(object):
            async def json(self):
                return body

        return asyncio.get_event_loop().run_until_complete(app.api_hidden(Req()))

    def lines(self):
        with open(events.EVENTS_PATH, encoding="utf-8") as f:
            return [json.loads(x) for x in f if x.strip()]


class TestHideIsPerSignal(Case):
    """藏的是这次信号，不是这只票。"""

    def test_hidden_event_dropped_new_event_returns(self):
        old = entry("US.MSTR", "daily", "evt-old")
        new = entry("US.MSTR", "daily", "evt-new")
        self.assertEqual(read_model.visible_watch_entries([old], {"evt-old"}), [])
        # 新 CD 是新编号，即使同一只票同一周期也不被挡
        self.assertEqual(read_model.visible_watch_entries([new], {"evt-old"}), [new])

    def test_partial_hide_keeps_other_periods(self):
        daily = entry("US.MSTR", "daily", "evt-d")
        h2 = entry("US.MSTR", "2h", "evt-2h")
        out = read_model.visible_watch_entries([daily, h2], {"evt-d"})
        self.assertEqual([x["eventId"] for x in out], ["evt-2h"])

    def test_entry_without_id_is_never_hidden(self):
        """老账本没有 eventId：不能因为缺字段就误藏。"""
        old = {"symbol": "US.A", "level": "daily"}
        old.pop("eventId", None)
        self.assertEqual(read_model.visible_watch_entries([old], {"evt-x"}), [old])


class TestApiHidden(Case):
    """写入口只动展示配置。"""

    def test_write_hidden_does_not_touch_ledger(self):
        writer.append({"date": "2026-12-08", "type": "watch_add",
                       "symbol": "US.A", "level": "daily", "eventId": "evt-a"})
        before = self.lines()
        r = self.post({"eventIds": ["evt-a"], "hidden": True})
        self.assertTrue(r["ok"])
        self.assertEqual(self.lines(), before, "隐藏不许写进账本")
        self.assertEqual(read_model.hidden_ids(), {"evt-a"})

    def test_unhide_removes_id(self):
        self.post({"eventIds": ["evt-a", "evt-b"], "hidden": True})
        self.post({"eventIds": ["evt-a"], "hidden": False})
        self.assertEqual(read_model.hidden_ids(), {"evt-b"})

    def test_bad_args_rejected(self):
        self.assertEqual(self.post({"eventIds": [], "hidden": True}).status_code, 422)
        self.assertEqual(self.post({"eventIds": ["evt-a"], "hidden": "yes"}).status_code, 422)
        self.assertFalse(os.path.exists(self.hidden_path))


if __name__ == "__main__":
    unittest.main()
