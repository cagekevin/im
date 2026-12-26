"""缠论 L2 适配器契约测试（PLAN-31）。

守的契约：
1. 输出形状 = 原仓库 cl_data_to_tv_chart 的 9 个键；默认配置下分型/走势段中枢为空数组，
   笔/线段/走势段/笔中枢/线段中枢/背驰/买卖点按配置产出（与仓库 Web 默认一致）。
2. 坐标 time 是 bar 下标且升序、在范围内；linestyle 只有 "0"/"1"。
3. bars 缺字段 / 配置缺显示键 → 抛错（不填 0、不静默当关）。
"""
import json
import math
import os
import sys
import unittest

_L2 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_ROOT = os.path.dirname(_L2)
if _L2 not in sys.path:
    sys.path.insert(0, _L2)

import chanlun  # noqa: E402

_CONFIG_PATH = os.path.join(_ROOT, "l3-analysis", "trading_system", "config",
                            "chanlun.json")


def _config():
    with open(_CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)


def _wave_bars(n=120):
    """确定性合成 K 线（字段与图上 bars 同形 ts/o/h/l/c；只验结构契约，不锁数值口径）。"""
    bars = []
    for i in range(n):
        base = 100.0 + 8.0 * math.sin(i / 7.0) + i * 0.05
        bars.append({"ts": str(i), "o": base, "h": base + 1.5 + (i % 3),
                     "l": base - 1.5 - (i % 2), "c": base + 0.4})
    return bars


class TestChanlunAdapter(unittest.TestCase):
    def test_default_categories_and_shape(self):
        bars = _wave_bars()
        out = chanlun.compute(bars, _config())
        for k in ("fxs", "bis", "xds", "zsds", "bi_zss", "xd_zss",
                  "zsd_zss", "bcs", "mmds"):
            self.assertIn(k, out, k)
        self.assertEqual(out["fxs"], [], "chart_show_fx 默认关 → 空数组")
        self.assertEqual(out["zsd_zss"], [], "chart_show_zsd_zs 默认关 → 空数组")
        n = len(bars)
        self.assertTrue(out["bis"], "合成波动应至少出笔")
        for b in out["bis"]:
            self.assertIn(b["linestyle"], ("0", "1"))
            for pt in b["points"]:
                self.assertTrue(0 <= pt["time"] < n)
                self.assertIsInstance(pt["time"], int)
        self.assertEqual([b["points"][0]["time"] for b in out["bis"]],
                         sorted(b["points"][0]["time"] for b in out["bis"]))
        for z in out["bi_zss"]:
            p0, p1 = z["points"][0], z["points"][1]
            self.assertTrue(0 <= p0["time"] < n and 0 <= p1["time"] < n)
            self.assertGreaterEqual(p0["price"], p1["price"])

    def test_display_toggle_controls_categories(self):
        cfg = _config()
        cfg["chart_show_fx"] = "1"
        out = chanlun.compute(_wave_bars(), cfg)
        self.assertTrue(out["fxs"])
        for fx in out["fxs"]:
            self.assertIn(fx["text"], ("ding", "di"))
            self.assertTrue(0 <= fx["points"][0]["time"] < 120)

    def test_missing_bar_field_raises(self):
        bars = _wave_bars(10)
        del bars[3]["l"]
        with self.assertRaises(ValueError):
            chanlun.compute(bars, _config())

    def test_missing_display_key_raises(self):
        cfg = _config()
        del cfg["chart_show_bi"]
        with self.assertRaises((KeyError, ValueError)):
            chanlun.compute(_wave_bars(10), cfg)


if __name__ == "__main__":
    unittest.main()
