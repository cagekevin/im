"""分组公平性核查：检查「我的 ETF 分组」这个横截面池是否公平、是否有偏。

用户 2026-11-25 定的职责：「AI 的职责就是维护这个分组公平公正」。

为什么需要这个：池内百分位只在池内有效，池子本身歪了，名次就全是假的。
这个脚本只**报告事实和偏差**，不做删改——删改是 L3/用户的判断。

检查项：
  1. 分组是否漏了大盘基准（SPY/QQQ/DIA/IWM）→ 没有基准，池内名次无从解读
  2. 分组是否只含 ETF、缺了同类对手（板块/期货）→ 池子覆盖不全
  3. 期货/ETN 混在池里 → 会污染排名（主连换月不连续、ETN 有到期日）
  4. 分组内是否有历史不足的标的 → 长周期算不出
  5. 分组内类型分布是否均衡
  6. 分组与本地 symbols.json 快照是否一致

用法：
  python check_group_fairness.py
退出码：0 = 无偏差；1 = 有偏差（打印清单）
"""
import sys
import os
import json
import collections

_HERE = os.path.dirname(os.path.abspath(__file__))
# review-system 是复盘线 L3：核查分组公平性（只报告偏差，不改）。
# L2 在 l2-processing/；OpenD 适配器的路径在下面 ROOT 定义后补。
_TL3 = os.path.abspath(os.path.join(_HERE, "..", "trading-system"))
sys.path.insert(0, _TL3)   # 交易线 L3：paths_l3（L3 的路径都在这）
sys.path.insert(0, os.path.abspath(os.path.join(_HERE, "..", "..", "l2-processing")))

import constants
import paths
import paths_review
import scan

ROOT = paths.ROOT
sys.path.insert(0, os.path.join(ROOT, "l1-base", "futu-opend"))
os.environ.setdefault("appdata", os.path.join(ROOT, "data", ".appdata"))

BENCHMARKS = set(constants.INDICES)
TYPES = paths_review.trading_symbol_types()


def pull_group(name="ETF"):
    import futu_common
    ctx = futu_common.connect()
    try:
        ret, d = ctx.get_user_security(name)
        if ret != 0:
            raise RuntimeError("get_user_security 失败: %s" % ret)
        return [(r["code"], r["name"]) for _, r in d.iterrows()]
    finally:
        ctx.close()


def load_types():
    if not os.path.exists(TYPES):
        return {}
    return json.load(open(TYPES, encoding="utf-8")).get("types", {})


def load_bar_counts():
    """每只票的 K 线根数。K 线读取的 owner 是 scan，这里不再自己解析文件。

    扫哪些票由**本线 L3** 决定（读自己的清单），不是 scan 替我们猜——
    scan 只回答"给我这个 symbol，我读出几根"。
    """
    cnt = collections.Counter()
    for sym in [s["code"] for s in json.load(open(WATCHLIST, encoding="utf-8"))["symbols"]
                if s.get("code")]:
        bars, gap = scan.load_bars(sym, "daily")
        if not gap:
            cnt[sym] = len(bars)
    return cnt


def main():
    members = pull_group("ETF")
    codes = [c for c, _ in members]
    types = load_types()
    counts = load_bar_counts()

    print("=" * 70)
    print("分组公平性核查 · 我的 ETF 分组")
    print("=" * 70)
    print("分组标的数: %d" % len(codes))

    issues = []

    # 1. 基准是否齐
    missing_bm = sorted(BENCHMARKS - set(codes))
    if missing_bm:
        issues.append("缺大盘基准: %s（没有基准，池内名次无法解读）" % ",".join(missing_bm))
    else:
        print("[OK] 大盘基准齐全: SPY/QQQ/DIA/IWM")

    # 2. 类型分布
    by_type = collections.Counter(types.get(c, {}).get("stock_type", "未知") for c in codes)
    print("类型分布: %s" % dict(by_type))
    if by_type.get("未知"):
        unknown = [c for c in codes if types.get(c, {}).get("stock_type", "未知") == "未知"]
        issues.append("类型未知 %d 个: %s（类型查不到，无法判断该不该进池）"
                      % (len(unknown), ",".join(unknown[:10])))

    # 3. 期货/ETN 混在池里
    futures = [c for c in codes if types.get(c, {}).get("stock_type") == "FUTURE"]
    if futures:
        print("[提示] 期货 %d 个（L2 横截面会自动排除，不影响排名）: %s"
              % (len(futures), ",".join(futures)))
    etn = [c for c, n in members if "ETN" in (n or "").upper()]
    if etn:
        issues.append("ETN %d 个混在池里: %s（ETN 是债务凭证、有到期日，与 ETF 性质不同，"
                      "排名可比性存疑——是否剔除请用户定）" % (len(etn), ",".join(etn)))

    # 4. 历史不足
    short = [(c, counts.get(c, 0)) for c in codes if 0 < counts.get(c, 0) < 251]
    no_data = [c for c in codes if counts.get(c, 0) == 0]
    if short:
        issues.append("历史不足 251 天 %d 个: %s（长周期算不出，不进池）"
                      % (len(short), ",".join("%s=%d天" % x for x in short)))
    if no_data:
        issues.append("无 K线数据 %d 个: %s" % (len(no_data), ",".join(no_data)))

    # 5. 覆盖度：板块/行业是否够
    plates = [c for c in codes if types.get(c, {}).get("stock_type") == "PLATE"]
    etfs = [c for c in codes if types.get(c, {}).get("stock_type") == "ETF"]
    print("ETF %d 个 | 板块指数 %d 个 | 期货 %d 个" % (len(etfs), len(plates), len(futures)))
    if len(etfs) < 20:
        issues.append("ETF 只有 %d 个，池子太窄，百分位区分度不足" % len(etfs))

    # 6. 与本地快照一致性
    snap_path = paths_review.trading_watchlist()
    if os.path.exists(snap_path):
        snap = {s["code"] for s in json.load(open(snap_path, encoding="utf-8"))["symbols"]}
        only_live = sorted(set(codes) - snap)
        only_snap = sorted(snap - set(codes))
        if only_live or only_snap:
            issues.append("本地快照 symbols.json 与实时分组不一致："
                          "实时多 %d 个 %s，快照多 %d 个 %s（快照该刷新）"
                          % (len(only_live), only_live[:5], len(only_snap), only_snap[:5]))

    print()
    if issues:
        print("发现 %d 个偏差：" % len(issues))
        for i, x in enumerate(issues, 1):
            print("  %d. %s" % (i, x))
        print()
        print("以上是事实，删改哪个由用户定。AI 不擅自增删分组。")
        return 1
    print("无偏差。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
