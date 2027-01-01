"""把文档里的规则变成机器检查。**这里是规则的唯一执行者。**

为什么要有这个文件（2026-12-05）：
`AGENTS.md` 写了 6 条准则、分层红线、owner 唯一——但它们是**文字**。
文字不会在你写错时变红，只有测试会。

所以这里把每一条能机械化的规则变成一条测试，然后文档里只留一句
"这条由 X 检查"——**规则活在测试里，不活在文档里**。

原则：一条测试必须能"改坏就红"。做不到的（比如"判断要有理由"）
不进这个文件，留在文档里，而且要在消融实验里证明它值得占上下文。
"""
import ast
import os
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
L1 = os.path.join(ROOT, "l1-base")
L2 = os.path.join(ROOT, "l2-compute")
L3 = os.path.join(ROOT, "l3-analysis")
AGENTS = os.path.join(ROOT, "agents")


def py_files(base, skip_tests=True):
    out = []
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if d not in ("__pycache__", ".venv", "node_modules")]
        for name in filenames:
            if not name.endswith(".py"):
                continue
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, ROOT).replace(os.sep, "/")
            if skip_tests and ("/tests/" in rel or rel.startswith("tests/")):
                continue
            out.append((rel, full))
    return out


def tree_of(path):
    with open(path, encoding="utf-8") as f:
        return ast.parse(f.read(), filename=path)


# ===========================================================================
# 编码准则 第三条：零正则
# ===========================================================================

class TestNoRegex(unittest.TestCase):
    """`re` 模块一个都不许 import。**判断交给 L3，不用正则编码判断。**

    为什么是硬红线：正则把判断逻辑编进代码，L3 读不到、改不了，
    而且写出来的"规则"没人能审。字符串处理用精确匹配 / 包含 / split 就够。
    第三方库（.venv）不算——它们不是我们为这套系统写的。
    """

    def test_no_re_import(self):
        bad = []
        for rel, full in py_files(L1) + py_files(L2) + py_files(L3) + py_files(AGENTS):
            tree = tree_of(full)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for a in node.names:
                        if a.name == "re" or a.name.startswith("re."):
                            bad.append("%s: import %s" % (rel, a.name))
                elif isinstance(node, ast.ImportFrom):
                    if node.module == "re":
                        bad.append("%s: from re import ..." % rel)
        self.assertEqual(bad, [], "禁止 import re：\n  " + "\n  ".join(bad))

    def test_no_regex_literals(self):
        """不许用 `import re` 的替代品：`regex` 模块、`re.compile` 字符串。"""
        bad = []
        for rel, full in py_files(L1) + py_files(L2) + py_files(L3) + py_files(AGENTS):
            tree = tree_of(full)
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute) and node.attr == "compile":
                    bad.append("%s: .compile()（疑似正则）" % rel)
                if isinstance(node, ast.Import):
                    for a in node.names:
                        if a.name in ("regex", "re2"):
                            bad.append("%s: import %s" % (rel, a.name))
        self.assertEqual(bad, [], "禁止正则：\n  " + "\n  ".join(bad))


# ===========================================================================
# 编码准则 第二条 / AGENTS 铁律 3：不硬编码路径
# ===========================================================================

class TestNoHardcodedPaths(unittest.TestCase):
    """层目录名只能出现在各层的路径 owner 里。

    为什么：`AGENTS.md` 的「目录约定」说"路径唯一入口"。
    如果 A 文件也拼 `l3-analysis/...`，改目录就要改 N 处，必然漏一处，
    漏了不报错、只把文件写到旧位置。
    """

    # 允许出现层目录名的文件（路径 owner + boot）
    ALLOWED = {
        "l2-compute/paths.py",
        "l2-compute/l2_out.py",
        "l2-compute/l2_in.py",
        "l2-compute/_boot_l2.py",
        "l3-analysis/trading_system/paths_l3.py",
        "l3-analysis/trading_system/_boot_trading.py",
        "l3-analysis/review_system/paths_review.py",
        "l3-analysis/review_system/_boot_review.py",
        "l1-base/_boot_l1.py",
        "l1-base/paths.mjs",
    }
    LAYER_NAMES = ("l1-base", "l2-compute", "l3-analysis")

    def test_paths_only_in_owners(self):
        bad = []
        for rel, full in py_files(L1) + py_files(L2) + py_files(L3):
            if rel in self.ALLOWED:
                continue
            for node in ast.walk(tree_of(full)):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    for name in self.LAYER_NAMES:
                        if node.value == name or node.value.endswith("/" + name):
                            bad.append("%s: %r" % (rel, node.value))
        self.assertEqual(
            bad, [],
            "层目录名只能出现在路径 owner 里，别处一律调 paths_*：\n  "
            + "\n  ".join(bad))


# ===========================================================================
# 所有权：一个公式只有一份（ADR-0004）
# ===========================================================================

