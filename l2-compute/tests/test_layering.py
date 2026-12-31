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
import subprocess
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
L2 = os.path.join(ROOT, "l2-compute")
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
        "watchlist.json",     # L3 的交易清单（意图）
        "intent.json",        # L3 的周期意图
        "events.jsonl",       # L3 的账本
        "messages.jsonl",     # L3 的通知
        "l3-analysis",        # L3 目录
        "review_system",      # 复盘线
        "trading_system",     # 交易线
    )

    def test_no_l3_strings(self):
        bad = []
        for rel, full in py_files(L2, skip={"l2_in.py", "l2_out.py", "_boot_l2.py"}):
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
        for rel, full in py_files(L2, skip={"l2_in.py", "l2_out.py", "_boot_l2.py"}):
            for lit in string_literals(full):
                if "l1-base" in lit or "kline/" in lit or "data/kline" in lit:
                    bad.append("%s: %r" % (rel, lit))
        self.assertEqual(bad, [], "L2 读 L1 必须经 l2_in：\n  " + "\n  ".join(bad))


class TestL3DoesNotWriteL2Products(unittest.TestCase):
    """L3 不许自己拼 L2 产物路径（那是 l2_out 的事）。"""

    def test_no_l2_output_paths(self):
        bad = []
        for base in (os.path.join(L3, "trading_system"),):
            for rel, full in py_files(base):
                for lit in string_literals(full):
                    if "output/trading" in lit or "output/review" in lit:
                        bad.append("%s/%s: %r"
                                   % (os.path.basename(base), rel, lit))
        self.assertEqual(bad, [], "L3 写 L2 产物必须经 l2_out：\n  " + "\n  ".join(bad))


class TestLayersAreStacked(unittest.TestCase):
    """上下三层：**每层只看得见它该看见的**，同样是结构保证。

    用户问："那 L123 呢？"

    三层的可见性：

        L1  l1-base          →  只看得见自己（不认识任何上层）
        L2  l2-compute    →  看得见 L1（经 l1_out）；看不见 L3
        L3  trading_system   →  看得见 L2；**看不见 L1**（数据必须经 L2）
        （复盘线已于 2026-12-05 删除，只剩交易线一条）

    "L3 看不见 L1" 是关键：如果 L3 能直接读 L1 的原始 K 线，
    它就可以绕过 L2 自己算指标——判断权和算法又混在一起了。
    """

    def test_each_bootstrap_only_adds_downward(self):
        """每层的 bootstrap 只许往下加，不许往上、不许加兄弟。"""
        rules = {
            "l1-base": ([], "_boot_l1.py"),
            "l2-compute": (["l1-base"], "_boot_l2.py"),
            "l3-analysis/trading_system": (["l2-compute"], "_boot_trading.py"),
        }
        bad = []
        for layer, (allowed, bootname) in rules.items():
            path = os.path.join(ROOT, layer, bootname)
            self.assertTrue(os.path.exists(path), "缺 %s" % path)
            for v in string_literals(path):
                # 只看像目录名的字符串
                for token in ("l1-base", "l2-compute", "l3-analysis",
                              "trading_system", "review_system"):
                    if token not in v:
                        continue
                    # 允许：自己这层、或明确允许的下层
                    if token in layer or token in allowed:
                        continue
                    bad.append("%s 的 bootstrap 提到了 %r" % (layer, v))
        self.assertEqual(bad, [], "层次方向错了：\n  " + "\n  ".join(bad))

    def test_l3_cannot_reach_l1(self):
        """实证：交易线里 import l1_out 必须失败。

        这条比"检查代码"强：它真的跑一次 import。
        L3 一旦能拿到 L1，就能绕过 L2 自己算指标。
        """
        code = (
            "import sys; sys.path.insert(0, r'%s'); "
            "import _boot_trading; "
            "import l1_out"
            % os.path.join(L3, "trading_system")
        )
        r = subprocess.run([sys.executable, "-I", "-c", code],
                           capture_output=True, text=True, timeout=60)
        self.assertNotEqual(r.returncode, 0, "L3 居然能直连 L1，数据流不再是单向的")
        self.assertIn("ModuleNotFoundError", r.stderr,
                      "失败原因不是'找不到模块'：\n" + r.stderr[-500:])

    def test_l1_cannot_reach_l2(self):
        """实证：L1 里 import scan 必须失败。L1 不认识任何上层。"""
        code = (
            "import sys; sys.path.insert(0, r'%s'); "
            "import _boot_l1; "
            "import scan"
            % os.path.join(ROOT, "l1-base")
        )
        r = subprocess.run([sys.executable, "-I", "-c", code],
                           capture_output=True, text=True, timeout=60)
        self.assertNotEqual(r.returncode, 0, "L1 居然能 import L2，依赖方向反了")
        self.assertIn("ModuleNotFoundError", r.stderr,
                      "失败原因不是'找不到模块'：\n" + r.stderr[-500:])


