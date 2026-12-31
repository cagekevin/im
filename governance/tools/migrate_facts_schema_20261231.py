"""一次性离线迁移：事实表按当前 schema 从已收盘源 Bar 整表重算（2026-12-31）。

**仅治理工具**：运行时、服务、定时任务禁止 import 或调用。它绕过 `append_facts`
的“只追加”约束，走的是整个 facts 目录的离线替换；只用于 PLAN-41 收口后发现
旧平铺事实表缺启用中的可选指标、行数/周线仍按旧规则落盘的那批数据。

用法（仓库根目录执行）：

  python governance/tools/migrate_facts_schema_20261231.py           # 预检：重算+校验到临时目录，不替换
  python governance/tools/migrate_facts_schema_20261231.py --apply   # 预检通过后备份旧 facts 并替换

前提：
  - 先停止服务/定时任务，确保没有 `scan.fill()` 正在写 facts。
  - `l1-base/data/kline/` 已落盘（脚本不联网、不抓数）。
  - 在要迁移的那台机器的仓库根目录执行；只迁移该机器现有 facts 里的周期和票。

做的事：
  1. 对现有 facts 的每个周期×每只票调用 `scan.scan_history()`（只用已收盘源 Bar）。
  2. 通过唯一公开写入口 `l2_out.append_facts()` 写到临时目录。
  3. 用 `l2_out.facts_state()` 校验每只票 schema 完整、行数一致、asOf 有序不重复。
  4. 全量通过后：原 facts 目录改名为 `facts.bak-<UTC时间>`，临时目录改名为 `facts`；
     同时把派生的 `chanlun-screen` 快照改名为 `chanlun-screen.bak-<UTC时间>`（下次构建重建）。
  5. 任何失败：原 facts 原样不动；临时目录清掉；已替换但复验失败则自动回滚。
"""
import argparse
import os
import shutil
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, "..", ".."))
_L2 = os.path.join(_ROOT, "l2-compute")
if _L2 not in sys.path:
    sys.path.insert(0, _L2)

import l2_out  # noqa: E402
import scan  # noqa: E402


def _stamp():
    return time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())


def _unique_path(path):
    if not os.path.exists(path):
        return path
    n = 1
    while os.path.exists("%s-%d" % (path, n)):
        n += 1
    return "%s-%d" % (path, n)


def _levels_and_symbols():
    if not os.path.isdir(l2_out.FACTS_ROOT):
        raise SystemExit("事实表目录不存在: %s" % l2_out.FACTS_ROOT)
    levels = {}
    for lv in sorted(l2_out.fact_levels()):
        syms = sorted(l2_out.fact_symbols(lv))
        if syms:
            levels[lv] = syms
    if not levels:
        raise SystemExit("事实表目录里没有 .jsonl 文件: %s" % l2_out.FACTS_ROOT)
    return levels


def _old_gap_count(levels):
    bad = 0
    for lv, syms in levels.items():
        for sym in syms:
            _latest, missing, _count = l2_out.facts_state(lv, sym)
            if missing:
                bad += 1
    return bad


def _stage(real_root, levels, staging):
    """重算并写到 staging，全部校验通过才返回统计；不碰 real_root。"""
    os.makedirs(staging)
    old_root = l2_out.FACTS_ROOT
    l2_out.FACTS_ROOT = staging
    files = rows_total = 0
    errors = []
    try:
        for lv, syms in levels.items():
            for sym in syms:
                try:
                    facts, gap = scan.scan_history(sym, lv)
                    if gap:
                        errors.append("%s/%s: scan_history gap=%s" % (lv, sym, gap))
                        continue
                    if not facts:
                        errors.append("%s/%s: scan_history 返回空" % (lv, sym))
                        continue
                    l2_out.append_facts(facts)
                    _latest, missing, count = l2_out.facts_state(lv, sym)
                    if missing:
                        errors.append("%s/%s: schema 仍缺 %s"
                                      % (lv, sym, ",".join(sorted(missing)[:5])))
                        continue
                    if count != len(facts):
                        errors.append("%s/%s: 行数 %d != %d"
                                      % (lv, sym, count, len(facts)))
                        continue
                    out_rows = l2_out.read_fact_rows(lv, sym)
                    asofs = [r.get("asOf") for r in out_rows]
                    if asofs != sorted(asofs) or len(set(asofs)) != len(asofs):
                        errors.append("%s/%s: asOf 乱序或重复" % (lv, sym))
                        continue
                    files += 1
                    rows_total += count
                except Exception as e:  # 收集后统一报，失败不替换事实表
                    errors.append("%s/%s: %s" % (lv, sym, e))
    finally:
        l2_out.FACTS_ROOT = old_root
    if errors:
        raise RuntimeError("预检失败（%d 只）：\n%s"
                           % (len(errors), "\n".join(errors[:20])))
    return files, rows_total


