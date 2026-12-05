"""跨平台排他锁：一个文件一把锁，进程间互斥。

为什么单独抽出来（2026-12-05）：
`fcntl.flock` 只有 Unix 有。writer / notify / store 三处各写一遍 try/except，
就是三份迟早会分叉的实现——而且分叉点是"谁忘了 Windows 没有 fcntl"。

规矩：
- 调用方只写 `with exclusive(path):`，不关心底下是 flock 还是 msvcrt。
- 锁文件自己建（`path + ".lock"` 由调用方决定），这里不管命名。
- 拿不到锁就等，不超时。写事件是毫秒级，等不到只说明有进程卡死了。

Windows 为什么不用 `msvcrt.locking`：
它锁的是**文件的一段字节区间**，且必须先把文件指针移过去；
`LK_LOCK` 失败 10 次后直接抛错，不是阻塞等待。要复现 flock 的语义得自己写重试循环，
不如直接用 `O_EXCL` 建锁文件 + 自旋——语义清楚，两个平台完全一样。
代价是崩溃会留残锁，所以带 stale 判定（见 `_is_stale`）。
"""
import errno
import os
import time

try:                       # Unix
    import fcntl
except ImportError:        # Windows
    fcntl = None

if os.name == "nt":
    import msvcrt
else:
    msvcrt = None


class LockTimeout(RuntimeError):
    """等锁超时。调用方应当把它当成"写失败"，不能当成"写成功"。"""


class LockBusy(RuntimeError):
    """非阻塞模式下锁被别人占着。

    调用方应当当成"这一轮跳过"，不能当成失败：账本没动，下一分钟再来。
    定时任务每分钟敲一次，如果阻塞等锁，进程会一个个堆在锁上。
    """


# Windows 上自旋多久算超时。正常写一行是微秒级，30 秒足够排掉一次死锁。
_WIN_TIMEOUT = 30.0
_WIN_POLL = 0.005


def _is_stale(path, max_age=300.0):
    """锁文件超过 max_age 秒没动过，认为是崩溃残留。

    为什么敢删：持锁期间进程只做"读一遍账本 + 追加一行 + fsync"，
    真实耗时远小于 1 秒。5 分钟还没释放，只能是进程没了。
    """
    try:
        return time.time() - os.path.getmtime(path) > max_age
    except OSError:
        return False


class exclusive(object):
    """`with exclusive(lock_path):` —— 进程间排他。

    Unix 走 flock（内核管，进程死了自动释放）。
    Windows 走 O_EXCL 建文件（进程死了要等 stale 判定，最多 5 分钟）。
    """

    def __init__(self, lock_path, timeout=_WIN_TIMEOUT, blocking=True):
        self.path = lock_path
        self.timeout = timeout
        self.blocking = blocking
        self._fh = None

    def __enter__(self):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        if fcntl is not None:
            self._fh = open(self.path, "a+")
            if self.blocking:
                fcntl.flock(self._fh.fileno(), fcntl.LOCK_EX)
            else:
                try:
                    fcntl.flock(self._fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError:
                    self._fh.close()
                    self._fh = None
                    raise LockBusy("锁被占用：%s" % self.path)
            return self

        deadline = time.time() + self.timeout
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_RDWR)
                self._fh = os.fdopen(fd, "w+")
                return self
            except OSError as e:
                # Windows 上 O_EXCL 撞到"别人正开着这个文件"时抛的是
                # EACCES/EPERM（13/1），不是 EEXIST（17）——按 errno 判会漏。
                # 这两种都只表示"已有人持锁"，不是真错误。
                if e.errno not in (errno.EEXIST, errno.EACCES, errno.EPERM):
                    raise
                if _is_stale(self.path):
                    try:
                        os.unlink(self.path)
                        continue
                    except OSError:
                        # 别人刚好也在清，或文件还被占着——下一轮再试
                        pass
                if not self.blocking:
                    raise LockBusy("锁被占用：%s" % self.path)
                if time.time() >= deadline:
                    raise LockTimeout(
                        "等锁超过 %.0f 秒：%s" % (self.timeout, self.path))
                time.sleep(_WIN_POLL)

    def __exit__(self, *exc):
        if self._fh is None:
            return False
        try:
            if fcntl is not None:
                fcntl.flock(self._fh.fileno(), fcntl.LOCK_UN)
                self._fh.close()
            else:
                self._fh.close()
                os.unlink(self.path)
        except OSError:
            # 释放失败不该盖住业务异常；锁文件留着会被 stale 判定清掉
            pass
        finally:
            self._fh = None
        return False
