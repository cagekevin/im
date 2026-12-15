"""本地凭据的唯一读写口：仓库根 `.env`，格式 `KEY=VALUE` 一行一个。

为什么不是 python-dotenv：只需要固定四个键，引一个依赖 + 支持引号/变量展开/
多行值这些用不到的能力，等于为假需求造入口。**格式判据只有一条**：
一行一个 `KEY=VALUE`，`#` 开头是注释，值原样取 `=` 之后、不做任何转义或展开。
Node 侧 `futu-client.mjs` 按同一格式自己读（两种语言无法共用函数，但格式一份）。

写走原子替换（tmp → fsync → os.replace）+ 锁，和 `atomic_json` 同一套口径：
页面连点两下、页面和 CLI 同时改，后写不能把先写的整份盖丢。
**token 只写不回显**：`read()` 返回它给发送方用，但 `settings._read_notify`
只回一个布尔、`diff` 只记"改过了"，任何日志和返回里都不出现值本身。
"""
import os

import _boot_common  # noqa: E402,F401  sys.path 只 here 设一次

import filelock      # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_PATH = os.path.join(ROOT, ".env")


def read(path=None):
    """读 .env → dict。文件不存在返回 {}。坏行跳过，不猜、不填默认值。"""
    path = path or ENV_PATH
    out = {}
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def update(changes, path=None):
    """只改传入的键，其余原样保留。原子写。返回改过的键名（不含值）。"""
    path = path or ENV_PATH
    tmp = "%s.tmp.%d" % (path, os.getpid())
    changed = []

    def _write():
        doc = read(path)
        doc.update(changes)
        # 固定键顺序：每次写都同一套顺序，diff 不会因字典顺序乱跳。
        order = ["FUTU_APPKEY", "FUTU_PRIVATE_KEY_PATH",
                 "DISCORD_TOKEN", "DISCORD_CHANNEL_ID"]
        lines = ["# 本地凭据（.gitignore 已忽略，绝不上传）"]
        for k in order:
            if k in doc:
                lines.append("%s=%s" % (k, doc[k]))
        for k in sorted(doc):
            if k not in order:
                lines.append("%s=%s" % (k, doc[k]))
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines) + "\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)

    try:
        with filelock.exclusive(path + ".lock"):
            before = read(path)
            changed = [k for k, v in changes.items() if before.get(k) != v]
            if not changed:
                return []
            _write()
    finally:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass
    return changed
