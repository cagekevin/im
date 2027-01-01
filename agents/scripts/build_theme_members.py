#!/usr/bin/env python3
"""从主题文件生成 ticker→(大类/tag/micro) 静态映射 agents/config/theme_members.json。

用户给的真实业务分组（4 层：6 大类 → 283 tag → 891 micro → 3297 公司），
一次生成进 git。background.py 读它，把宽度明细里的股票直接挂到主题上算集体行为，
绕开不准的 IBD 官方行业分类。主题文件更新时重跑本脚本。

用法：
  python3 agents/scripts/build_theme_members.py \
      --index /path/themes-index.json
"""
import argparse
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "agents", "config", "theme_members.json")
import _boot_agents  # noqa: E402,F401  设置 L2/common 路径
import atomic_json  # noqa: E402  JSON 原子写唯一实现


def main(argv=None):
    ap = argparse.ArgumentParser(description="生成 ticker→主题三层静态映射")
    ap.add_argument("--index", required=True, help="themes-index.json 源文件路径")
    args = ap.parse_args(argv)

    with open(args.index, encoding="utf-8") as fh:
        idx = json.load(fh)
    micro2tag = {m["id"]: m["tag"] for m in idx["micros"]}
    micro_name = {m["id"]: m["name"] for m in idx["micros"]}
    tag2info = {t["id"]: (t["name"], t["category"]) for t in idx["tags"]}
    cat2name = {c["id"]: c["name"] for c in idx["categories"]}

    members = {}
    for c in idx["companies"]:
        ticker = c["ticker"]
        micros = []
        for mid, w in (c.get("micros") or {}).items():
            tid = micro2tag.get(mid)
            if not tid or tid not in tag2info:
                continue
            tag_name, cat_id = tag2info[tid]
            micros.append({
                "id": mid,
                "name": micro_name.get(mid, mid),
                "tag": tag_name,
                "category": cat2name.get(cat_id, cat_id),
                "weight": round(w, 4),
            })
        if micros:
            members[ticker] = micros

    doc = {
        "_说明": "ticker→主题三层(大类/tag/micro)静态映射。background.py 用它把宽度明细股票挂到真实业务分组算集体行为，绕开 IBD 官方分类。只改显示/映射不改计算，主题文件更新时跑 build_theme_members.py 重建。",
        "_source": {
            "index": os.path.relpath(os.path.abspath(args.index), ROOT),
            "asof": idx.get("asof"),
            "levels": "6 大类 → 283 tag → 891 micro → 3297 公司；micro 是最细业务粒度（如挖矿 vs 持币）",
            "method": "ticker→micros{}→micro.tag→tag.category；weight=该业务线在公司内占比",
        },
        "members": members,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    atomic_json.write_json(OUT, doc, indent=2)
    ntag = len({m["tag"] for v in members.values() for m in v})
    ncat = len({m["category"] for v in members.values() for m in v})
    nmicro = len({m["id"] for v in members.values() for m in v})
    print(f"写入 {OUT}：{len(members)} 股票，{ncat} 大类 / {ntag} tag / {nmicro} micro，asof={idx.get('asof')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
