"""删除单只标的的原始 K 线与事实表。**清库，不做判断。**

用法（仓库根目录执行）：

  python3 governance/tools/purge_symbol.py US.ANT --dry-run   # 只列出要删什么
  python3 governance/tools/purge_symbol.py US.ANT             # 真删
  python3 governance/tools/purge_symbol.py US.ANT US.FOO      # 可一次删多只

只删两处，路径分别由 owner 提供，不在这里拼目录：

  l1-base/data/kline/{level}/US.XXX.json          ← l1_out.kline_path（直接删）
  L2 事实表                                         ← l2_out.facts_path（直接删平铺文件）

不动：清单成员、事件账本、持仓、快照。删完下次「抓数据 + 执行扫描」会重新生成。
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, "..", ".."))
_L2 = os.path.join(_ROOT, "l2-compute")
if _L2 not in sys.path:
    sys.path.insert(0, _L2)

import l2_out  # noqa: E402  导入时顺带设置 l1-base 的 sys.path
import l1_out  # noqa: E402


def _levels(detector):
    """当前有数据的周期。空目录不算周期，和 owner 的口径一致。"""
    return sorted(detector())


def targets(symbol):
    """L1 K 线文件 + 事实表里该票的平铺文件（只用于展示/干跑）。"""
    out = []
    for level in _levels(l1_out.levels):
        path = l1_out.kline_path(symbol, level)
        if os.path.exists(path):
            out.append(path)
    for level in _levels(l2_out.fact_levels):
        if symbol in l2_out.fact_symbols(level):
            out.append(l2_out.facts_path(level, symbol))
    return out


def valid(symbol):
    """只接受 US.XXX 形式的纯代码，禁止路径分隔符，防止删到目录外。"""
    return (symbol.startswith("US.")
            and "/" not in symbol
            and "\\" not in symbol
            and ".." not in symbol
            and symbol == symbol.strip())


def main(argv):
    dry_run = "--dry-run" in argv
    symbols = [a for a in argv if not a.startswith("--")]
    if not symbols:
        print("用法: python3 governance/tools/purge_symbol.py "
              "<US.XXX> [<US.XXX>...] [--dry-run]")
        return 2

    bad = [s for s in symbols if not valid(s)]
    if bad:
        print("非法代码（只接受 US.XXX）: %s" % ", ".join(bad))
        return 2

    removed = 0
    for symbol in symbols:
        l1_paths = []
        for level in _levels(l1_out.levels):
            path = l1_out.kline_path(symbol, level)
            if os.path.exists(path):
                l1_paths.append(path)
        if not l1_paths and symbol not in {
                s for lv in l2_out.fact_levels()
                for s in l2_out.fact_symbols(lv)}:
            print("%s: 没有可删的文件" % symbol)
            continue
        for path in l1_paths:
            print(("would remove " if dry_run else "remove ") + path)
            if not dry_run:
                os.remove(path)
                removed += 1
        fact_paths = [l2_out.facts_path(level, symbol)
                      for level in l2_out.fact_levels()
                      if symbol in l2_out.fact_symbols(level)]
        for path in fact_paths:
            print(("would remove " if dry_run else "remove ") + path)
            if not dry_run:
                os.remove(path)
                removed += 1

    if not dry_run:
        print("已删除 %d 个文件（K 线 + 事实表）" % removed)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
