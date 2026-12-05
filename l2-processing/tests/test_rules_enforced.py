"""把文档里的规则变成机器检查。**这里是规则的唯一执行者。**

为什么要有这个文件（2026-12-05）：
`rules/编码准则.md` 写了 6 条准则、`rules/三层架构.md` 写了分层红线、
`rules/所有权.md` 写了 owner 唯一——但它们是**文字**。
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
L2 = os.path.join(ROOT, "l2-processing")
L3 = os.path.join(ROOT, "l3-analysis")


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
        for rel, full in py_files(L1) + py_files(L2) + py_files(L3):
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
        for rel, full in py_files(L1) + py_files(L2) + py_files(L3):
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

    为什么：`rules/目录约定.md` 说"路径唯一入口"。
    如果 A 文件也拼 `l3-analysis/...`，改目录就要改 N 处，必然漏一处，
    漏了不报错、只把文件写到旧位置。
    """

    # 允许出现层目录名的文件（路径 owner + boot）
    ALLOWED = {
        "l2-processing/paths.py",
        "l2-processing/l2_out.py",
        "l2-processing/l2_in.py",
        "l2-processing/_boot_l2.py",
        "l3-analysis/trading_system/paths_l3.py",
        "l3-analysis/trading_system/_boot_trading.py",
        "l3-analysis/review_system/paths_review.py",
        "l3-analysis/review_system/_boot_review.py",
        "l1-base/_boot_l1.py",
        "l1-base/paths.mjs",
    }
    LAYER_NAMES = ("l1-base", "l2-processing", "l3-analysis")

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

    为什么：`rules/所有权.md` 说"在第二个文件里看到同一实现就是错的，
    哪怕现在结果一致"。两份公式，改一处漏一处那天必然出现两个答案，
    而没人知道该信哪个。
    """

    # 公式 owner：谁算，只有它能算
    FORMULA_OWNERS = {
        "ema": "l2-processing/indicators.py",
        "ladder": "l2-processing/indicators.py",
        "cd_signals": "l2-processing/indicators.py",
    }

    def test_formula_functions_not_redefined(self):
        bad = []
        for rel, full in py_files(L1) + py_files(L2) + py_files(L3):
            if rel == "l2-processing/indicators.py":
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

class TestItemDeclaresFullHistory(unittest.TestCase):
    """`ITEM_REGISTRY` 的每一项都必须显式写 `needsFullHistory`。

    为什么（2026-12-05，消融实验抓到的真问题）：
    "要不要全历史"原来记在另一个 `NEEDS_FULL_HISTORY` 集合里。
    加一个"历史分位"类指标时忘了登记那个集合 → 只读 250 根 K 线 →
    永远算不出 → 报"数据不足"，而没人知道是漏登记。

    **消融实验里三个条件（1423KB / 112KB / 532B 文档）全都踩了这个坑**，
    说明写文档提醒没用。所以改成结构约束：`Item.needsFullHistory` 没有安全默认值，
    漏写就 TypeError。

    这条测试守两件事：
      1. 漏写必须抛 TypeError（不是静默 False）
      2. 现有每一项都明确标了 True 或 False
    """

    def setUp(self):
        import sys
        HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for p in (os.path.join(HERE, "..", "l3-analysis", "review_system"),
                  HERE, os.path.join(HERE, "..", "l1-base")):
            if p not in sys.path:
                sys.path.insert(0, p)
        import process
        self.process = process

    def test_missing_flag_raises(self):
        """漏写 needsFullHistory 必须 TypeError，不许默认 False。"""
        with self.assertRaises(TypeError):
            self.process.Item("some_fn", "某历史分位")

    def test_every_item_declares(self):
        """现有每一项都必须明确 True/False。"""
        bad = [k for k, v in self.process.ITEM_REGISTRY.items()
               if not isinstance(v.needsFullHistory, bool)]
        self.assertEqual(bad, [], "这些项没标 needsFullHistory：%s" % bad)

    def test_history_items_are_marked(self):
        """名字里带"历史"或"中位"的项，必须标 True。

        **为什么不含"分位"**：
        「自身250日价格分位」名字里有"分位"，但它量的是"当前价在最近 250 根
        里的位置"——窗口固定 250，截断到 250 根正好够，不需要全历史。
        而「20日涨跌历史强度分位」量的是"在**自身全部历史**里的位置"，
        截断就变味，必须全历史。

        两者都叫"分位"，含义完全不同。所以判据用"历史/中位"这类
        明确指向"自身历史分布"的词，不用"分位"。
        """
        bad = []
        for name, spec in self.process.ITEM_REGISTRY.items():
            looks_historical = any(w in name for w in ("历史", "中位"))
            if looks_historical and not spec.needsFullHistory:
                bad.append(name)
        self.assertEqual(
            bad, [],
            "名字像历史类但标了 needsFullHistory=False：%s\n"
            "（如果确实不需要全历史，请改名去掉这些词）" % bad)


# ===========================================================================
# 交付前自检 #3：空头承诺必须有落点
# ===========================================================================

class TestNoEmptyPromises(unittest.TestCase):
    """代码里出现"暂时/以后/留给"必须同时有一条 TODO 追踪。

    为什么：`rules/编码准则.md` 交付前自检 #3——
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


if __name__ == "__main__":
    unittest.main()
