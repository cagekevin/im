"""P5-b：每日快照页。**只验契约，不验文案、不验当日能否生成。**

契约有四条：
1. 历史永不覆盖（内容 + mtime 都不许变）；
2. 未来日不生成（拿今天的盘面伪造未来）；
3. 单文件能断网打开（没有外链资源）、体积在预算内、能看见数据截止与来源；
4. 启动数据只有一个公共来源；诊断字段只出现在 live；概念成员行不内嵌行情。

**为什么不再生成真实快照**：generate() 依赖当日数据能否算全、体积是否超过 MAX_KB，
任何一天数据增长或上游抖动都会让"生成成功"失败，但那不是这些契约被破坏。
改为直接把确定的 payload 喂给纯函数 render / render_index，以及只读 read_model 的
结构契约——测的是"渲染器和读模型守不守规矩"，与"今天生不生产"解耦。
"""
import json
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

TODAY = timeutil.today()


def fixture_payload():
    """构造满足 render 契约的最小 payload（不依赖当日数据、不写盘）。"""
    return {
        "date": TODAY,
        "health": read_model.health_payload(),
        "daily": {
            "date": TODAY, "brief": [], "concepts": [],
            "market": [{"source": "l1-base/data/kline/daily/US.XXX.json"}],
        },
        "concepts": {},
        "stocks": {},
        "meta": {"sources": ["l1-base/data/kline/daily"], "asOf": TODAY},
    }


class SnapCase(unittest.TestCase):
    """需要独立快照目录的用例（覆盖/拒绝），共用一个 patch 的壳。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._old_dir = paths.snapshots_dir
        paths.snapshots_dir = lambda: self.tmp
        self.today = TODAY

    def tearDown(self):
        paths.snapshots_dir = self._old_dir
        shutil.rmtree(self.tmp, ignore_errors=True)

    def page(self, date):
        return os.path.join(self.tmp, "%s.html" % date)


class TestNeverOverwriteHistory(SnapCase):
    """generate() 的分支契约：历史跳过、未来拒绝、当日可重跑。
    用最小 stub 替掉 _payload，验的是分支逻辑本身，不受当日数据/体积影响。
    """

    def setUp(self):
        super().setUp()
        self._old_payload = snapshot_page._payload
        snapshot_page._payload = lambda date: fixture_payload()

    def tearDown(self):
        snapshot_page._payload = self._old_payload
        super().tearDown()

    def test_existing_history_is_skipped(self):
        """历史日已存在 → 跳过，文件内容和 mtime 都不许变。"""
        old = self.page("2026-01-05")
        with open(old, "w", encoding="utf-8") as f:
            f.write("SENTINEL")
        before_mtime = os.path.getmtime(old)

        info = snapshot_page.generate("2026-01-05")

        self.assertTrue(info["skipped"])
        self.assertIn("不覆盖", info["reason"])
        with open(old, encoding="utf-8") as f:
            self.assertEqual(f.read(), "SENTINEL")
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
        with open(self.page(self.today), encoding="utf-8") as f:
            first = f.read()

        info2 = snapshot_page.generate()
        self.assertFalse(info2["skipped"], "今天应该允许重跑")
        with open(self.page(self.today), encoding="utf-8") as f:
            second = f.read()

        self.assertTrue(first, "第一次生成不能是空文件")
        self.assertGreater(len(second), 1000, "重跑之后还是要有一整页")


class TestSingleFile(unittest.TestCase):
    """断网双击要能开：**不许有外链资源**。直接验 render 的产物契约。

    注意断言的是"没有外部资源引用"，不是"字符串里没有 http://"——
    SVG 命名空间常量 `http://www.w3.org/2000/svg` 是合法且必须的，
    按裸子串断言，会把一个正确的页面判成"被破坏"（2026-12-05 修）。
    """

    @classmethod
    def setUpClass(cls):
        cls.html = snapshot_page.render(fixture_payload())

    def test_no_external_refs(self):
        self.assertTrue(self.html)
        for probe in ('<script src', '<link rel="stylesheet"', 'src="http',
                      'href="http'):
            self.assertNotIn(probe, self.html, "单文件被破坏：%s" % probe)

    def test_under_budget(self):
        size_kb = len(self.html.encode("utf-8")) / 1024
        self.assertLess(size_kb, snapshot_page.MAX_KB)

    def test_has_data_cutoff_and_sources(self):
        """页面要能回答"这份快照到哪一天、数字从哪来"。"""
        self.assertIn("数据截止", self.html)
        self.assertIn("l1-base/data/kline/daily", self.html)


class TestIndex(unittest.TestCase):

    def test_index_lists_dates(self):
        index = snapshot_page.render_index([TODAY])
        self.assertIn(TODAY, index)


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

        # 快照内嵌的 health 与公共 health_payload 同源同构（render 不改字段）
        snap = json.loads(
            snapshot_page.render(fixture_payload()).split(
                '<script id="snapshot-data" type="application/json">', 1)[1]
            .split("</script>", 1)[0])["health"]
        self.assertEqual(snap, pub)


class TestConceptMembersReferenceDailyBrief(unittest.TestCase):
    """快照里的概念成员行只存状态 + byLevel，行情一律从 daily.brief 解析。

    在线接口与静态快照共用这一条契约；谁再内嵌一份 quote/brief，
    快照体积会立刻反弹，两种模式的字段也会开始漂移。
    """

    def test_snapshot_members_are_state_only(self):
        ctx = read_model._ctx()
        daily = read_model.daily(TODAY, ctx)
        brief = {r["symbol"]: r for r in daily.get("brief") or []}
        self.assertTrue(brief, "契约前提：当日 brief 非空")
        # 取一个有成员的概念，直接验 concept_detail 的成员行结构（不经过快照生成）
        concepts = daily.get("concepts") or []
        self.assertTrue(concepts, "契约前提：当日有概念")
        c = concepts[0]
        detail = read_model.concept_detail(c["concept"], c.get("sub") or None,
                                          days=10, ctx=ctx, brief_rows=daily.get("brief"))
        self.assertNotIn("brief", detail,
                         "%s 又随概念详情复制了成员行情" % c["concept"])
        for m in detail.get("members", []):
            self.assertNotIn("close", m, "%s 的成员行内嵌了 quote" % c["concept"])
            self.assertNotIn("periods", m, "%s 的成员行内嵌了 quote" % c["concept"])
            if m.get("haveData"):
                self.assertIn(m["symbol"], brief,
                              "%s 的成员 %s 在 daily.brief 里找不到"
                              % (c["concept"], m["symbol"]))


if __name__ == "__main__":
    unittest.main()
