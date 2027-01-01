"""离线工具的项目模块路径。"""
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUTPUT_DIR = os.path.join(ROOT, "agents", "output")
DATA_DIR = os.path.join(ROOT, "agents", "data")
TRADING = os.path.join(ROOT, "l3-analysis", "trading_system")
for path in (os.path.join(ROOT, "l2-compute"), TRADING):
    if path not in sys.path:
        sys.path.insert(0, path)
import _boot_l2
import _boot_trading  # noqa: E402,F401
