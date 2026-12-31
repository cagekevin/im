"""通用快照发布深模块的契约测试。

它服务未来实时行情落盘数据，不接正常事实表；测试锁住的只是深模块自身：
固定快照、活跃句柄保护、原子发布失败不切指针、错误不降级为空。
"""
import ast
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from unittest import mock

_L2 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_ROOT = os.path.dirname(_L2)
if _L2 not in sys.path:
    sys.path.insert(0, _L2)
sys.path.insert(0, os.path.join(_ROOT, "common"))

import _boot_l2  # noqa: E402,F401
import snapshot_store  # noqa: E402
from snapshot_store import SnapshotStore  # noqa: E402


def _snapshot_dirs(root):
    base = os.path.join(root, "snapshots")
    if not os.path.isdir(base):
        return []
    return sorted(name for name in os.listdir(base)
                  if os.path.isdir(os.path.join(base, name)))


def _read_text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class TestSnapshotStore(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(lambda: shutil.rmtree(self.root, ignore_errors=True))
        self.store = SnapshotStore(self.root)

    def test_empty_store_and_missing_key(self):
        with self.store.current() as snap:
            self.assertEqual(snap.keys(), [])
            self.assertFalse(snap.exists("quotes/US.A.json"))
            with self.assertRaises(KeyError):
                snap.read_bytes("quotes/US.A.json")
            with self.assertRaises(KeyError):
                snap.read_text("quotes/US.A.json")

    def test_publish_types_add_overwrite_delete_and_prefix(self):
        res = self.store.publish({
            "quotes/US.A.json": "文本",
            "quotes/US.B.bin": b"\x00\x01",
            "bars/US.A.jsonl": bytearray(b"a\n"),
        })
        res.close()
        with self.store.current() as snap:
            self.assertEqual(snap.read_text("quotes/US.A.json"), "文本")
            self.assertEqual(snap.read_bytes("quotes/US.B.bin"), b"\x00\x01")
            self.assertEqual(snap.read_text("bars/US.A.jsonl"), "a\n")
            self.assertEqual(snap.keys(), [
                "bars/US.A.jsonl", "quotes/US.A.json", "quotes/US.B.bin"])
            self.assertEqual(snap.keys("quotes/"), [
                "quotes/US.A.json", "quotes/US.B.bin"])

        res = self.store.publish({
            "quotes/US.A.json": "改",
            "quotes/US.B.bin": None,
            "quotes/US.C.json": "新",
        })
        res.close()
        with self.store.current() as snap:
            self.assertEqual(snap.read_text("quotes/US.A.json"), "改")
            self.assertFalse(snap.exists("quotes/US.B.bin"))
            self.assertEqual(snap.read_text("quotes/US.C.json"), "新")
            self.assertTrue(snap.exists("bars/US.A.jsonl"))

        before = _snapshot_dirs(self.root)
        same = self.store.publish({})
        try:
            self.assertEqual(same.read_text("quotes/US.A.json"), "改")
            self.assertEqual(_snapshot_dirs(self.root), before)
        finally:
            same.close()

    def test_old_handle_is_fixed_across_publishes(self):
        r = self.store.publish({"a": "1"})
        r.close()
        old = self.store.current()
        r = self.store.publish({"a": "2", "b": "3"})
        r.close()
        try:
            self.assertEqual(old.read_text("a"), "1")
            self.assertFalse(old.exists("b"))
            with self.store.current() as cur:
                self.assertEqual(cur.read_text("a"), "2")
                self.assertEqual(cur.read_text("b"), "3")
        finally:
            old.close()

    def test_active_handle_prevents_gc_even_without_retention(self):
        store = SnapshotStore(self.root, keep=0)
        r = store.publish({"a": "1"})
        r.close()
        held = store.current()
        old_version = held._version
        for i in range(2, 5):
            r = store.publish({"a": str(i)})
            r.close()
        self.assertTrue(os.path.isdir(
            os.path.join(self.root, "snapshots", old_version)))
        self.assertEqual(held.read_text("a"), "1")
        held.close()
        r = store.publish({"a": "5"})
        r.close()
        self.assertFalse(os.path.isdir(
            os.path.join(self.root, "snapshots", old_version)))
        self.assertEqual(_snapshot_dirs(self.root), [_snapshot_dirs(self.root)[-1]])

    def test_retains_current_and_recent_versions(self):
        store = SnapshotStore(self.root, keep=2)
        for i in range(5):
            r = store.publish({"a": str(i)})
            r.close()
        self.assertEqual(len(_snapshot_dirs(self.root)), 3)
        with store.current() as snap:
            self.assertEqual(snap.read_text("a"), "4")

    def test_failed_publish_keeps_current_and_cleans_staging(self):
        r = self.store.publish({"a": "1"})
        r.close()
        before_pointer = _read_text(
            os.path.join(self.root, "current.json"))
        before_snaps = _snapshot_dirs(self.root)
        with self.assertRaises(ValueError):
            self.store.publish({"../bad": "x"})
        with self.assertRaises(TypeError):
            self.store.publish({"a": object()})
        with mock.patch.object(snapshot_store, "_write_bytes",
                               side_effect=RuntimeError("disk full")):
            with self.assertRaises(RuntimeError):
                self.store.publish({"a": "2"})
        with mock.patch.object(snapshot_store.os, "replace",
                               side_effect=RuntimeError("replace failed")):
            with self.assertRaises(RuntimeError):
                self.store.publish({"a": "3"})
        pointer = _read_text(
            os.path.join(self.root, "current.json"))
        self.assertEqual(pointer, before_pointer)
        self.assertEqual(_snapshot_dirs(self.root), before_snaps)
        staging = os.path.join(self.root, "staging")
        self.assertEqual(os.listdir(staging), [] if os.path.isdir(staging) else [])
        with self.store.current() as snap:
            self.assertEqual(snap.read_text("a"), "1")

    def test_concurrent_publish_different_keys_no_lost_update(self):
        barrier = threading.Barrier(2)
        errors = []

        def writer(key, value):
            store = SnapshotStore(self.root)
            barrier.wait()
            try:
                snap = store.publish({key: value})
                snap.close()
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

        ts = [threading.Thread(target=writer, args=("k/" + k, k))
              for k in ("A", "B")]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertEqual(errors, [])
        with self.store.current() as snap:
            self.assertEqual(snap.read_text("k/A"), "A")
            self.assertEqual(snap.read_text("k/B"), "B")

    def test_bad_pointer_and_removed_snapshot_raise(self):
        path = os.path.join(self.root, "current.json")
        with open(path, "w", encoding="utf-8") as f:
            f.write("{not json")
        with self.assertRaises(RuntimeError):
            self.store.current()
        os.remove(path)
        r = self.store.publish({"a": "1"})
        r.close()
        with self.store.current() as snap:
            version = snap._version
            shutil.rmtree(os.path.join(self.root, "snapshots", version))
            with self.assertRaises(FileNotFoundError):
                snap.read_text("a")
            with self.assertRaises(FileNotFoundError):
                snap.exists("a")
            with self.assertRaises(FileNotFoundError):
                snap.keys()
        with self.assertRaises(RuntimeError):
            self.store.current()

    def test_invalid_keys_values_and_closed_handle(self):
        for bad in ("", "/abs", "a\\b", "a/../b", "a//b", "./a",
                    "a/", "."):
            with self.assertRaises(ValueError):
                self.store.publish({bad: "x"})
        with self.assertRaises(ValueError):
            SnapshotStore(self.root, keep=-1)
        snap = self.store.current()
        snap.close()
        with self.assertRaises(RuntimeError):
            snap.read_text("a")
        snap.close()


class TestSnapshotModuleBoundary(unittest.TestCase):
    def test_module_has_no_business_imports(self):
        path = os.path.join(_ROOT, "common", "snapshot_store.py")
        tree = ast.parse(_read_text(path), filename=path)
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        forbidden = {"l1_out", "l2_in", "l2_out", "scan", "store",
                     "read_model", "executor", "data_ctx", "settings"}
        self.assertEqual(imported & forbidden, set())

    def test_normal_facts_code_does_not_import_snapshot_store(self):
        files = [
            os.path.join(_ROOT, "l2-compute", "l2_out.py"),
            os.path.join(_ROOT, "l2-compute", "scan.py"),
            os.path.join(_ROOT, "l3-analysis", "trading_system",
                         "data_ctx.py"),
            os.path.join(_ROOT, "l3-analysis", "trading_system",
                         "executor.py"),
            os.path.join(_ROOT, "l3-analysis", "trading_system", "server",
                         "store.py"),
            os.path.join(_ROOT, "l3-analysis", "trading_system", "server",
                         "read_model.py"),
        ]
        for path in files:
            tree = ast.parse(_read_text(path), filename=path)
            imported = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imported.update(a.name.split(".")[0] for a in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    imported.add(node.module.split(".")[0])
            self.assertNotIn("snapshot_store", imported, path)


if __name__ == "__main__":
    unittest.main()
