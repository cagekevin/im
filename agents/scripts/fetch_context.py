#!/usr/bin/env python3
"""背景采集命令入口。"""
import os
import runpy
import sys

source_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "l1-base", "stock-screener"))
sys.path.insert(0, source_dir)
runpy.run_path(os.path.join(source_dir, "fetch_context.py"), run_name="__main__")