class TestOneOwnerPerFile(unittest.TestCase):
    """**每个文件只有一个 owner。** 写它只能走 owner 提供的函数。

    用户问："l2-compute/output 这个文件夹还有必要吗？"
    查出来两件事：
      1. output/review/ 是 L3 写进 L2 的目录，而且没有任何读者 → 删了
      2. reset.py 裸 open(events_path, "w") 截断账本，绕过唯一写入口

    第 2 条是这类问题的通用形态：**文件是某个模块的，但别人也能直接 open 它。**
    所以这里只测一条：账本只能由 writer 写。
    """

    def test_ledger_only_written_by_writer(self):
        """events.jsonl 的写操作只能出现在 writer.py 里。"""
        bad = []
        for base in (L3, L2):
            for dirpath, dirnames, filenames in os.walk(base):
                dirnames[:] = [d for d in dirnames if d != "__pycache__"]
                for name in filenames:
                    if not name.endswith(".py") or name.startswith("test_"):
                        continue
                    full = os.path.join(dirpath, name)
                    rel = os.path.relpath(full, ROOT).replace(os.sep, "/")
                    if rel.endswith("ledger/writer.py"):
                        continue
                    # 找 open(...events_path...) 或 open(...,"w") 打在账本上
                    with open(full, encoding="utf-8") as f:
                        src = f.read()
                    if "events_path()" in src and 'open(' in src:
                        # 允许读取（"r" 或无 mode），只禁写
                        for line in src.split("\n"):
                            if "events_path()" in line and "open(" in line:
                                if '"w"' in line or "'w'" in line or '"a"' in line or "'a'" in line:
                                    bad.append("%s: %s" % (rel, line.strip()))
        self.assertEqual(bad, [], "账本只能由 writer 写：\n  " + "\n  ".join(bad))


