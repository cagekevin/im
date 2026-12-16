"""外部数据适配器：stock-screener 盘后快照 → L1 落盘。只搬运，不判断。

数据源（2026-12-10 实测）：
  https://xang1234.github.io/stock-screener/static-data/manifest.json
    → data_root（形如 g/20261210T110812Z-50f5f4a1/）
    → <data_root>markets/us/home.json          大盘健康
    → <data_root>markets/us/breadth.json       大盘宽度（4%涨跌/比率/站上均线…自带历史）
    → <data_root>markets/us/scan/chunks/chunk-0001..0011.json  全市场 RS

产物由 `l1_out.put_market_health / put_breadth / put_rs` 写，路径不在本文件拼。
manifest 的 as_of 那天三个快照都已落盘 → 直接跳过，一个 chunk 都不拉；
否则照常拉、同日覆盖（可重算的外部快照，不做原子写、不做内容指纹）。

用法：
  python adapter.py --symbols US.AAPL,US.NVDA   # 清单 ∪ 持仓，逗号串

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

BASE_URL = "https://xang1234.github.io/stock-screener/static-data/"
# 实测 11 片（1000 × 10 + 50）。片数由对方发布约定决定，不在这里猜。
CHUNK_COUNT = 11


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
    """从一片 chunk 里筛出 wanted 的票。没拿到 RS 的票不写入。"""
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
        }
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="同步 stock-screener 外部快照")
    ap.add_argument("--symbols", required=True,
                    help="逗号串，如 US.AAPL,US.NVDA（清单 ∪ 持仓）")
    args = ap.parse_args(argv)

    wanted = {s.strip() for s in args.symbols.split(",") if s.strip()}

    try:
        manifest = _get_json(BASE_URL + "manifest.json")
    except Exception as exc:                       # noqa: BLE001
        print("!! manifest 拉取失败：%s" % exc, file=sys.stderr, flush=True)
        return 1

    data_root = manifest.get("data_root") or ""
    if data_root and not data_root.endswith("/"):
        data_root += "/"
    as_of = manifest.get("as_of_date")

    # manifest 一个请求就能判断。三个都在才跳：只存在一部分时照常全拉，
    # 不让半截状态被当成完成。对方同日修正内容（as_of 不变、data_root 变了）
    # 也会被跳过——这是"日期相同就不拉"的取舍，要修正版就手工删那天的三个 json。
    if (as_of and os.path.exists(l1_out.market_health_path(as_of))
            and os.path.exists(l1_out.breadth_path(as_of))
            and os.path.exists(l1_out.rs_path(as_of))):
        print("[skip] %s 三个快照都已存在，不重拉" % as_of, flush=True)
        return 0

    us = (manifest.get("markets") or {}).get("US") or {}
    universe = us.get("rs_universe_size")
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

    # 3) 全市场 RS（顺序取片，只留清单 ∪ 持仓）
    try:
        if universe is None:
            raise ValueError("manifest 缺 markets.US.rs_universe_size")
        by_symbol = {}
        rs_date = as_of
        for i in range(1, CHUNK_COUNT + 1):
            doc = _get_json(root_url + "markets/us/scan/chunks/chunk-%04d.json" % i)
            if i == 1:
                rs_date = doc.get("rs_as_of_date") or as_of
            got = select_rows(doc.get("rows") or [], wanted)
            by_symbol.update(got)
            print("[ %d/%d] chunk-%04d 命中 %d"
                  % (i, CHUNK_COUNT, i, len(got)), flush=True)
        path = l1_out.put_rs(rs_date, {
            "date": rs_date,
            "universe": universe,
            "bySymbol": by_symbol,
        })
        print("[rs] %s · %d 只 → %s" % (rs_date, len(by_symbol), path), flush=True)
    except Exception as exc:                       # noqa: BLE001
        failed = True
        print("!! RS 同步失败：%s" % exc, file=sys.stderr, flush=True)

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
