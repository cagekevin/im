"""缠论 L2 适配器契约测试（PLAN-31）。

守的契约：bars 缺字段 / 配置缺显示键 → 抛错（不填 0、不静默当关，ADR-0000）。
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