class TestIntentMatchesExecution(unittest.TestCase):
    """**意图说要做的，执行必须真的做。**

    用户原话："做好你的架构系统，有没信号不关你的事。"
    这里守的就是"架构自洽"——不看信号有没有，只看
    "配置里说要扫 3 个周期，执行层是不是真的扫了 3 个"。

    2026-12-05 修的结构缺陷：
      `intent.json` 要 daily/30m/weekly，但 `build()` 只接受一个 level
      → 对账能报"30m 覆盖 4/81"，执行层却从不扫那 4 只
    """

    def setUp(self):
        import sys
        HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for p in (os.path.join(HERE, "..", "l3-analysis", "trading_system"),
                  os.path.join(HERE, "..", "l3-analysis", "trading_system", "ledger"),
                  HERE, os.path.join(HERE, "..", "l1-base")):
            if p not in sys.path:
                sys.path.insert(0, p)

    def _fake_build_levels(self, anomalies_by_level=None):
        """在最小假 ctx 上跑 build_levels 的编排/去重，不读真实事实表。"""
        from unittest import mock
        import executor, data_ctx

        anomalies_by_level = anomalies_by_level or {}
        scanned = []

        def fake_build(lv, date=None, ctx=None, coverage=True, watch_state=None):
            scanned.append(lv)
            return {
                "facts": [], "fact_index": {}, "signals": [], "decisions": [],
                "anomalies": list(anomalies_by_level.get(lv, [])),
                "as_of": None, "scope": "watchlist",
                "state": {"watchlist": []}, "fresh_cd": [], "expired_watch": [],
                "params": {}, "version": "test", "concepts": {},
                "observed_at": "2026-12-04T16:00:00-05:00", "today": "2026-12-04",
                "gaps": {}, "runId": "run-test",
            }

        class FakeCtx:
            state = {"watchlist": [], "positions": [], "ledger": []}
            fact_levels = {}
            watch_symbols = []
            observed_at = "2026-12-04T16:00:00-05:00"
            def window_hits(self, lv, sym):
                return (False, False)
            def facts(self, lv, sym):
                return []
            def window(self, lv, sym):
                return (None, None)

        with mock.patch.object(executor, "build", side_effect=fake_build):
            b = executor.build_levels(ctx=FakeCtx())
        return b, scanned

    def test_every_want_level_gets_scanned(self):
        """`want_levels()`（= 全部周期）里的每个周期，build_levels 都必须真的扫。"""
        import settings
        b, scanned = self._fake_build_levels()
        self.assertIn("levels", b, "build_levels 必须回报扫了哪些周期")
        self.assertIn("perLevel", b, "build_levels 必须回报逐周期结果")
        self.assertEqual(set(scanned), set(settings.want_levels()),
                         "意图要的周期没全部扫到：%s" % (set(settings.want_levels()) - set(scanned)))
        missing = [lv for lv in b["levels"] if lv not in b["perLevel"]]
        self.assertEqual(missing, [], "意图要的周期没出现在 perLevel 里：%s" % missing)

    def test_no_duplicate_anomalies(self):
        """同一条异常只能出现一次。

        判重键分两种，因为两类异常的"同一件事"不同：
        - **有 symbol 的**（stale_data / position_no_bar / missing_index）：
          按 (kind, symbol) 判重。同一只票在 daily 和 30m 都落后，是同一个缺口，
          列两遍只会让人以为有两个问题——这是原意"不按 level 重复报"。
        - **没有 symbol 的**（level_partial / out_of_scope）：本身就是按周期说的。
          daily 覆盖 30/80 和 30m 覆盖 0/80 是两件不同的事，必须各报一条；
          真重复是同一周期报两遍，所以键里要带 level。
        """
        import settings
        # 每个周期都塞同一条有 symbol 的异常 + 一条无 symbol 的周期级异常
        by_lv = {lv: [
            {"kind": "stale_data", "symbol": "US.X", "level": lv, "detail": "x"},
            {"kind": "out_of_scope", "symbol": None, "level": lv, "detail": "p"},
        ] for lv in settings.want_levels()}
        b, _ = self._fake_build_levels(by_lv)
        seen = {}
        dup = []
        for a in b["anomalies"]:
            if a.get("symbol"):
                key = (a.get("kind"), a.get("symbol"))
            else:
                key = (a.get("kind"), a.get("level"))
            if key in seen:
                dup.append(key)
            seen[key] = True
        self.assertEqual(dup, [], "异常重复：%s" % dup)
        # 有 symbol 的跨周期只留 1 条；无 symbol 的按周期各留 1 条
        self.assertEqual(sum(1 for a in b["anomalies"] if a.get("kind") == "stale_data"), 1)
        self.assertEqual(sum(1 for a in b["anomalies"] if a.get("kind") == "out_of_scope"),
                         len(settings.want_levels()))


class TestCommonIsLeaf(unittest.TestCase):
    """`common/` 是与层无关的工具，**不许 import 任何层**。

    为什么需要这条（2026-12-05）：
    `filelock` 和 `appendlog` 被 L2 和 L3 都用。放在 L2 里时，
    L3 借的不是"计算能力"而是"写文件能力"——方向没错但语义错了。

    单独一层之后必须守住：它是叶子。一旦 common 能 import scan，
    工具就有了业务含义，那它就不再是"通用工具"。
    """

    COMMON = os.path.join(ROOT, "common")

    def test_common_exists(self):
        self.assertTrue(os.path.isdir(self.COMMON), "缺 common/ 目录")

    def test_no_layer_imports(self):
        """common 里不许出现 import 任何层的模块。"""
        bad = []
        for rel, full in py_files(self.COMMON):
            for mod in imported_modules(full):
                root = mod.split(".")[0]
                if root in ("scan", "bars", "indicators", "decide", "executor",
                            "events", "writer", "l2_out", "l2_in", "l1_out",
                            "paths_l3", "concepts", "notify", "data_ctx"):
                    bad.append("%s: import %s" % (rel, mod))
        self.assertEqual(bad, [], "common 是叶子，不许 import 层：\n  " + "\n  ".join(bad))

    def test_boot_only_adds_self(self):
        """common 的 bootstrap 只加自己。"""
        path = os.path.join(self.COMMON, "_boot_common.py")
        self.assertTrue(os.path.exists(path), "缺 _boot_common.py")
        for lit in string_literals(path):
            for layer in ("l1-base", "l2-compute", "l3-analysis"):
                self.assertNotIn(
                    layer, lit,
                    "common 的 bootstrap 提到了 %r —— 它不该认识任何层" % lit)


