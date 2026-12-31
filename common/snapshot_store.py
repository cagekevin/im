"""通用本地文件快照发布深模块（给未来实时行情落盘数据用）。

## 作用

把一批 key 的变更作为一个完整版本发布到磁盘，并让读者拿到的 ``Snapshot``
固定在某一版完整内容上：

    store = SnapshotStore(root)
    store.publish({"quotes/US.AAPL.json": text, "quotes/US.NVDA.json": None})
    with store.current() as snap:
        quote = snap.read_text("quotes/US.AAPL.json")

它不服务每天一次的事实表（事实表直接用平铺文件），也不包含任何行情、
周期、指标、事实表语义；业务层用了什么数据、数据什么时候能进事实表，
由调用方自己决定。

## 对外只有两个概念

- ``SnapshotStore``：``current()`` / ``publish(changes)``
- ``Snapshot``：``exists`` / ``read_bytes`` / ``read_text`` / ``keys`` / ``close``

代目录、暂存、跨进程锁、原子切指针、旧快照回收都藏在模块内部；调用方
看不到版本名和存储路径，也不需要指定 generation。

## 明确边界

- 发布按整批 key 原子切换：读者要么读旧完整版本，要么读新完整版本。
- 旧快照在当前进程内有未关闭 ``Snapshot`` 句柄时不会被回收；另外保留最近
  ``keep`` 个旧版本。跨进程读者没有租约/心跳，超出保留窗口后旧快照读取
  显式抛 ``FileNotFoundError``。
- 同 key 并发发布后写覆盖前写；不同 key 的并发发布在锁内基于当前版本叠加，
  不会互相覆盖。
- key 不存在抛 ``KeyError``；坏指针/指针指向缺失版本抛 ``RuntimeError``；
  读盘/解码错误原样抛出，不静默降级为空。
"""
import datetime
import json
import os
import shutil
import tempfile
import threading

import _boot_common  # noqa: E402,F401  sys.path 只在这里设一次
import filelock

_SNAPSHOTS = "snapshots"
_STAGING = "staging"
_POINTER = "current.json"
_LOCK = ".publish.lock"
_LOCK_TIMEOUT = 10

# 进程内登记：同一 root 下持有未关闭 Snapshot 的版本不能被回收。
# 用 RLock 是因为 current() 在同一临界区里读指针并登记句柄。
_STATE_LOCK = threading.RLock()
_ACTIVE = {}       # normalized root -> {version: active_handle_count}
_ROOT_LOCKS = {}   # normalized root -> threading.RLock（同进程多实例串行发布）


def _root_lock(root):
    with _STATE_LOCK:
        lock = _ROOT_LOCKS.get(root)
        if lock is None:
            lock = _ROOT_LOCKS[root] = threading.RLock()
        return lock


def _validate_key(key):
    if not isinstance(key, str) or not key:
        raise ValueError("快照 key 必须是非空字符串")
    if key.startswith("/") or "\\" in key:
        raise ValueError("快照 key 必须是相对路径且不含反斜杠: %r" % (key,))
    parts = key.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise ValueError("快照 key 不能包含空段、. 或 ..: %r" % (key,))
    return key


def _normalize_changes(changes):
    if not hasattr(changes, "items"):
        raise TypeError("changes 必须是 mapping")
    out = {}
    for key, value in changes.items():
        _validate_key(key)
        if value is None:
            out[key] = None
        elif isinstance(value, str):
            out[key] = value.encode("utf-8")
        elif isinstance(value, (bytes, bytearray)):
            out[key] = bytes(value)
        else:
            raise TypeError(
                "快照值必须是 str/bytes/bytearray/None: %r" % (key,))
    return out


