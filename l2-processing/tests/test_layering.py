"""分层红线：**每层只有一个总输入口、一个总输出口，绕过即违规。**

为什么要有这组测试（2026-12-05）：
用户的原话是"每一层都要有一个总输入和总输出，不允许绕过，这样后面就不会再违规"。
只靠文档和自觉是不够的——`paths.py` 里混进 L3 路径、`scan.py` 里偷读 L3 清单，
都是"当时看着合理"的改动。**红线必须能被机器检查出来**，否则下次还会犯。

检查的是**结构**（代码里有没有绕开接口），不是业务内容，
所以不涉及"禁止正则/禁止机械比对"那条——这里比对的是我们自己写的源码结构。
"""
import ast
import os
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
L2 = os.path.join(ROOT, "l2-processing")
L3 = os.path.join(ROOT, "l3-analysis")


def py_files(base, skip=()):
    """遍历 .py 文件，跳过测试、缓存和指定的相对路径。"""
    out = []
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        for name in filenames:
            if not name.endswith(".py"):
                continue
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, base).replace(os.sep, "/")
            if rel.startswith("tests/") or rel in skip:
                continue
            out.append((rel, full))
    return out


def string_literals(path):
    """源码里所有**会参与运行的**字符串字面量。

    为什么用 ast 而不是直接搜文本：
    注释和文档字符串里写"这里读 l1-base/data"是**说明**，不是违规。
    把说明当违规报，红线就变成噪音，然后被人关掉——那比没有红线更糟。
    ast 解析出的是真实字面量：open() 的参数、拼路径的片段、import 的名字。

    跳过文档字符串（模块/类/函数的第一个字符串），但保留其它所有字符串。
    """
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read(), filename=path)

    doc_nodes = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                             ast.AsyncFunctionDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) \
                    and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                doc_nodes.add(id(body[0].value))

    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if id(node) not in doc_nodes:
                out.append(node.value)
    return out