class TestOneFormulaOnePlace(unittest.TestCase):
    """公式只能出现在 owner 文件里。

    为什么：`AGENTS.md` 的「所有权」说"在第二个文件里看到同一实现就是错的，
    哪怕现在结果一致"。两份公式，改一处漏一处那天必然出现两个答案，
    而没人知道该信哪个。
    """

    # 公式 owner：谁算，只有它能算
    FORMULA_OWNERS = {
        "ema": "l2-compute/indicators.py",
        "ladder": "l2-compute/indicators.py",
        "cd_signals": "l2-compute/indicators.py",
    }

    def test_formula_functions_not_redefined(self):
        bad = []
        for rel, full in py_files(L1) + py_files(L2) + py_files(L3):
            if rel == "l2-compute/indicators.py":
                continue
            for node in ast.walk(tree_of(full)):
                if isinstance(node, ast.FunctionDef) and node.name in self.FORMULA_OWNERS:
                    bad.append("%s: def %s()（owner 是 %s）"
                               % (rel, node.name, self.FORMULA_OWNERS[node.name]))
        self.assertEqual(bad, [], "公式只能有一份：\n  " + "\n  ".join(bad))


# ===========================================================================
# 诚实：不许用代理数据冒充真数据（ADR-0000）
# ===========================================================================

class TestNoFakeData(unittest.TestCase):
    """不许出现"占位/假数据"当真实数据用。

    为什么：`governance/adr/ADR-0000` 第一铁律。
    任务可以失败，数据不许撒谎。缺了就报缺，不许填 0 / 填随机数 / 填 mock。
    """

    # 这些词出现在**赋值给数据字段**的地方就是造假
    FORBIDDEN_ASSIGN = ("random.uniform", "random.random", "np.random",
                        "fake_", "dummy_", "placeholder_value")

    def test_no_random_in_production(self):
        bad = []
        for rel, full in py_files(L1) + py_files(L2) + py_files(L3):
            with open(full, encoding="utf-8") as f:
                src = f.read()
            for token in self.FORBIDDEN_ASSIGN:
                if token in src:
                    bad.append("%s: %s" % (rel, token))
        self.assertEqual(
            bad, [],
            "生产代码里不许有随机/假数据（缺口要报缺，不许编）：\n  "
            + "\n  ".join(bad))


# ===========================================================================
# 加工项必须显式声明"要不要全历史"
# ===========================================================================

# ===========================================================================
# 交付前自检 #3：空头承诺必须有落点
# ===========================================================================

class TestNoEmptyPromises(unittest.TestCase):
    """代码里出现"暂时/以后/留给"必须同时有一条 TODO 追踪。

    为什么：`AGENTS.md` 的「交付前自检」——
    三者皆无 = 埋雷。写"以后再说"然后忘掉，比不写更糟。
    """

    MARKERS = ("暂时不", "以后再说", "留给以后", "TODO 待定")

    def test_empty_promises_have_tracker(self):
        bad = []
        for rel, full in py_files(L1) + py_files(L2) + py_files(L3):
            with open(full, encoding="utf-8") as f:
                lines = f.readlines()
            for i, line in enumerate(lines, 1):
                s = line.strip()
                if not (s.startswith("#") or s.startswith('"""')):
                    continue
                for m in self.MARKERS:
                    if m in s and "TODO(" not in s:
                        bad.append("%s:%d %s" % (rel, i, s[:70]))
        self.assertEqual(
            bad, [],
            "空头承诺要写成 TODO(owner) 并留债务单：\n  " + "\n  ".join(bad))


class TestFetchEndpointReturnsJob(unittest.TestCase):
    """POST /api/fetch 的正常分支必须返回 jobId。

    历史 bug（2026-12-08）：OpenD 分支插入后，抓数逻辑被落到了
    `@app.get("/api/opend")` 的函数体里、return 之后，成了死代码。
    普通抓数请求返回 None → 前端 `res.jobId` 抛 TypeError。
    注释和文档挡不住这种错位，AST 能。
    """

    def test_api_fetch_has_reachable_jobid_return(self):
        path = os.path.join(L3, "trading_system", "server", "app.py")
        tree = tree_of(path)
        fn = next((n for n in tree.body
                   if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                   and n.name == "api_fetch"), None)
        self.assertIsNotNone(fn, "api_fetch 不见了")

        def has_jobid_return(body):
            for node in body:
                if isinstance(node, ast.Return) and isinstance(node.value, ast.Dict):
                    keys = [k.value for k in node.value.keys
                            if isinstance(k, ast.Constant)]
                    if "jobId" in keys:
                        return True
            return False

        self.assertTrue(has_jobid_return(fn.body),
                        "api_fetch 函数体（不在分支里）必须直接 return 含 jobId 的 dict")

    def test_api_opend_status_has_no_fetch_logic(self):
        path = os.path.join(L3, "trading_system", "server", "app.py")
        tree = tree_of(path)
        fn = next((n for n in tree.body
                   if isinstance(n, ast.FunctionDef)
                   and n.name == "api_opend_status"), None)
        self.assertIsNotNone(fn)
        src = ast.dump(fn)
        self.assertNotIn("_new_job", src, "/api/opend 不许藏抓数逻辑")
        self.assertNotIn("jobId", src, "/api/opend 不许返回 jobId")


if __name__ == "__main__":
    unittest.main()