def _copy_or_link(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def _write_bytes(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


class SnapshotStore:
    """本地文件快照存储：唯一写入口 ``publish``，读者入口 ``current``。"""

    def __init__(self, root, keep=2):
        if not isinstance(keep, int) or keep < 0:
            raise ValueError("keep 必须是非负整数")
        os.makedirs(root, exist_ok=True)
        self._root = os.path.realpath(os.path.abspath(root))
        self._keep = keep
        self._snapshots_dir = os.path.join(self._root, _SNAPSHOTS)
        self._staging_dir = os.path.join(self._root, _STAGING)
        self._pointer_path = os.path.join(self._root, _POINTER)
        self._lock_path = os.path.join(self._root, _LOCK)
        self._local_lock = _root_lock(self._root)

    # -- 内部路径 ---------------------------------------------------------

    def _snapshot_dir(self, version):
        return os.path.join(self._snapshots_dir, version)

    def _file_path(self, version, key):
        parts = _validate_key(key).split("/")
        return os.path.join(self._snapshot_dir(version), *parts)

    def _read_pointer(self):
        try:
            with open(self._pointer_path, encoding="utf-8") as f:
                doc = json.load(f)
        except FileNotFoundError:
            return None
        except (OSError, ValueError) as exc:
            raise RuntimeError("快照指针损坏：%s" % self._pointer_path) from exc
        version = doc.get("version") if isinstance(doc, dict) else None
        if not isinstance(version, str) or not version:
            raise RuntimeError("快照指针损坏：%s" % self._pointer_path)
        return version

    def _write_pointer(self, version):
        tmp = "%s.%d.tmp" % (self._pointer_path, os.getpid())
        doc = {"version": version}
        try:
            with open(tmp, "w", encoding="utf-8", newline="") as f:
                json.dump(doc, f, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self._pointer_path)
        finally:
            try:
                os.unlink(tmp)
            except FileNotFoundError:
                pass

    def _new_version(self):
        # 版本名用 UTC 时间戳 + 序号，内部可见且可排序。
        name = datetime.datetime.now(datetime.timezone.utc).strftime(
            "%Y%m%dT%H%M%S%fZ")
        candidate, n = name, 2
        while os.path.exists(self._snapshot_dir(candidate)):
            candidate = "%s-%d" % (name, n)
            n += 1
        return candidate

    # -- 公开接口 ---------------------------------------------------------

    def current(self):
        """返回固定在当前已发布内容上的只读 ``Snapshot`` 句柄。"""
        with _STATE_LOCK:
            version = self._read_pointer()
            if version is None:
                return Snapshot(self, None)
            if not os.path.isdir(self._snapshot_dir(version)):
                raise RuntimeError("快照指针指向不存在的版本：%s" % version)
            return Snapshot(self, version)

    def publish(self, changes):
        """把 changes 作为一批原子发布，返回新快照的 ``Snapshot`` 句柄。

        changes: {key: str | bytes | bytearray | None}；None 表示删除该 key。
        空 changes 返回当前快照，不产生新版本。
        """
        normalized = _normalize_changes(changes)
        if not normalized:
            return self.current()

        with self._local_lock:
            with filelock.exclusive(self._lock_path, timeout=_LOCK_TIMEOUT):
                base = self._read_pointer()
                if base is not None and not os.path.isdir(
                        self._snapshot_dir(base)):
                    raise RuntimeError("快照指针指向不存在的版本：%s" % base)
                return self._publish_locked(base, normalized)

    def _publish_locked(self, base, changes):
        os.makedirs(self._snapshots_dir, exist_ok=True)
        os.makedirs(self._staging_dir, exist_ok=True)
        version = self._new_version()
        staging = tempfile.mkdtemp(prefix=version + "-", dir=self._staging_dir)
        target = self._snapshot_dir(version)
        target_made = False
        switched = False
        try:
            if base is not None:
                base_dir = self._snapshot_dir(base)
                for dirpath, _dirnames, filenames in os.walk(base_dir):
                    for fn in filenames:
                        src = os.path.join(dirpath, fn)
                        rel = os.path.relpath(src, base_dir).replace(
                            os.sep, "/")
                        if rel in changes:
                            continue
                        _copy_or_link(src, os.path.join(staging, *rel.split("/")))
            for key, data in changes.items():
                if data is None:
                    continue
                _write_bytes(os.path.join(staging, *key.split("/")), data)
            os.rename(staging, target)
            target_made = True
            try:
                self._write_pointer(version)
                switched = True
            except Exception:
                shutil.rmtree(target, ignore_errors=True)
                target_made = False
                raise
            self._gc_locked(version)
            return Snapshot(self, version)
        except Exception:
            if not target_made and os.path.isdir(staging):
                shutil.rmtree(staging, ignore_errors=True)
            if not switched and target_made and os.path.isdir(target):
                # 已经改名但没切指针（写指针失败已自行清理；这里兜底）。
                shutil.rmtree(target, ignore_errors=True)
            raise

    def _gc_locked(self, current_version):
        with _STATE_LOCK:
            snapshots_dir = self._snapshots_dir
            if not os.path.isdir(snapshots_dir):
                return
            try:
                versions = [name for name in os.listdir(snapshots_dir)
                            if os.path.isdir(os.path.join(snapshots_dir, name))]
            except OSError:
                return
            active = set((_ACTIVE.get(self._root) or {}).keys())
            others = sorted((v for v in versions if v != current_version),
                            reverse=True)
            keep = {current_version} | active | set(others[:self._keep])
            for name in versions:
                if name in keep:
                    continue
                shutil.rmtree(self._snapshot_dir(name), ignore_errors=True)

    # -- 供 Snapshot 内部调用 ---------------------------------------------

    def _register(self, version):
        with _STATE_LOCK:
            counts = _ACTIVE.setdefault(self._root, {})
            counts[version] = counts.get(version, 0) + 1

    def _release(self, version):
        with _STATE_LOCK:
            counts = _ACTIVE.get(self._root)
            if not counts or version not in counts:
                return
            n = counts[version] - 1
            if n <= 0:
                counts.pop(version, None)
                if not counts:
                    _ACTIVE.pop(self._root, None)
            else:
                counts[version] = n


class Snapshot:
    """某一版已发布内容的只读、固定句柄。"""

    def __init__(self, store, version):
        self._store = store
        self._version = version
        self._closed = False
        if version is not None:
            store._register(version)

    def _ensure_open(self):
        if self._closed:
            raise RuntimeError("快照句柄已关闭")

    def _require_dir(self):
        base = self._store._snapshot_dir(self._version)
        if not os.path.isdir(base):
            raise FileNotFoundError("快照版本已不存在：%s" % self._version)
        return base

    def exists(self, key):
        self._ensure_open()
        if self._version is None:
            _validate_key(key)
            return False
        self._require_dir()
        return os.path.isfile(self._store._file_path(self._version, key))

    def read_bytes(self, key):
        self._ensure_open()
        if self._version is None:
            _validate_key(key)
            raise KeyError(key)
        self._require_dir()
        path = self._store._file_path(self._version, key)
        if not os.path.isfile(path):
            raise KeyError(key)
        with open(path, "rb") as f:
            return f.read()

    def read_text(self, key, encoding="utf-8"):
        return self.read_bytes(key).decode(encoding)

    def keys(self, prefix=""):
        self._ensure_open()
        if prefix:
            _validate_key(prefix.rstrip("/"))
        if self._version is None:
            return []
        base = self._require_dir()
        out = []
        for dirpath, _dirnames, filenames in os.walk(base):
            for fn in filenames:
                path = os.path.join(dirpath, fn)
                rel = os.path.relpath(path, base).replace(os.sep, "/")
                if not prefix or rel.startswith(prefix):
                    out.append(rel)
        return sorted(out)

    def close(self):
        if self._closed:
            return
        self._closed = True
        if self._version is not None:
            self._store._release(self._version)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass
