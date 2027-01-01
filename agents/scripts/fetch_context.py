#!/usr/bin/env python3
"""背景数据抓数：一条命令把对方发布的背景数据全拉下来落盘。

两个脚本干两件事，职责不混：
  fetch_context.py = 抓数（联网、落盘 agents/data/context/，独立 Agent 私有原始数据，不判断、不汇总）
  background.py    = 分析（只读已落盘数据、出 agents/output/context/background.txt，不联网）

数据源：stock-screener static-data。入口 manifest.json → data_root（每天变，禁硬编码）。
拼路径：URL = static-data/ + data_root + <path>；不拼 data_root 会拿到空文件。
落盘：agents/data/context/（gitignore 忽略，不进 git）——原始数据与离线产物分开。

**不重复抓**：用 manifest 的 data_root 做版本键，状态记在 agents/data/context/_state.json。
同一版本、文件已存在 → 跳过；对方重发新版本（data_root 变）→ 重抓；中途失败的 → 下次只补缺的。
manifest 本身每次拉（几 KB，用来判版本），大的数据文件不重抓。

用法：
  python3 agents/scripts/fetch_context.py               # 一键全量对齐当前版本（已抓的跳过，日常只用这条）
  python3 agents/scripts/fetch_context.py --only cot    # 只拉 cot 一类（调试用，不推进版本账本）
  python3 agents/scripts/fetch_context.py --days 10     # 宽度贡献明细只拉最近 10 天
  python3 agents/scripts/fetch_context.py --force       # 强制重抓全部（无视跳过）

版本账本只由「无 --only 的全量跑」推进：对方发新版时，全量跑会把所有资产重抓到同一版本，
无需排查哪类落后。带 --only 时绝不推进 data_root，避免只抓一类却把账本标成新版、制造半同步。
"""
import argparse
import json
import os
import time
import urllib.request

import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import _boot_agents
sys.path.insert(0, os.path.join(_boot_agents.ROOT, "l1-base", "stock-screener"))
from screener_static import MANIFEST_URL, data_url
OUT = os.path.join(_boot_agents.DATA_DIR, "context")
STATE_PATH = os.path.join(OUT, "_state.json")

# 一级资产：本地名 → 相对 data_root 的 path
ASSETS = {
    "groups": "markets/us/groups.json",
    "rrg": "markets/us/groups_rrg.json",
    "groups_matrix": "markets/us/groups_matrix.json",
    "breadth_contrib": "markets/us/breadth/contributors/index.json",
    "scoreboard": "markets/us/scoreboard.json",
    "factor": "markets/us/factor_attribution.json",
    "options": "options/manifest.json",
    "cot": "cot/index.json",
}


def _fetch(url, retries=3):
    for i in range(retries):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return r.read()
        except Exception:
            if i == retries - 1:
                raise
            time.sleep(1 + i)


def _save(rel, raw):
    path = os.path.join(OUT, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(raw)
    return path


def _load_state():
    if not os.path.exists(STATE_PATH):
        return {}
    try:
        with open(STATE_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def main(argv=None):
    ap = argparse.ArgumentParser(description="背景数据抓数 → agents/data/context/")
    ap.add_argument("--only", help="只拉指定类，逗号分隔（groups,rrg,cot,...）")
    ap.add_argument("--days", type=int, default=20, help="宽度贡献明细拉最近 N 天（默认 20）")
    ap.add_argument("--force", action="store_true", help="强制重抓全部，无视跳过")
    args = ap.parse_args(argv)
    only = set(args.only.split(",")) if args.only else None

    gaps = []
    try:
        m = json.loads(_fetch(MANIFEST_URL))
    except Exception as e:
        print("manifest 拉不到，无法拼路径：", e)
        return 1
    _save("_manifest.json", json.dumps(m, ensure_ascii=False).encode("utf-8"))
    root = data_url(m)
    data_root = m["data_root"]
    print("data_root", data_root)

    state = _load_state()
    ver_changed = state.get("data_root") != data_root
    # 版本账本只由「无 --only 的全量跑」推进：对方发新版时，一键全量把所有资产重抓到同一版本。
    # --only 是调试用，绝不推进 data_root，避免只抓一类却把账本标成新版、制造半同步。
    if only is None and ver_changed:
        state = {"data_root": data_root, "files": {}}
        print("[状态] 版本变了，本版本全部重抓")
    files = state.setdefault("files", {})

    def want(name):
        return only is None or name in only

    def need(rel):
        """已抓过且文件还在 → 跳过；force 或版本变了 → 重抓。
        --only 遇到版本变化时，对本次要抓的 rel 强制重抓（拿到新版文件），
        但不推进 data_root：下次一键全量仍会因版本不同而把所有资产对齐。"""
        if args.force or ver_changed:
            return True
        return not (files.get(rel) and os.path.exists(os.path.join(OUT, rel)))

    def grab(rel, url, label):
        if not need(rel):
            print(f"[{label}] 跳过（已抓）")
            return None
        try:
            raw = _fetch(url)
            _save(rel, raw)
            files[rel] = True
            print(f"[{label}] saved {len(raw)}")
            return raw
        except Exception as e:
            gaps.append(f"{label}: {e}")
            print(f"[{label}] FAIL {e}")
            return None

    for name, path in ASSETS.items():
        if want(name):
            grab(name + ".json", root + path, name)

    # 二级：COT 逐品种（从 index 的 histories[].path）
    if want("cot"):
        try:
            idx = json.load(open(os.path.join(OUT, "cot.json"), encoding="utf-8"))
            for slug, meta in sorted(idx.get("histories", {}).items()):
                p = meta.get("path")
                if p:
                    grab(p, root + p, f"cot/{slug}")
        except Exception as e:
            gaps.append(f"cot index 读取失败: {e}")

    # 二级：宽度贡献逐日（从 index 的 dates[]）
    if want("breadth_contrib"):
        try:
            idx = json.load(open(os.path.join(OUT, "breadth_contrib.json"), encoding="utf-8"))
            for date in idx.get("dates", [])[:args.days]:
                p = f"markets/us/breadth/contributors/{date}.json"
                grab(f"breadth_contrib/{date}.json", root + p, f"breadth_contrib/{date}")
        except Exception as e:
            gaps.append(f"breadth_contrib index 读取失败: {e}")

    with open(STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)

    if gaps:
        print("\n缺口（如实留痕，不填 0）：")
        for g in gaps:
            print(" -", g)
    else:
        print("\n本次无失败（跳过的不算缺口）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
