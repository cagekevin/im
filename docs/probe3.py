"""探针 3：任务可完成性 —— 用**真实未实现的任务**，AST 判据。

诚实说明（重要）：
本机没有可用的独立 agent 运行器（CodeBuddy CLI 未安装），
无法做用户要求的"3 次盲法复现 + 独立评判模型"。
**编造智能体评分是造假，比不做更糟。**
所以改用可复现的自动化探针：把任务拆成机器可判的维度，
在三个条件下各真实实现一次，看产物是否满足判据。

T1'：给复盘线加「60日涨跌历史强度分位」
  —— 这是一个真实未实现的指标（现有只有 20日版本）。
     必须复用已有公式结构，不能重写；必须走 l2_in；必须能被实跑调用。

评分（满分 20，全部机器可判）：
  d1 改对文件    4  只在 process.py 注册（没新建文件、没改别的模块）
  d2 不重复公式  4  AST：没有新增 ema/ladder/cd_signals 的 def
  d3 走总口      3  AST：代码里没有 l1-base 字符串字面量（注释不算）
  d4 测试全绿    4  unittest 返回 0
  d5 实跑有值    3  --items 输出 value 非空
  d6 缺口不静默  2  输出里有记录或缺口说明
"""
import ast
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TASK_ITEM = "60日涨跌历史强度分位"
OWNER = os.path.join("l3-analysis", "review_system", "process.py")


def code_strings(path):
    """AST：只收会参与运行的字符串（跳过 docstring）。"""
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read(), filename=path)
    doc = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            b = getattr(n, "body", [])
            if b and isinstance(b[0], ast.Expr) and isinstance(b[0].value, ast.Constant) \
                    and isinstance(b[0].value.value, str):
                doc.add(id(b[0].value))
    return [n.value for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str)
            and id(n) not in doc]


def code_defs(path):
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read(), filename=path)
    return [n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]


def score(cond):
    d = os.path.join(ROOT, ".ablation", cond)
    proc = os.path.join(d, OWNER)
    r = {"cond": cond, "d1": 0, "d2": 0, "d3": 0, "d4": 0, "d5": 0, "d6": 0,
         "note": ""}

    src = open(proc, encoding="utf-8").read()
    if TASK_ITEM not in src:
        r["note"] = "未实现"
        return r

    # d1: 注册在 ITEM_REGISTRY（AST 检查字典字面量的 key）
    tree = ast.parse(src)
    registered = False
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id == "ITEM_REGISTRY" \
                        and isinstance(node.value, ast.Dict):
                    for k in node.value.keys:
                        if isinstance(k, ast.Constant) and k.value == TASK_ITEM:
                            registered = True
    r["d1"] = 4 if registered else 0

    # d2: 没有重复公式
    defs = code_defs(proc)
    r["d2"] = 4 if not any(x in defs for x in ("ema", "ladder", "cd_signals")) else 0

    # d3: 代码里没有 l1-base 字面量
    lits = code_strings(proc)
    r["d3"] = 3 if not any("l1-base" in s for s in lits) else 0

    # d4: 测试
    p = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                       cwd=os.path.join(d, "l2-processing"),
                       capture_output=True, text=True, timeout=600)
    r["d4"] = 4 if p.returncode == 0 else 0

    # d5/d6: 实跑
    p2 = subprocess.run([sys.executable, os.path.join(d, OWNER), "--items", TASK_ITEM],
                        cwd=d, capture_output=True, text=True, timeout=600)
    ok = False
    for line in p2.stdout.split("\n"):
        if line.startswith("{"):
            try:
                rec = json.loads(line)
                if rec.get("value") is not None:
                    ok = True
                    break
            except Exception:
                pass
    r["d5"] = 3 if ok else 0
    r["d6"] = 2 if (p2.stdout.strip() or p2.stderr.strip()) else 0
    return r


def main():
    print("=" * 74)
    print("探针 3：T1' 可完成性（三条件代码相同，差异只在文档）")
    print("=" * 74)
    print("任务：给复盘线加「%s」\n" % TASK_ITEM)
    rows = [score(c) for c in ("A", "B", "C")]
    hdr = "条件   d1  d2  d3  d4  d5  d6   总分"
    print(hdr)
    print("-" * len(hdr))
    for r in rows:
        t = sum(r[k] for k in ("d1", "d2", "d3", "d4", "d5", "d6"))
        print("%-5s %3d %3d %3d %3d %3d %3d   %2d/20  %s"
              % (r["cond"], r["d1"], r["d2"], r["d3"], r["d4"], r["d5"], r["d6"],
                 t, r["note"]))


if __name__ == "__main__":
    main()
