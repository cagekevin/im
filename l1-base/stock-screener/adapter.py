"""外部数据适配器：stock-screener 盘后快照 → L1 落盘。只搬运，不判断。

本脚本**只同步 static-data 独有的三个产物**（2026-12-19 收口）：
  https://xang1234.github.io/stock-screener/static-data/manifest.json
    → data_root（形如 g/20261210T110812Z-50f5f4a1/）
    → <data_root>markets/us/home.json          大盘健康 + 财报日历（earnings_calendar）
    → <data_root>markets/us/breadth.json       大盘宽度（4%涨跌/比率/站上均线…自带历史）

**RS 不再从这里拉**：RS 唯一来源是对方 release `market-history-us-v1`，
由同目录的 `download_rs_history.py --days` 下载原始到 rs-history/、
`--rebuild` 投影到 rs/。本脚本若也拉 chunks 里的 RS，会和 release 形成两个
源、两个"最新日期"的分叉。

RS 投影由同目录的 rs_projection.py 提供，下载与重投影由 download_rs_history.py 负责。

用法：
  python adapter.py
  （--symbols 为兼容旧调用保留；本脚本已不用它筛选，RS 筛选在 --rebuild 按当前清单做。）

三个产物各自独立：一条失败不回滚其它，仅以退出码报告。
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

from screener_static import MANIFEST_URL, data_url


def _get_json(url):
    with urllib.request.urlopen(url, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main(argv=None):
    ap = argparse.ArgumentParser(description="同步 stock-screener 外部快照")
    ap.add_argument("--symbols", default="",
                    help="逗号串，如 US.AAPL,US.NVDA（清单 ∪ 持仓）")
    args = ap.parse_args(argv)

    # --symbols 为兼容旧调用保留；本脚本已不用它筛选（RS 投影在 --rebuild 时
    # 按当前清单做）。manifest 里只取 health/breadth，不碰 RS。

    try:
        manifest = _get_json(MANIFEST_URL)
    except Exception as exc:                       # noqa: BLE001
        print("!! manifest 拉取失败：%s" % exc, file=sys.stderr, flush=True)
        return 1

    as_of = manifest.get("as_of_date")

    # 三个快照都在才跳（RS 不归本脚本管）。对方同日修正（as_of 不变、
    # data_root 变了）也会被跳过——health/breadth/earnings 是快照，要修正版就手工删。
    if (as_of and os.path.exists(l1_out.market_health_path(as_of))
            and os.path.exists(l1_out.breadth_path(as_of))
            and os.path.exists(l1_out.earnings_calendar_path(as_of))):
        print("[skip] %s health/breadth/earnings 都已存在，不重拉" % as_of, flush=True)
        return 0

    root_url = data_url(manifest)

    failed = False

    home = None
    try:
        home = _get_json(root_url + "markets/us/home.json")
    except Exception as exc:                       # noqa: BLE001
        failed = True
        print("!! home.json 拉取失败：%s" % exc, file=sys.stderr, flush=True)

    if home is not None:
        # 1) 大盘健康
        try:
            mh = home.get("market_health_exposure")
            if not mh:
                raise ValueError("home.json 里没有 market_health_exposure")
            date = mh.get("date") or as_of
            path = l1_out.put_market_health(date, mh)
            print("[mh] %s → %s" % (date, path), flush=True)
        except Exception as exc:                   # noqa: BLE001
            failed = True
            print("!! 大盘健康同步失败：%s" % exc, file=sys.stderr, flush=True)

        # 2) 财报日历：home.json 里烤好的未来两个工作周（每交易日最多 20 条）
        try:
            ec = home.get("earnings_calendar")
            if ec is None:
                ec = {"weeks": []}
            if not isinstance(ec, dict) or not isinstance(ec.get("weeks"), list):
                raise ValueError("home.json 的 earnings_calendar 形状不正确")
            date = home.get("as_of_date") or as_of
            if not date:
                raise ValueError("home.json 缺少 as_of_date，财报日历无法按日归档")
            path = l1_out.put_earnings_calendar(date, {"weeks": ec["weeks"]})
            print("[earnings] %s → %s" % (date, path), flush=True)
        except Exception as exc:                   # noqa: BLE001
            failed = True
            print("!! 财报日历同步失败：%s" % exc, file=sys.stderr, flush=True)

    # 3) 大盘宽度：整个 payload 原样落盘（current + history_90d + chart/spy overlay）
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

    # 4) RS 不再从这里拉（2026-12-19 收口）：RS 唯一来源是对方 release 的
    #    rs-history/，由 download_rs_history.py --days 下载、--rebuild 投影到 rs/。
    #    本脚本只同步 static-data 独有的 health/breadth/earnings，避免两个 RS 源分叉。

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
