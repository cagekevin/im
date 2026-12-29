#!/usr/bin/env python3
"""RS 命令入口，采集由 L1 执行。"""
import os
import runpy
import sys

root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if "--rebuild" in sys.argv and "--symbols" not in sys.argv:
    sys.path.insert(0, os.path.join(root, "l3-analysis", "trading_system"))
    import _boot_trading
    import concepts
    sys.argv.extend(["--symbols", ",".join(concepts.all_members())])
runpy.run_path(os.path.join(root, "l1-base", "stock-screener", "download_rs_history.py"), run_name="__main__")
