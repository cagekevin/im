"""原子写 JSON。**唯一的一份实现**，别处不许再写 tmp + replace。

为什么抽出来（2026-12-06）：
仓库里原本有两份，各写各的：

  - `scheduler.set_enabled`：锁 + tmp + fsync + replace   ← 完整
  - `server/app.py::_save_watchlist`：tmp + replace        ← 缺锁、缺 fsync

再加设置页就是三份。同一件事三份实现 = 改一处漏一处，
而漏掉的那份不报错，只是偶尔写坏一个文件。

口径（三条）：

1. **先写 .tmp，fsync，再 `os.replace`。** 读的人要么看到旧的完整文件，
   要么看到新的完整文件，不会看到半个 JSON。
2. **默认加锁。** `os.replace` 只保证"替换是原子的"，不保证"两个人的写不互相覆盖"。
   页面连点两下、页面和 CLI 同时写 —— 后写的会把先写的整份盖掉。锁只包写，不包读。
3. **写完回读一次。** 落盘的东西必须是**能读出来的** JSON，
   不是内存里那个还没验证过的对象。
"""
import json
import os

import _boot_trading  # noqa: E402,F401  sys.path 只 here 设一次

import filelock


def write_json(path, doc, lock=True, indent=2):
    """把 `doc` 原子写进 `path`。返回**回读到的内容**。

    `doc` 必须是能 `json.dump` 的东西（dict / list）。
    写坏了这里就抛，不留半个文件在盘上。
    """
    # tmp 名带 pid：**两个写者不能共用同一个 tmp**。
    # 共用了就是 A 正在写、B 把 tmp 换走了，A 紧接着 replace 一个不存在的文件。
    tmp = "%s.tmp.%d" % (path, os.getpid())

    def _write():
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            json.dump(doc, f, ensure_ascii=False, indent=indent)
            f.flush()
            # 不 fsync 的话，掉电时可能落下一个"长度对、内容空"的文件。
            os.fsync(f.fileno())
        # replace 也在锁里：换文件这一步和写 tmp 必须是同一个临界区。
        os.replace(tmp, path)

    try:
        if lock:
            # 锁文件名跟着目标走：同一个文件 = 同一把锁，不会出现两份锁互不认。
            with filelock.exclusive(path + ".lock"):
                _write()
        else:
            _write()
    finally:
        # 写失败不留残骸。
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass

    with open(path, encoding="utf-8") as f:
        return json.load(f)


def read_json(path, default=None):
    """读一个 JSON 文件。读不出来（不存在 / 坏了 / 不是对象）→ 返回 `default`。

    **读不出来就说读不出来**，不猜、不兜：配置坏了就当坏了处理，
    让调用方决定是拒绝启动还是当暂停。

    这是**读 JSON 文件的唯一一处** —— 别处不许再 open + json.load 一遍。
    """
    if not os.path.exists(path):
        return default
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError):
        return default
    if not isinstance(doc, dict):
        return default
    return doc
