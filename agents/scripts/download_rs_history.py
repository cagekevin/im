#!/usr/bin/env python3
"""从对方仓库 release 下载历史 RS 原始快照，并按当前清单本地投影成 rs/。

数据源是 GitHub release `market-history-us-v1`：每个已发布交易日一个
`us-YYYY-MM-DD.json.gz`，解压后是对方原始快照（`as_of_date` / `columns` /
`rows`，全市场 10050 行、122 列，含 rs_rating 等）。

两层落盘（职责分开）：
- `l1-base/data/rs-history/YYYY-MM-DD.json`：原始全市场快照，本地常驻
  （约 20MB/天解压后；gitignore），是投影的唯一原料；
- `l1-base/data/rs/YYYY-MM-DD.json`：按当前清单成员筛选投影的
  `{date, universe, bySymbol}`（与 adapter.py 每日写的是同格式同路径），
  由 `--rebuild` 零流量从本地 rs-history/ 重生成。

用法（仓库任意目录可跑，python 是哪个都行）：

    python agents/scripts/download_rs_history.py             # 默认下载最近 30 天原始快照
    python agents/scripts/download_rs_history.py --days 10   # 最近 10 个交易日
    python agents/scripts/download_rs_history.py --date 2026-12-14  # 指定单日
    python agents/scripts/download_rs_history.py --rebuild   # 不联网：本地 rs-history/ 按当前清单重投影 rs/

清单加了新票、或覆盖自检（sector_action 第 0 节）报缺时：先 `--rebuild`
（0 流量）；本地 rs-history/ 没有那几天原始时，再用 `--days N` 下载原始
（一次性），然后 `--rebuild`。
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
_SCREENER = os.path.join(_L1, "stock-screener")
for _p in (_HERE, _L1, _SCREENER):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import adapter        # noqa: E402  复用 select_rows：RS 投影口径唯一
import l1_out         # noqa: E402  L1 总输出口（只有它拼 l1-base/data/ 下的路径）
import sector_action  # noqa: E402  复用清单成员口径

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


def _wanted():
    """清单全部成员（与 sector_action.py 同口径）。"""
    cfg = sector_action.watchlist()
    out = set()
    for g in sector_action.concepts(cfg):
        out.update(sector_action.members_of(cfg, g))
    return out


def _assets():
    """release 里全部交易日快照：[(date, download_url, meta)]，按日期升序。

    meta 记录对方资产的 size+updated_at，用于本地检测修正版（同日重发）。
    """
    rel = json.loads(_get(API))
    out = []
    for a in rel.get("assets") or []:
        name = a.get("name") or ""
        if name.startswith(PREFIX) and name.endswith(SUFFIX) and len(name) == NAME_LEN:
            date = name[len(PREFIX):-len(SUFFIX)]
            meta = {"name": name, "size": a.get("size"),
                    "updated_at": a.get("updated_at")}
            out.append((date, a["browser_download_url"], meta))
    out.sort()
    return out


def _meta_path(path):
    """数据文件旁的元数据文件（同名 .meta.json）。"""
    return path + ".meta.json"


def _read_meta(path):
    mp = _meta_path(path)
    if not os.path.exists(mp):
        return None
    try:
        with open(mp, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return None


def _download_one(date, url, meta):
    """原样解压落 rs-history/（不筛选、不转格式）。

    已存在且 meta 匹配 → 静默跳过；meta 变化 → 修正版，重下覆盖；
    旧文件无 meta → 提示但跳过（不自动重下 32 份历史）。
    """
    path = l1_out.rs_history_path(date)
    if os.path.exists(path):
        old = _read_meta(path)
        if old is None:
            return path, None, "unknown"     # 旧文件，版本未知
        if old.get("size") == meta.get("size") and old.get("updated_at") == meta.get("updated_at"):
            return path, None, "skip"        # 一致，跳过
        # 修正版：重下覆盖
        raw = gzip.decompress(_get(url))
        with open(path, "wb") as f:
            f.write(raw)
        with open(_meta_path(path), "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False)
        return path, len(raw), "revised"
    raw = gzip.decompress(_get(url))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(raw)
    with open(_meta_path(path), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False)
    return path, len(raw), "new"


def _to_projected(doc, date, wanted):
    """原始快照 → `{date, universe, bySymbol}`（与 adapter.py 同格式）。"""
    cols = doc.get("columns") or []
    rows = doc.get("rows") or []
    dict_rows = [dict(zip(cols, r)) for r in rows]
    # universe 从原样的 rs_universe_size 列取（每行同值，取首行）；
    # 没有该列就留 None，不填 0——报告头的异常日检测依赖真实值。
    universe = None
    if "rs_universe_size" in cols and rows:
        universe = rows[0][cols.index("rs_universe_size")]
    return {
        "date": doc.get("as_of_date") or date,
        "universe": universe,
        "bySymbol": adapter.select_rows(dict_rows, wanted),
    }


def rebuild_from_local():
    """不联网：本地 rs-history/ 原始快照按当前清单重投影到 rs/。"""
    d = l1_out.rs_history_dir()
    if not os.path.isdir(d):
        print("!! 没有 %s，先跑一次 --days 30 下载原始快照" % d, file=sys.stderr)
        return 1
    wanted = _wanted()
    n = 0
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".json") or fn.startswith("_") or fn.endswith(".meta.json"):
            continue
        try:
            with open(os.path.join(d, fn), encoding="utf-8") as f:
                doc = json.load(f)
        except (OSError, json.JSONDecodeError) as exc:
            print("!! 跳过 %s: %s" % (fn, exc), file=sys.stderr)
            continue
        obj = _to_projected(doc, fn[:-5], wanted)
        path = l1_out.put_rs(obj["date"], obj)
        print("[rebuild] %s  %d 只  →  %s"
              % (obj["date"], len(obj["bySymbol"]), path), flush=True)
        n += 1
    if n == 0:
        print("!! rs-history/ 里没有可投影的原始快照", file=sys.stderr)
        return 1
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="下载对方仓库历史 RS 快照 / 本地重投影")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--date", help="下载指定交易日 YYYY-MM-DD")
    g.add_argument("--days", type=int, default=30, help="最近 N 个交易日，默认 30")
    g.add_argument("--rebuild", action="store_true",
                   help="不联网：用本地 rs-history/ 原始快照按当前清单重投影 rs/")
    args = ap.parse_args(argv)

    if args.rebuild:
        return rebuild_from_local()

    assets = _assets()
    if not assets:
        print("!! release 里没有交易日快照", file=sys.stderr)
        return 1

    if args.date:
        pick = [(d, u, m) for d, u, m in assets if d == args.date]
        if not pick:
            print("!! 没有 %s，可用范围 %s ~ %s"
                  % (args.date, assets[0][0], assets[-1][0]), file=sys.stderr)
            return 1
    else:
        if args.days < 1:
            print("!! --days 必须 >= 1", file=sys.stderr)
            return 1
        pick = assets[-args.days:]

    for date, url, meta in pick:
        path, size, state = _download_one(date, url, meta)
        if state == "skip":
            continue
        if state == "unknown":
            print("[unknown] %s 旧文件无版本记录，未自动重下；"
                  "如怀疑是修正版，删 %s 后重跑" % (date, path), flush=True)
        elif state == "revised":
            print("[修正版] %s 对方已更新，重下覆盖 → %s" % (date, path), flush=True)
        else:
            print("[rs-history] %s  %d bytes  →  %s" % (date, size, path), flush=True)
    print("→ 原始快照已落 rs-history/；要更新 rs/ 投影请跑 "
          "python agents/scripts/download_rs_history.py --rebuild（0 流量）",
          flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
