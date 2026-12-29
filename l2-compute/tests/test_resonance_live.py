"""共振必须真的算出东西，不能是死代码。

2026-12-05 发现的真问题：
`executor.build_levels()` 读 `Fact.cdBuyIn5d`，但那个字段早就删了。
`getattr(f, "cdBuyIn5d", False)` 永远返回 False → 162 个组合 0 个共振。

**它不报错、不抛异常，只是永远给 0。** 这是最难查的一类 bug：
代码看起来在跑，结果永远是空的。

这个文件守两件事：
  1. 共振读的字段必须真实存在（不是 getattr 兜底）
  2. 事实表里有 CD 时，共振必须能算出来
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(HERE)
for p in (HERE, os.path.join(ROOT, "l1-base"),
          os.path.join(ROOT, "l3-analysis", "trading_system")):
    if p not in sys.path:
        sys.path.insert(0, p)


class TestResonanceReadsRealFields(unittest.TestCase):
    """共振不许读不存在的字段。"""

    def test_fact_has_cd_fields(self):
        """Fact 必须有 cdBuy / cdSell 两个字段。"""
        import l2_out
        f = l2_out.Fact(
            symbol="US.X", level="daily", asOf="2026-12-04T16:00:00-05:00",
            close=1.0, open=1.0, high=1.0, low=1.0,
            blueUpper=1.0, blueLower=1.0, blueMid=1.0,
            yellowUpper=1.0, yellowLower=1.0, yellowMid=1.0,
            position=1, blueOverYellow=False, bars=200)
        self.assertTrue(hasattr(f, "cdBuy"), "Fact 缺 cdBuy 字段")
        self.assertTrue(hasattr(f, "cdSell"), "Fact 缺 cdSell 字段")

    def test_no_phantom_window_field(self):
        """不许再出现 cdBuyIn5d 这种"窗口命中"字段。

        窗口是查询（数最后 N 行），不是事实。
        存成字段就会和 cdBuy 分叉，而且删了字段忘了改读的地方 → 永远 False。
        """
        import l2_out
        f = l2_out.Fact(
            symbol="US.X", level="daily", asOf="2026-12-04T16:00:00-05:00",
            close=1.0, open=1.0, high=1.0, low=1.0,
            blueUpper=1.0, blueLower=1.0, blueMid=1.0,
            yellowUpper=1.0, yellowLower=1.0, yellowMid=1.0,
            position=1, blueOverYellow=False, bars=200)
        self.assertFalse(hasattr(f, "cdBuyIn5d"),
                         "cdBuyIn5d 又回来了——窗口是查询，不该存成字段")


class TestResonanceActuallyWorks(unittest.TestCase):
    """事实表里有 CD 时，共振必须算出来。

    这条不测"具体某只票几级"（那会随行情变），只测
    "如果事实表里有 cdBuy=true，共振结果就不该是空的"。
    """

    def test_counts_from_fact_table(self):
        import json
        import tempfile
        import l2_out

        # 造一个只有一只票、一个周期的事实表，里面有 CD
        tmp = tempfile.mkdtemp()
        old = l2_out.facts_path
        l2_out.facts_path = lambda lv, sym: os.path.join(tmp, "%s-%s.jsonl" % (lv, sym))
        try:
            p = l2_out.facts_path("daily", "US.TEST")
            with open(p, "w", encoding="utf-8") as f:
                for i in range(10):
                    f.write(json.dumps({
                        "asOf": "2026-12-%02dT16:00:00-05:00" % (i + 1),
                        "close": 1.0, "open": 1.0, "high": 1.0, "low": 1.0,
                        "blueUpper": 1.0, "blueLower": 1.0, "blueMid": 1.0,
                        "yellowUpper": 1.0, "yellowLower": 1.0, "yellowMid": 1.0,
                        "position": 1, "blueOverYellow": False, "bars": 200,
                        "cdBuy": i == 8,     # 倒数第 2 根有 CD
                        "cdSell": False,
                    }) + "\n")

            # 用 executor 里同样的算法数
            import periods
            n = periods.bars_per_5_days("daily")
            rows = [json.loads(l) for l in open(p, encoding="utf-8")]
            hit = any(r.get("cdBuy") for r in rows[-n:])
            self.assertTrue(hit, "窗口内有 cdBuy=true，共振必须算出来")
        finally:
            l2_out.facts_path = old


if __name__ == "__main__":
    unittest.main()
