"""只追加日志的唯一原语：**锁 + fsync + 一次写多行**。

为什么单独抽出来：
交易线的 `writer.append`（写 events.jsonl）把“追加 + fsync”集中到这里，
业务代码不用各自写一遍落盘细节——漏掉 fsync 就会写出半行，账本就脏了。

**这里只管"怎么安全地追加"，不管"什么能追加"。**
幂等键、字段校验、tradeId 生成，都是各自业务的事，留在调用方。

谁在用：
  trading_system/ledger/writer.py   写 events.jsonl（唯一写入口）
"""
import json
import os


def append_lines(path, rows, fsync=True):
    """把 rows 逐行 JSON 追加到 path。**不加锁——锁归调用方。**

    锁是**事务边界**，属于调用方；这里只负责"把这几行安全地落盘"。
    调用方需要原子事务时用 `with filelock.exclusive(path + ".lock"):` 包住整段。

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