class TestNoDuplicatedUtilities(unittest.TestCase):
    """同一个工具不许抄几份。抄了就会有一天只改一处。"""

    def test_only_one_rel(self):
        """`rel()` 只能有一份定义（在 l2-compute/paths.py）。"""
        bad = []
        for base in (L2, L3):
            for dirpath, dirnames, filenames in os.walk(base):
                dirnames[:] = [d for d in dirnames if d != "__pycache__"]
                for name in filenames:
                    if not name.endswith(".py") or name.startswith("test_"):
                        continue
                    full = os.path.join(dirpath, name)
                    rel_path = os.path.relpath(full, ROOT).replace(os.sep, "/")
                    if rel_path == "l2-compute/paths.py":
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
            "L3 交易线路径": os.path.join(L3, "trading_system", "paths_l3.py"),
        }
        missing = [k for k, v in gates.items() if not os.path.exists(v)]
        self.assertEqual(missing, [], "缺总口：%s" % "、".join(missing))


if __name__ == "__main__":
    unittest.main()

class TestDataComesFromOnePlace(unittest.TestCase):
    """**一次请求的外部数据只从一处读。**

    为什么有这条（2026-12-05）：
    重复计算不是"某处多读了一次"，而是"任何地方都允许自己去读"。
    谁要用数据谁就读，于是同一份文件一轮里被读 3 次、5 次；
    每次有人问"为什么慢"，答案都只是"再加个 memo"——然后长回来。

    可执行的判据：**只有数据的 owner 和 `data_ctx.py` 能读盘**，
    其余地方一律从 `RoundContext` 取。新增一处读盘立刻红。
    """

    # 数据的 owner：各自那份文件的唯一出口。它们读盘是对的。
    OWNERS = {
        "server/store.py",        # 事实表
        "ledger/events.py",       # 事件流
        "ledger/concepts.py",     # 概念清单
        "ledger/writer.py",       # 事件流（写）
        "ledger/reset.py",        # 账本重置（管理员操作）
        "notify.py",              # 通知文件
        "paths_l3.py",            # 路径
        "_boot_trading.py",       # 依赖路径
        "data_ctx.py",            # **数据上下文本身**：唯一按需读盘的地方
    }

    # 模块 → 方法。出现了就是"一次读盘"。
    READERS = {
        "store": ("read_facts",),
        "l2_in": ("market_health_doc", "rs_doc"),
        "concepts": ("load_raw", "members", "members_by_concept",
                     "by_subconcept", "symbol_index", "all_members"),
        "events": ("load_events", "derive"),
        "l2_out": ("fact_levels", "fact_symbols", "last_asof"),
    }

    def scan(self):
        """现状：[(相对路径, 函数名, `模块.方法`)] —— 每个直接读盘点。"""
        base = os.path.join(L3, "trading_system")
        out = set()
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [d for d in dirnames if d != "__pycache__"]
            for name in filenames:
                if not name.endswith(".py") or name.startswith("test_"):
                    continue
                full = os.path.join(dirpath, name)
                rel = os.path.relpath(full, base).replace(os.sep, "/")
                if rel in self.OWNERS:
                    continue
                with open(full, encoding="utf-8") as f:
                    tree = ast.parse(f.read(), filename=full)
                for node in ast.walk(tree):
                    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        continue
                    for sub in ast.walk(node):
                        if not isinstance(sub, ast.Call):
                            continue
                        fn = sub.func
                        if not (isinstance(fn, ast.Attribute)
                                and isinstance(fn.value, ast.Name)):
                            continue
                        mod, attr = fn.value.id, fn.attr
                        if attr in self.READERS.get(mod, ()):
                            out.add("%s:%s: %s.%s" % (rel, node.name, mod, attr))
        return out

    def test_nobody_reads_disk_outside_the_context(self):
        """组装层和判断层都不许自己读盘——数据从 RoundContext 取。"""
        bad = sorted(self.scan())
        self.assertEqual(
            bad, [],
            "这些地方在自己读盘。数据要从 RoundContext 取：\n  "
            + "\n  ".join(bad))

    def test_assembly_layer_cannot_open_or_read_config_or_indicators(self):
        """组装层（读模型 / 执行编排）禁止 open()、配置直读、indicators 现算。

        配置快照由 `RoundContext` 一次读好；逐 Bar 指标已归位 Fact。
        """
        base = os.path.join(L3, "trading_system")
        banned_settings = {"config_json", "_config_json", "load_params",
                           "intent", "ui_text", "discipline_items",
                           "market_health_labels"}
        banned_sx = {"fields", "load_fields"}
        bad = []
        for rel in ("server/read_model.py", "executor.py"):
            full = os.path.join(base, rel)
            with open(full, encoding="utf-8") as f:
                tree = ast.parse(f.read(), filename=full)
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                fn = node.func
                if (rel == "server/read_model.py"
                        and isinstance(fn, ast.Name) and fn.id == "open"):
                    bad.append("%s:%d open()" % (rel, node.lineno))
                if isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name):
                    mod, attr = fn.value.id, fn.attr
                    if mod == "settings" and attr in banned_settings:
                        bad.append("%s:%d settings.%s" % (rel, node.lineno, attr))
                    if mod == "scanner_expr" and attr in banned_sx:
                        bad.append("%s:%d scanner_expr.%s" % (rel, node.lineno, attr))
                    if mod == "indicators":
                        bad.append("%s:%d indicators.%s" % (rel, node.lineno, attr))
        self.assertEqual(bad, [],
                         "组装层绕过 RoundContext 读配置/现算指标：\n  " + "\n  ".join(bad))


