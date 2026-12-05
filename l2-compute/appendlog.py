"""只追加日志的唯一原语：**锁 + fsync + 一次写多行**。

为什么单独抽出来（2026-12-05）：
交易线的 `writer.append`（写 events.jsonl）和 `notify.append`（写 messages.jsonl）
各自实现了一遍"拿锁 → 追加 → fsync"。两处逐字相同的代码，
改一处漏一处只是时间问题——而漏的那次会写出半行，账本就脏了。

**这里只管"怎么安全地追加"，不管"什么能追加"。**
幂等键、字段校验、tradeId 生成，都是各自业务的事，留在调用方。

谁在用：
  trading_system/ledger/writer.py   写 events.jsonl（唯一写入口）
  trading_system/notify.py          写 messages.jsonl
"""
import json
import os

import filelock


def append_lines(path, rows, fsync=True):
    """把 rows 逐行 JSON 追加到 path。**不加锁——锁归调用方。**

    为什么不在这里加锁（2026-12-05，真实死锁）：
    `notify.append` 的流程是"拿锁 → 读已有 → 去重 → 算 id → 写"，
    整个事务必须在同一把锁里。如果 append_lines 自己也加锁，
    就是同一把锁重入 → Windows 上自旋 30 秒后 LockTimeout。
    （第一版就是这样，测试立刻挂了 6 个。）

    锁是**事务边界**，属于调用方；这里只负责"把这几行安全地落盘"。
    要加锁就用 `with filelock.exclusive(path + ".lock"):` 包住整段事务。

    - 目录不存在就建（首次写不需要调用方先 mkdir）
    - `fsync=True`：断电也不丢。写账本必须开；写可重算的缓存可以关。

    返回写入行数。
    """
    if not rows:
        return 0
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        f.flush()
        if fsync:
            os.fsync(f.fileno())
    return len(rows)


def read_lines(path):
    """逐行读 JSON。坏行跳过但报出来（半行/损坏行不能静默）。

    返回 (rows, bad_count)。文件不存在返回 ([], 0)。
    """
    if not os.path.exists(path):
        return [], 0
    rows, bad = [], 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                bad += 1
    return rows, bad
