#!/usr/bin/env python3
"""从对方仓库 release 下载历史 RS 快照（原样，不筛选、不转格式）。

数据源是 GitHub release `market-history-us-v1`：每个已发布交易日一个
`us-YYYY-MM-DD.json.gz`，解压后是对方原始快照（`as_of_date` / `columns` /
`rows`，全市场 10050 行、122 列，含 rs_rating 等）。这跟 `adapter.py`
从静态站点抓的「筛选后页面快照」是两回事，见 `agents/数据层守护者.md`。

用法（仓库任意目录可跑，python 是哪个都行）：

    python agents/scripts/download_rs_history.py             # 默认最近 30 个交易日
    python agents/scripts/download_rs_history.py --days 10   # 最近 10 个交易日
    python agents/scripts/download_rs_history.py --date 2026-12-14  # 指定单日

落盘 `l1-base/data/rs-history/YYYY-MM-DD.json`（与页面的 `rs/` 分开：
那边是 adapter.py 写的筛选 bySymbol，这边是原样全市场，路径只从
`l1_out.rs_history_path()` 取）。原样保存、同日重下直接覆盖。
对方 release 没有 `index.json` 之外的目录页，交易日清单由 release 的
assets 列表按文件名得出。
"""
import argparse
import gzip
import json
import os
import sys
import urllib.request

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, "..", ".."))
_L1 = os.path.join(_ROOT, "l1-base")
if _L1 not in sys.path:
    sys.path.insert(0, _L1)
import l1_out  # noqa: E402  L1 总输出口（只有它拼 l1-base/data/ 下的路径）

API = ("https://api.github.com/repos/xang1234/stock-screener/releases/"
       "tags/market-history-us-v1")
DOWNLOAD = ("https://github.com/xang1234/stock-screener/releases/download/"
            "market-history-us-v1/")
PREFIX = "us-"
SUFFIX = ".json.gz"
NAME_LEN = len("us-2026-12-14.json.gz")
HEADERS = {"User-Agent": "im-rs-history"}


def _get(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read()


def _assets():
    """release 里全部交易日快照：[(date, download_url)]，按日期升序。"""
    rel = json.loads(_get(API))
    out = []
    for a in rel.get("assets") or []:
        name = a.get("name") or ""
        if name.startswith(PREFIX) and name.endswith(SUFFIX) and len(name) == NAME_LEN:
            date = name[len(PREFIX):-len(SUFFIX)]
            out.append((date, a["browser_download_url"]))
    out.sort()
    return out


def _download_one(date, url):
    raw = gzip.decompress(_get(url))
    path = l1_out.rs_history_path(date)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(raw)
    return path, len(raw)


def main(argv=None):
    ap = argparse.ArgumentParser(description="下载对方仓库历史 RS 快照")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--date", help="下载指定交易日 YYYY-MM-DD")
    g.add_argument("--days", type=int, default=30, help="最近 N 个交易日，默认 30")
    args = ap.parse_args(argv)

    assets = _assets()
    if not assets:
        print("!! release 里没有交易日快照", file=sys.stderr)
        return 1

    if args.date:
        pick = [(d, u) for d, u in assets if d == args.date]
        if not pick:
            print("!! 没有 %s，可用范围 %s ~ %s"
                  % (args.date, assets[0][0], assets[-1][0]), file=sys.stderr)
            return 1
    else:
        if args.days < 1:
            print("!! --days 必须 >= 1", file=sys.stderr)
            return 1
        pick = assets[-args.days:]

    for date, url in pick:
        path, size = _download_one(date, url)
        print("[rs] %s  %d bytes  →  %s" % (date, size, path), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