class TestNoMarkdownAsData(unittest.TestCase):
    """**代码不许把 Markdown 当数据库读。**

    为什么需要这条（2026-12-05）：
    三个 L1 适配器原来各有一段"解析 Markdown 表格"的代码：
    靠 `## 标的映射` 定位、按 `|` 切单元格、靠 `cells[0].startswith("US.")` 认行。
    问题是这类解析**失败时返回空 dict，不抛异常**——
    改个标题、加一列、换个说法，整条链就拿空配置跑，一个错都不报。

    文档是给人看的，改它是常事；配置是给代码读的，格式必须稳定。
    两者混在一起，等于让"改文档"变成"改程序行为"，而且静默。

    判据：`.py` 里不许出现以 `.md` 结尾的**数据路径常量**。
    唯一例外是找仓库根的探针（`AGENTS.md` 存在 = 这里是根）——
    它读的是"文件在不在"，不是内容。
    """

    # 读"在不在"而不是读内容的探针，允许
    ALLOW = {"AGENTS.md", "README.md"}

    def test_no_python_reads_markdown(self):
        bad = []
        for base in ("l1-base", "l2-compute", "l3-analysis", "common"):
            for rel, full in py_files(os.path.join(ROOT, base)):
                try:
                    tree = ast.parse(open(full, encoding="utf-8").read(), filename=full)
                except SyntaxError:
                    continue
                for node in ast.walk(tree):
                    if not (isinstance(node, ast.Constant)
                            and isinstance(node.value, str)
                            and node.value.endswith(".md")):
                        continue
                    if os.path.basename(node.value) in self.ALLOW:
                        continue
                    bad.append("%s: %r" % (rel, node.value))
        self.assertEqual(
            bad, [],
            "代码在读 Markdown——数据放 JSON，说明放 Markdown：\n  " + "\n  ".join(bad))
