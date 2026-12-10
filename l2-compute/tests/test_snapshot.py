"""P5-b：每日快照页。**只验契约，不验文案。**

契约有四条：
1. 历史永不覆盖（内容 + mtime 都不许变）；
2. 未来日不生成（拿今天的盘面伪造未来）；
3. 单文件能断网打开（没有外链资源）；
4. 页面上能看见数据截止和数据来源。

生成一次快照 = 跑一轮 build + 85 只票 + 全部概念页。原来每条断言各生成一次，
一个模块生成 6 遍，19 秒里九成花在重复生成同一张页面。现在**整个模块只生成一次**，
按页面文案断言的用例已经删掉——文案不是契约，改一次版就要改测试。
"""
import os
import shutil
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

_SHARED = {}


def shared_page():
    """生成**一次**今天 + 索引，全模块共用。返回 {tmp, info, html, index}。"""
    if not _SHARED:
        tmp = tempfile.mkdtemp()
        old = paths.snapshots_dir
        old_render = snapshot_page.render
        captured = {}

        def _capture(payload):
            captured["payload"] = payload
            return old_render(payload)

        paths.snapshots_dir = lambda: tmp
        snapshot_page.render = _capture
        try:
            info = snapshot_page.generate()
            today = timeutil.today()
            page = os.path.join(tmp, "%s.html" % today)
            html = open(page, encoding="utf-8").read() if os.path.exists(page) else ""
            index = open(paths.snapshot_index(), encoding="utf-8").read()
        finally:
            snapshot_page.render = old_render
            paths.snapshots_dir = old
        _SHARED.update(tmp=tmp, info=info, html=html, index=index,
                       today=today, payload=captured.get("payload"))
    return _SHARED


def tearDownModule():
    if _SHARED.get("tmp"):
        shutil.rmtree(_SHARED["tmp"], ignore_errors=True)


class SnapCase(unittest.TestCase):
    """需要**独立**快照目录的用例（覆盖/拒绝），共用一个 patch 的壳。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._old_dir = paths.snapshots_dir
        paths.snapshots_dir = lambda: self.tmp
        self.today = timeutil.today()

    def tearDown(self):
        paths.snapshots_dir = self._old_dir
        shutil.rmtree(self.tmp, ignore_errors=True)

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

        self.assertTrue(first, "第一次生成不能是空文件")
        self.assertGreater(len(second), 1000, "重跑之后还是要有一整页")


class TestSingleFile(unittest.TestCase):
    """断网双击要能开：**不许有外链资源**。

    注意断言的是"没有外部资源引用"，不是"字符串里没有 http://"——
    SVG 命名空间常量 `http://www.w3.org/2000/svg` 是合法且必须的，
    按裸子串断言，会把一个正确的页面判成"被破坏"（2026-12-05 修）。
    """

    def test_no_external_refs(self):
        html = shared_page()["html"]
        self.assertTrue(html)
        for probe in ('<script src', '<link rel="stylesheet"', 'src="http',
                      'href="http'):
            self.assertNotIn(probe, html, "单文件被破坏：%s" % probe)

    def test_under_budget(self):
        info = shared_page()["info"]
        self.assertFalse(info["skipped"])
        self.assertLess(info["kb"], snapshot_page.MAX_KB)

    def test_has_data_cutoff_and_sources(self):
        """页面要能回答"这份快照到哪一天、数字从哪来"。"""
        html = shared_page()["html"]
        self.assertIn("数据截止", html)
        self.assertIn("l1-base/data/kline/daily", html)


class TestIndex(unittest.TestCase):

    def test_index_lists_dates(self):
        shared = shared_page()
        self.assertIn(shared["today"], shared["index"])


class TestHealthPayload(unittest.TestCase):
    """启动数据只有一个公共来源；诊断字段只出现在 live。"""

    PUBLIC = {"levels", "symbols", "defaultLevel", "ui", "discipline", "g3Passed",
              "marketHealth", "rs"}
    DIAG = {"ok", "today", "eventsPath", "eventsBytes", "stateIsolated"}

    def test_public_fields_shared_diagnostics_live_only(self):
        import app

        pub = read_model.health_payload()
        self.assertEqual(set(pub), self.PUBLIC)

        live = app.health()
        self.assertEqual(set(live) - self.PUBLIC, self.DIAG)
        self.assertEqual({k: live[k] for k in self.PUBLIC}, pub)

        snap = shared_page()["payload"]["health"]
        self.assertEqual(snap, pub)


class TestConceptMembersReferenceDailyBrief(unittest.TestCase):
    """快照里的概念成员行只存状态 + byLevel，行情一律从 daily.brief 解析。

    在线接口与静态快照共用这一条契约；谁再内嵌一份 quote/brief，
    快照体积会立刻反弹，两种模式的字段也会开始漂移。
    """

    def test_snapshot_members_are_state_only(self):
        payload = shared_page()["payload"]
        self.assertTrue(payload)
        brief = {r["symbol"]: r for r in payload["daily"]["brief"]}
        for key, detail in payload["concepts"].items():
            self.assertNotIn("brief", detail,
                             "%s 又随概念详情复制了成员行情" % key)
            for m in detail["members"]:
                self.assertNotIn("close", m, "%s 的成员行内嵌了 quote" % key)
                self.assertNotIn("periods", m, "%s 的成员行内嵌了 quote" % key)
                if m.get("haveData"):
                    self.assertIn(m["symbol"], brief,
                                  "%s 的成员 %s 在 daily.brief 里找不到"
                                  % (key, m["symbol"]))


if __name__ == "__main__":
    unittest.main()
