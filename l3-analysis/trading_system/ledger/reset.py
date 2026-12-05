"""清空交易账本，回到干净起点。

为什么需要脚本（而不是 rm）：
手工删最容易漏三样——锁文件、messages.jsonl、snapshots/。
删一半的账本比不删更难查：页面会显示"有快照但没账本"，而你不知道该信哪个。

**删什么（判断产物，规则错了它们就错了）**
- `state/events.jsonl`      账本本身
- `state/messages.jsonl`    通知（内容来自账本）
- `snapshots/*.html`        快照（历史日永不覆盖，所以重来必须手工删）

**不删什么（数据产物，规则错了它们也不错）**
- `output/trading/YYYY-MM/facts-*.jsonl`  Fact 是纯算术，不含判断
- `l1-base/data/kline/**`         L1 原始 K 线
- `state/shadow.json`             影子进度，要不要重置由人定

删完 events.jsonl 会重建为空文件——很多地方靠"文件存在"判断，
缺文件比空文件更容易走到意外分支。
"""
import os
import sys

# 直接运行本文件时 sys.path[0] 是 ledger/，找不到上级的 _boot_trading。
# 只加这一行（父目录），加完立刻交给 _boot_trading——路径规则仍只有一处。
# 和 server/read_model.py 同样的写法：**每个可执行入口都要能自己启动**，
# 否则"这个脚本要能跑"就变成"你得知道从哪跑"。
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _boot_trading  # noqa: E402,F401  sys.path 只在这里设一次

import l2_in
import writer
import l2_out
import paths_l3 as paths


def targets():
    """要删的文件清单（不删目录本身）。"""
    out = []
    for p in (paths.events_path(), paths.messages_path()):
        out.append(p)
        out.append(p + ".lock")
    d = paths.snapshots_dir()
    if os.path.isdir(d):
        for name in sorted(os.listdir(d)):
            if name.endswith(".html"):
                out.append(os.path.join(d, name))
    return out


def main():
    force = "--yes" in sys.argv
    files = targets()

    print("将删除（判断产物）：")
    total = 0
    for p in files:
        if os.path.exists(p):
            size = os.path.getsize(p)
            total += size
            print("  %-52s %8d B" % (paths.rel(p), size))
    if not total:
        print("  （已经是干净的）")

    print("\n保留（数据产物）：")
    # 路径从各自的 owner 取，不在这里硬编码——L3 不该知道 L2 的目录长什么样。
    # L1 的路径也不直接问：L3 只看得见 L2，L1 是 L2 的事。
    print("  %-40s Fact 是算术，不含判断"
          % l2_out.rel(l2_out.facts_path("daily", "US.XXX")).rsplit("/", 1)[0] + "/")
    print("  %-40s L1 原始 K 线（不归本脚本管）"
          % l2_in.kline_path("US.XXX", "daily").rsplit("/", 2)[0] + "/**")

    if not force:
        print("\n这是破坏性操作。确认要删就加 --yes：")
        print("  python3 reset.py --yes")
        return 1

    for p in files:
        if os.path.exists(p):
            os.remove(p)

    # events.jsonl 必须是空文件而不是不存在。
    # 走 writer 的 truncate()，不在外面裸 open——账本文件只有一个 owner，
    # 连"清空"这个动作也该由它提供，否则锁和格式的约定就散了。
    writer.truncate()
    print("\n已重置：events.jsonl 清空（0 字节），messages / snapshots 已删")
    print("下一步：python3 l3-analysis/trading_system/executor.py        # 先 dry-run 看一轮")
    return 0


if __name__ == "__main__":
    sys.exit(main())