def imported_modules(path):
    """源码 import 了哪些模块（含 from x import y 的 x）。"""
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read(), filename=path)
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out.extend(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            out.append(node.module)
    return out


class TestL2DoesNotKnowL3(unittest.TestCase):
    """L2 不许知道 L3 的任何东西：配置、账本、快照、意图。"""

    # L2 的字符串里出现这些 = 越界。都是 L3 的地盘。
    FORBIDDEN = (
        "symbols.json",       # L3 的标的清单（意图）
        "symbol_types.json",  # L3 的类型注册表（意图）
        "intent.json",        # L3 的周期意图
        "events.jsonl",       # L3 的账本
        "messages.jsonl",     # L3 的通知
        "l3-analysis",        # L3 目录
        "review-system",      # 复盘线
        "trading-system",     # 交易线
    )

    def test_no_l3_strings(self):
        bad = []
        for rel, full in py_files(L2, skip={"l2_in.py", "l2_out.py"}):
            for lit in string_literals(full):
                for token in self.FORBIDDEN:
                    if token in lit:
                        bad.append("%s: %r" % (rel, lit))
        self.assertEqual(bad, [], "L2 不许碰 L3：\n  " + "\n  ".join(bad))

    def test_no_l3_imports(self):
        bad = []
        for rel, full in py_files(L2):
            for mod in imported_modules(full):
                if "paths_l3" in mod or mod.startswith("l3"):
                    bad.append("%s: import %s" % (rel, mod))
        self.assertEqual(bad, [], "L2 不许 import L3：\n  " + "\n  ".join(bad))


class TestL2ReadsOnlyThroughL2In(unittest.TestCase):
    """L2 读 L1 只能经 l2_in，不许自己拼路径。"""

    def test_no_l1_path_literals(self):
        bad = []
        for rel, full in py_files(L2, skip={"l2_in.py", "l2_out.py"}):
            for lit in string_literals(full):
                if "l1-base" in lit or "kline/" in lit or "data/kline" in lit:
                    bad.append("%s: %r" % (rel, lit))
        self.assertEqual(bad, [], "L2 读 L1 必须经 l2_in：\n  " + "\n  ".join(bad))


class TestL3DoesNotWriteL2Products(unittest.TestCase):
    """L3 不许自己拼 L2 产物路径（那是 l2_out 的事）。"""

    def test_no_l2_output_paths(self):
        bad = []
        for base in (os.path.join(L3, "trading-system"),
                     os.path.join(L3, "review-system")):
            for rel, full in py_files(base):
                for lit in string_literals(full):
                    if "output/trading" in lit or "output/review" in lit:
                        bad.append("%s/%s: %r"
                                   % (os.path.basename(base), rel, lit))
        self.assertEqual(bad, [], "L3 写 L2 产物必须经 l2_out：\n  " + "\n  ".join(bad))


class TestTwoLinesAreIndependent(unittest.TestCase):
    """复盘线和交易线**互相不许 import**，也不许读对方的配置。

    用户原话："复盘归复盘，交易归交易，数据流要单向，不能两个里面互相导入，
    2 个系统必须独立。"

    为什么必须机器检查：这两条线都在 L3，目录相邻，import 一次"看着很方便"，
    但代价是两边永远绑死——改交易线的清单会悄悄改变复盘线算出的结果，
    而且谁也不知道是哪次改动导致的。
    """

    TRADING = os.path.join(L3, "trading-system")
    REVIEW = os.path.join(L3, "review-system")

    def _imports_of(self, base):
        """{文件: [import 的模块名]}，跳过测试和缓存。"""
        out = {}
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [d for d in dirnames if d != "__pycache__"]
            for name in filenames:
                if not name.endswith(".py"):
                    continue
                full = os.path.join(dirpath, name)
                rel = os.path.relpath(full, ROOT).replace(os.sep, "/")
                out[rel] = imported_modules(full)
        return out

    def test_review_does_not_import_trading(self):
        bad = []
        for rel, mods in self._imports_of(self.REVIEW).items():
            for m in mods:
                if m in ("paths_l3", "decide", "executor", "notify", "events",
                         "writer", "money", "concepts"):
                    bad.append("%s: import %s" % (rel, m))
        self.assertEqual(bad, [], "复盘线不许 import 交易线：\n  " + "\n  ".join(bad))

    def test_trading_does_not_import_review(self):
        bad = []
        for rel, mods in self._imports_of(self.TRADING).items():
            for m in mods:
                if m in ("paths_review", "process", "run_request", "report",
                         "day", "snapshot", "check_group_fairness"):
                    bad.append("%s: import %s" % (rel, m))
        self.assertEqual(bad, [], "交易线不许 import 复盘线：\n  " + "\n  ".join(bad))

    def test_no_cross_line_paths(self):
        """两边的**代码**里不许拼对方的路径。

        用 string_literals()：它跳过文档字符串和注释——
        文档里写"别 import 交易线"是说明，不是违规。
        """
        bad = []
        for rel in self._imports_of(self.REVIEW):
            for lit in string_literals(os.path.join(ROOT, rel)):
                if "trading-system" in lit:
                    bad.append("复盘线 %s: %r" % (rel, lit[:60]))
        for rel in self._imports_of(self.TRADING):
            for lit in string_literals(os.path.join(ROOT, rel)):
                if "review-system" in lit:
                    bad.append("交易线 %s: %r" % (rel, lit[:60]))
        self.assertEqual(bad, [], "两条线不许互相拼路径：\n  " + "\n  ".join(bad))


class TestNoDuplicatedUtilities(unittest.TestCase):
    """同一个工具不许抄几份。抄了就会有一天只改一处。"""

    def test_only_one_rel(self):
        """`rel()` 只能有一份定义（在 l2-processing/paths.py）。"""
        bad = []
        for base in (L2, L3):
            for dirpath, dirnames, filenames in os.walk(base):
                dirnames[:] = [d for d in dirnames if d != "__pycache__"]
                for name in filenames:
                    if not name.endswith(".py") or name.startswith("test_"):
                        continue
                    full = os.path.join(dirpath, name)
                    rel_path = os.path.relpath(full, ROOT).replace(os.sep, "/")
                    if rel_path == "l2-processing/paths.py":
                        continue
                    with open(full, encoding="utf-8") as f:
                        tree = ast.parse(f.read(), filename=full)
                    for node in ast.walk(tree):
                        if isinstance(node, ast.FunctionDef) and node.name == "rel":
                            bad.append(rel_path)
        self.assertEqual(bad, [], "rel() 被复制了，改用 paths.rel：\n  " + "\n  ".join(bad))


class TestEachLayerHasOneGate(unittest.TestCase):
    """每层的总输入/总输出口必须存在。"""

    def test_gates_exist(self):
        gates = {
            "L1 总输出": os.path.join(ROOT, "l1-base", "l1_out.py"),
            "L2 总输入": os.path.join(L2, "l2_in.py"),
            "L2 总输出": os.path.join(L2, "l2_out.py"),
            "L3 交易线路径": os.path.join(L3, "trading-system", "paths_l3.py"),
            "L3 复盘线路径": os.path.join(L3, "review-system", "paths_review.py"),
        }
        missing = [k for k, v in gates.items() if not os.path.exists(v)]
        self.assertEqual(missing, [], "缺总口：%s" % "、".join(missing))


if __name__ == "__main__":
    unittest.main()
