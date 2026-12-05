"""探针 2：哪些文档是**代码真的在读**的，哪些只是躺在那里。

判据：文档路径出现在代码的字符串字面量里 = 代码依赖它（改了会坏）。
否则 = 纯参考资料，删了代码照跑。
"""
import ast
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def py_strings(base):
    out = []
    for dp, dn, fn in os.walk(base):
        dn[:] = [d for d in dn if d not in ("__pycache__", ".venv", "node_modules", ".ablation", ".git")]
        for f in fn:
            if not f.endswith(".py"):
                continue
            p = os.path.join(dp, f)
            try:
                with open(p, encoding="utf-8") as fh:
                    tree = ast.parse(fh.read(), filename=p)
            except SyntaxError:
                continue
            # 只收**会参与运行的**字符串：跳过文档字符串和注释。
            # 否则"文档里提到另一个文档"会被当成代码依赖（假依赖）。
            doc_nodes = set()
            for node in ast.walk(tree):
                if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                                     ast.AsyncFunctionDef)):
                    body = getattr(node, "body", [])
                    if body and isinstance(body[0], ast.Expr) \
                            and isinstance(body[0].value, ast.Constant) \
                            and isinstance(body[0].value.value, str):
                        doc_nodes.add(id(body[0].value))
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    if id(node) in doc_nodes:
                        continue
                    out.append((os.path.relpath(p, ROOT).replace(os.sep, "/"), node.value))
    return out


def main():
    strings = py_strings(ROOT)
    # 所有 md 文件
    mds = []
    for dp, dn, fn in os.walk(ROOT):
        dn[:] = [d for d in dn if d not in ("__pycache__", ".venv", "node_modules", ".ablation", ".git")]
        for f in fn:
            if f.endswith(".md"):
                mds.append(os.path.relpath(os.path.join(dp, f), ROOT).replace(os.sep, "/"))

    print("=" * 74)
    print("探针 2：哪些文档被代码真正依赖（路径出现在代码字符串里）")
    print("=" * 74)

    # 只认"完整相对路径"出现在代码里，才算真依赖。
    # 只匹配 basename 会把所有 README.md 都算成被引用（adr.py 遍历目录时命中了它们）。
    # 路径可能被拼出来（os.path.join("rules","config","X.md")），
    # 所以还要看"文件名单独出现"——但要排除纯注释/文档串，已在 py_strings 里过滤过。
    used, unused = [], []
    for md in sorted(mds):
        base = os.path.basename(md)
        hit = [(src, s) for src, s in strings
               if md in s or (base in s and base != "README.md")]
        (used if hit else unused).append((md, hit))

    # rules/config/*.md 是**运行时配置**（代码 open 它解析），不是说明文档。
    # 判据：删掉它程序会崩 → 它是配置。单独归类，不进"文档"统计。
    config_mds = [m for m, _ in used if m.startswith("rules/config/")]
    used = [(m, h) for m, h in used if not m.startswith("rules/config/")]

    print("\n【运行时配置（不是文档，不能删）】%d 份" % len(config_mds))
    for m in config_mds:
        print("    %7d  %s" % (os.path.getsize(os.path.join(ROOT, m)), m))

    print("\n【代码依赖的文档】%d 份" % len(used))
    for md, hit in used:
        srcs = sorted({s for s, _ in hit})
        print("  %-60s ← %s" % (md, ", ".join(srcs[:2])))

    print("\n【无人引用的文档】%d 份（删了代码照跑）" % len(unused))
    total = 0
    for md, _ in unused:
        sz = os.path.getsize(os.path.join(ROOT, md))
        total += sz
    print("  合计 %.0f KB" % (total / 1024))
    for md, _ in unused[:40]:
        sz = os.path.getsize(os.path.join(ROOT, md))
        print("    %7d  %s" % (sz, md))
    if len(unused) > 40:
        print("    ... 还有 %d 份" % (len(unused) - 40))


if __name__ == "__main__":
    main()
