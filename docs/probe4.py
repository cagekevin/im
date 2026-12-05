"""探针 4：文档路由自洽性 —— 路由表里提到的文件必须真实存在。

为什么需要这个探针：
`docs/README.md` 是"什么任务读什么"的路由表。如果它指向的文件已经被删/归档，
智能体会去找一个不存在的东西——比没有路由更糟。
"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(
    ROOT, "l3-analysis", "review_system", "docs", "skill", "shepherd-perspective")


def extract_paths(text):
    """抽出所有像项目内路径的字符串。"""
    out = set()
    # 反引号里的
    for m in re.finditer(r"`([^`\n]+)`", text):
        out.add(m.group(1).strip())
    # 表格/正文里的裸路径（含 / 且以 .md/.py/.json 结尾）
    for m in re.finditer(r"([\w\-./\u4e00-\u9fff]+\.(?:md|py|json|yml|example))", text):
        out.add(m.group(1).strip())
    return out


def resolve(p):
    """在项目根或 skill 目录下找。返回实际路径或 None。"""
    if "*" in p:
        return "glob"
    for base in (ROOT, SKILL):
        full = os.path.normpath(os.path.join(base, p))
        if os.path.exists(full):
            return full
    return None


def main():
    route = os.path.join(ROOT, "docs", "README.md")
    with open(route, encoding="utf-8") as f:
        text = f.read()

    paths = extract_paths(text)
    # 过滤掉明显不是路径的（命令、代码片段）
    cands = [p for p in paths
             if ("/" in p or p.endswith(".md"))
             and not p.startswith(("cd ", "python ", "git "))]

    print("=" * 68)
    print("探针 4：文档路由自洽性")
    print("=" * 68)
    print("\n从路由表抽出 %d 个路径引用\n" % len(cands))

    missing, archived, ok = [], [], 0
    for p in sorted(cands):
        # `docs/archive/` 本身作为"不要读这里"的说明出现是允许的；
        # 只有指向归档里**具体文件**的引用才是问题。
        if p.startswith("docs/archive") or p.startswith("archive/"):
            if p.rstrip("/") == "docs/archive" or p.rstrip("/") == "archive":
                ok += 1          # 目录说明，不是死链
            else:
                archived.append(p)
            continue
        r = resolve(p)
        if r is None:
            missing.append(p)
        else:
            ok += 1

    print("有效: %d" % ok)
    print("死链: %d" % len(missing))
    for m in missing:
        print("   ✗", m)
    print("\n指向归档的引用: %d（应当为 0）" % len(archived))
    for a in archived:
        print("   ⚠", a)

    print("\n结论:", "路由自洽" if not missing and not archived else "需修")
    return 0 if not missing and not archived else 1


if __name__ == "__main__":
    raise SystemExit(main())
