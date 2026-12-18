"""外部数据适配器：stock-screener 盘后快照 → L1 落盘。只搬运，不判断。

本脚本**只同步 static-data 独有的两个产物**（2026-12-19 收口）：
  https://xang1234.github.io/stock-screener/static-data/manifest.json
    → data_root（形如 g/20261210T110812Z-50f5f4a1/）
    → <data_root>markets/us/home.json          大盘健康
    → <data_root>markets/us/breadth.json       大盘宽度（4%涨跌/比率/站上均线…自带历史）

**RS 不再从这里拉**：RS 唯一来源是对方 release `market-history-us-v1`，
由 `agents/scripts/download_rs_history.py --days` 下载原始到 rs-history/、
`--rebuild` 投影到 rs/。本脚本若也拉 chunks 里的 RS，会和 release 形成两个
源、两个"最新日期"的分叉。

`select_rows` 保留：它是 RS 投影的唯一实现，被 download_rs_history.py 复用。

用法：
  python adapter.py --symbols US.AAPL,US.NVDA
  （--symbols 为兼容旧调用保留；本脚本已不用它筛选，RS 筛选在 --rebuild 按当前清单做。）

两个产物各自独立：一条失败不回滚其它，仅以退出码报告。
"""
import argparse
import json
import os
import sys
import urllib.request

_HERE = os.path.dirname(os.path.abspath(__file__))
# 只加父目录（l1-base），加完立刻交给 _boot_l1——路径规则仍只有一处。
sys.path.insert(0, os.path.dirname(_HERE))
import _boot_l1  # noqa: E402,F401  sys.path 只在这里设一次

import l1_out  # noqa: E402

BASE_URL = "https://xang1234.github.io/stock-screener/static-data/"


def _get_json(url):
    with urllib.request.urlopen(url, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _rating(v):
    """RS 分位 → 整数。算不出返回 None（不填 0）。"""
    if v is None:
        return None
    try:
        return int(round(float(v)))
    except (TypeError, ValueError):
        return None


def select_rows(rows, wanted):
    """从一片 chunk 里筛出 wanted 的票。没拿到 RS 的票不写入。

    两层输出（2026-12-19）：
    - 顶层 5 字段是历史投影，页面/板块层/测试都读它，保持兼容不删；
    - `full` 是对方该行的**全部原始字段**（125 列原样），供筛选器按任意字段过滤。
      字段以对方快照为准，不在我们这边维护第二份字段清单——对方加字段自动可用。
    """
    out = {}
    for row in rows:
        code = row.get("symbol")
        if not code:
            continue
        sym = str(code) if str(code).startswith("US.") else "US." + str(code)
        if sym not in wanted:
            continue
        rs = _rating(row.get("rs_rating"))
        if rs is None:
            continue
        out[sym] = {
            "rs": rs,
            "rs1m": _rating(row.get("rs_rating_1m")),
            "rs3m": _rating(row.get("rs_rating_3m")),
            "rs12m": _rating(row.get("rs_rating_12m")),
            "stage": row.get("stage"),
            "full": row,
        }
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="同步 stock-screener 外部快照")
    ap.add_argument("--symbols", required=True,
                    help="逗号串，如 US.AAPL,US.NVDA（清单 ∪ 持仓）")
    args = ap.parse_args(argv)

    # --symbols 为兼容旧调用保留；本脚本已不用它筛选（RS 投影在 --rebuild 时
    # 按当前清单做）。manifest 里只取 health/breadth，不碰 RS。

    try:
        manifest = _get_json(BASE_URL + "manifest.json")
    except Exception as exc:                       # noqa: BLE001
        print("!! manifest 拉取失败：%s" % exc, file=sys.stderr, flush=True)
        return 1

    data_root = manifest.get("data_root") or ""
    if data_root and not data_root.endswith("/"):
        data_root += "/"
    as_of = manifest.get("as_of_date")

    # 两个快照都在才跳（RS 不归本脚本管）。对方同日修正（as_of 不变、
    # data_root 变了）也会被跳过——health/breadth 是快照，要修正版就手工删。
    if (as_of and os.path.exists(l1_out.market_health_path(as_of))
            and os.path.exists(l1_out.breadth_path(as_of))):
        print("[skip] %s health/breadth 都已存在，不重拉" % as_of, flush=True)
        return 0

    root_url = BASE_URL + data_root

    failed = False

    # 1) 大盘健康
    try:
        home = _get_json(root_url + "markets/us/home.json")
        mh = home.get("market_health_exposure")
        if not mh:
            raise ValueError("home.json 里没有 market_health_exposure")
        date = mh.get("date") or as_of
        path = l1_out.put_market_health(date, mh)
        print("[mh] %s → %s" % (date, path), flush=True)
    except Exception as exc:                       # noqa: BLE001
        failed = True
        print("!! 大盘健康同步失败：%s" % exc, file=sys.stderr, flush=True)

    # 2) 大盘宽度：整个 payload 原样落盘（current + history_90d + chart/spy overlay）
    try:
        doc = _get_json(root_url + "markets/us/breadth.json")
        payload = doc.get("payload")
        if not payload or not payload.get("current"):
            raise ValueError("breadth.json 里没有 payload.current")
        date = payload["current"].get("date") or as_of
        path = l1_out.put_breadth(date, payload)
        print("[breadth] %s → %s" % (date, path), flush=True)
    except Exception as exc:                       # noqa: BLE001
        failed = True
        print("!! 大盘宽度同步失败：%s" % exc, file=sys.stderr, flush=True)

    # 3) RS 不再从这里拉（2026-12-19 收口）：RS 唯一来源是对方 release 的
    #    rs-history/，由 download_rs_history.py --days 下载、--rebuild 投影到 rs/。
    #    本脚本只同步 static-data 独有的 health/breadth，避免两个 RS 源分叉。

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
