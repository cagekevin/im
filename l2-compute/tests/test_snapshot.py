"""P5-b：每日快照页。

核心不是"能生成"，是**不许改写历史**。
只验 md5 不变是空验证——一个"看到文件存在就退出"的实现当然不变，
所以这里同时验 mtime，并要求跳过原因是明确的。
"""
import os
import sys
import tempfile
import unittest

L2 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
L3 = os.path.abspath(os.path.join(L2, "..", "l3-analysis", "trading_system"))
sys.path.insert(0, L2)
sys.path.insert(0, os.path.join(L3, "ledger"))
# snapshot_page 是 L3 呈现层（import read_model），两者都在 trading_system/server/
sys.path.insert(0, os.path.join(L3, "server"))
sys.path.insert(0, L3)

import paths_l3 as paths
import read_model
import snapshot_page
import timeutil


class SnapCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._old_dir = paths.snapshots_dir
        paths.snapshots_dir = lambda: self.tmp
        self.today = timeutil.today()

    def tearDown(self):
        paths.snapshots_dir = self._old_dir

    def page(self, date):
        return os.path.join(self.tmp, "%s.html" % date)


class TestNeverOverwriteHistory(SnapCase):

    def test_existing_history_is_skipped(self):
        """历史日已存在 → 跳过，文件内容和 mtime 都不许变。"""
        old = self.page("2026-01-05")
        with open(old, "w", encoding="utf-8") as f:
            f.write("SENTINEL")
        before_mtime = os.path.getmtime(old)

        info = snapshot_page.generate("2026-01-05")

        self.assertTrue(info["skipped"])
        self.assertIn("不覆盖", info["reason"])
        self.assertEqual(open(old, encoding="utf-8").read(), "SENTINEL")
        self.assertEqual(os.path.getmtime(old), before_mtime,
                         "mtime 变了说明它偷偷重写过")

    def test_future_date_rejected(self):
        """未来日期必须拒绝：daily(future) 会现算，等于拿今天的盘面伪造未来。"""
        info = snapshot_page.generate("2099-01-01")

        self.assertTrue(info["skipped"])
        self.assertIn("未来", info["reason"])
        self.assertFalse(os.path.exists(self.page("2099-01-01")))

    def test_today_can_be_regenerated(self):
        """当日允许覆盖（以最后一次为准）。"""
        info1 = snapshot_page.generate()
        self.assertFalse(info1["skipped"])
        first = open(self.page(self.today), encoding="utf-8").read()

        info2 = snapshot_page.generate()
        self.assertFalse(info2["skipped"], "今天应该允许重跑")
        second = open(self.page(self.today), encoding="utf-8").read()
        self.assertEqual(len(first) > 0, True)
        self.assertIn("收盘快照", second)


class TestSingleFile(SnapCase):

    def test_no_external_refs(self):
        """断网双击要能开：不许有 http / 外链 CSS / 外链 script。"""
        snapshot_page.generate()
        html = open(self.page(self.today), encoding="utf-8").read()

        for probe in ("http://", "https://", "<script src", "<link rel=\"stylesheet\""):
            self.assertNotIn(probe, html, "单文件被破坏：%s" % probe)

    def test_under_budget(self):
        info = snapshot_page.generate()
        self.assertLess(info["kb"], snapshot_page.MAX_KB)

    def test_has_data_cutoff_and_sources(self):
        snapshot_page.generate()
        html = open(self.page(self.today), encoding="utf-8").read()
        self.assertIn("数据截止", html)
        self.assertIn("l1-base/data/kline/daily", html, "页脚要能追溯数据来源")


class TestIndex(SnapCase):

    def test_index_lists_dates(self):
        snapshot_page.generate()
        idx = open(os.path.join(self.tmp, "index.html"), encoding="utf-8").read()
        self.assertIn(self.today, idx)
        self.assertIn("每日快照", idx)


class TestSkippedNames(SnapCase):
    """PRD「放弃了哪几只」：只给个数就是没回答。

    这条测的是"删掉名单列会不会红"——把 _actions_block 里那段 detail 渲染删掉，
    test_names_are_rendered 必须失败。
    """

    def _payload(self):
        return {
            "date": self.today, "asOf": "2026-12-04T16:00:00-05:00",
            "paramsVersion": "t", "breachCount": 0, "breachEffective": 0,
            "quotaPct": 50, "market": [], "watchlist": [], "positions": [],
            "ledger": [], "account": {}, "concepts": [], "anomalies": [],
            "brief": [], "gaps": [],
            "actions": {
                "open": [], "close": [],
                "skipped": [{"reason": "quota_insufficient", "count": 2}],
                "skippedDetail": [
                    {"symbol": "US.RGTI", "level": "daily",
                     "reason": "quota_insufficient", "rank": 6,
                     "quotaRemain": 0.0},
                    {"symbol": "US.QBTS", "level": "daily",
                     "reason": "concept_limit", "rank": 7, "quotaRemain": 0.0},
                ],
            },
        }

    def test_names_are_rendered(self):
        html = snapshot_page._actions_block(self._payload())
        self.assertIn("RGTI", html, "放弃了哪几只必须写名字，不能只给个数")
        self.assertIn("QBTS", html, "每条被放弃的都要单独一行")

    def test_no_detail_says_nothing_extra(self):
        """老 payload 没有 skippedDetail 时不许崩，只是少一张表。"""
        p = self._payload()
        p["actions"].pop("skippedDetail")
        html = snapshot_page._actions_block(p)
        self.assertIn("额度不足", html)

    def test_decision_reasons_match_executor(self):
        """放弃名单的口径必须和落盘 skipped 的口径一致。

        executor 改了 SKIP_WRITE_REASONS 而 read_model 没跟上，
        就会出现"账本里留痕了、快照上却看不到"——这条测试钉住它。
        """
        import executor
        self.assertEqual(tuple(read_model.DECISION_REASONS),
                         tuple(executor.SKIP_WRITE_REASONS))


if __name__ == "__main__":
    unittest.main()