def _verify_root(root, levels):
    old_root = l2_out.FACTS_ROOT
    l2_out.FACTS_ROOT = root
    errors = []
    try:
        for lv, syms in levels.items():
            for sym in syms:
                _latest, missing, count = l2_out.facts_state(lv, sym)
                if missing:
                    errors.append("%s/%s: 缺 %s"
                                  % (lv, sym, ",".join(sorted(missing)[:5])))
                if count <= 0:
                    errors.append("%s/%s: 0 行" % (lv, sym))
    finally:
        l2_out.FACTS_ROOT = old_root
    if errors:
        raise RuntimeError("复验失败（%d 只）：\n%s"
                           % (len(errors), "\n".join(errors[:20])))


def _swap(real_root, staging, backup):
    os.replace(real_root, backup)
    try:
        os.replace(staging, real_root)
    except Exception:
        os.replace(backup, real_root)
        raise


def _invalidate_derived(parent, stamp):
    """缠论快照是 facts 的派生缓存；迁移后旧快照失效，改名留档，等构建重建。"""
    src = os.path.join(parent, "chanlun-screen")
    if not os.path.isdir(src):
        return None
    dst = _unique_path(os.path.join(parent, "chanlun-screen.bak-%s" % stamp))
    os.replace(src, dst)
    return dst


def main(argv=None):
    parser = argparse.ArgumentParser(description="一次性离线迁移平铺事实表")
    parser.add_argument("--apply", action="store_true",
                        help="预检通过后备份旧 facts 并原子替换（默认只预检）")
    args = parser.parse_args(argv)

    levels = _levels_and_symbols()
    real_root = os.path.normpath(l2_out.FACTS_ROOT)
    parent = os.path.dirname(real_root)
    stamp = _stamp()
    staging = _unique_path(os.path.join(parent, "facts.migrate-%s" % stamp))
    backup = _unique_path(os.path.join(parent, "facts.bak-%s" % stamp))

    n_syms = sum(len(v) for v in levels.values())
    old_bad = _old_gap_count(levels)
    print("事实目录: %s" % real_root)
    print("周期: %s；票数: %d；迁移前 schema 缺口: %d 只"
          % (", ".join(levels), n_syms, old_bad))

    try:
        files, rows_total = _stage(real_root, levels, staging)
        _verify_root(staging, levels)
        print("预检通过: %d 只 / %d 行（临时目录: %s）" % (files, rows_total, staging))
    except Exception as e:
        shutil.rmtree(staging, ignore_errors=True)
        print(str(e))
        return 1

    if not args.apply:
        shutil.rmtree(staging, ignore_errors=True)
        print("未替换事实表（未加 --apply）。")
        return 0

    try:
        _swap(real_root, staging, backup)
    except Exception as e:
        shutil.rmtree(staging, ignore_errors=True)
        print("替换失败，事实表未变: %s" % e)
        return 1

    try:
        _verify_root(real_root, levels)
    except Exception as e:
        # 复验失败：把新目录挪走，恢复备份
        failed = _unique_path(os.path.join(parent, "facts.failed-%s" % stamp))
        os.replace(real_root, failed)
        os.replace(backup, real_root)
        print("复验失败，已回滚到原事实表（新目录留在 %s）: %s" % (failed, e))
        return 1

    cache_backup = None
    try:
        cache_backup = _invalidate_derived(parent, stamp)
    except Exception as e:
        print("警告：旧缠论快照改名失败（不影响事实表迁移）: %s" % e)
    print("迁移完成: %d 周期 / %d 只 / %d 行" % (len(levels), files, rows_total))
    print("旧事实表备份: %s" % backup)
    if cache_backup:
        print("旧缠论快照备份: %s（下次构建会重建）" % cache_backup)
    return 0


if __name__ == "__main__":
    sys.exit(main())
