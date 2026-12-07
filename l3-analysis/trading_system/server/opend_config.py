"""OpenD 盘中配置的唯一读写口。**只影响显示，不进判定/账本。**

配置在 `config/opend.json`：
  {"periods": ["30m","60m",...], "lookback": 10}

默认值：periods = REST 默认 6 个日内周期（KNOWN 去掉 daily/weekly），lookback=10（软上限 60）。
周期合法性由 `FUTU_KTYPE`（L1 的数据商事实）校验——但 L3 不 import L1，
所以这里只做"名字是字符串"的基本校验，真正的 ktype 校验在 adapter（收口项 1/7）。
"""
import json
import os

import _boot_trading  # noqa: E402,F401  sys.path 只在这里设一次

import paths_l3 as paths


def _default_periods():
    import periods
    # daily 默认在：观察台首页卡片就是日线，盘中不抓日线等于 OpenD 白接。
    # weekly 排除：周线由 REST 从日线聚合，盘中看周线没有独立意义。
    return [p for p in periods.KNOWN if p != "weekly"]


def read():
    """读配置，缺文件/坏文件一律返回默认值，不抛、不造假。"""
    path = paths.opend_path()
    doc = {}
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                doc = json.load(f)
        except (OSError, ValueError):
            doc = {}
    if not isinstance(doc, dict):
        doc = {}
    ps = doc.get("periods")
    if not isinstance(ps, list) or not ps or any(not isinstance(p, str) for p in ps):
        ps = _default_periods()
    n = doc.get("lookback")
    if not isinstance(n, int) or isinstance(n, bool) or n < 1:
        n = 10
    return {"periods": ps, "lookback": min(n, 60)}
