"""ADR 索引生成 + 只读体检。只出事实，恒 exit 0（不是门禁）。

用法：
  python adr.py index --write   # 从各 ADR 头部生成 README 索引（幂等，禁手改表）
  python adr.py list            # 列现行 ADR
  python adr.py audit           # 只读体检：头部字段齐全？状态合法？索引过期？
"""
import sys
import os

ADR_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "adr"))
README = os.path.join(ADR_DIR, "README.md")
VALID_STATUS = ["生效", "草案", "已取代", "已毕业", "已弃用", "已否决"]
FIELDS = ["状态", "结论", "日期", "裁定人", "触发"]
BEGIN = "<!-- ADR-INDEX:BEGIN -->"
END = "<!-- ADR-INDEX:END -->"


def adr_files():
    return sorted(f for f in os.listdir(ADR_DIR) if f.startswith("ADR-") and f.endswith(".md"))


def parse(path):
    """读头部字段。不用正则，逐行精确匹配。"""
    meta = {"file": os.path.basename(path), "title": ""}
    with open(path, encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if s.startswith("# ADR-"):
                meta["title"] = s.split("·", 1)[-1].strip() if "·" in s else s[2:].strip()
            for field in FIELDS:
                tag = "- **" + field + "**："
                if s.startswith(tag):
                    meta[field] = s[len(tag):].strip()
    return meta


def load_all():
    return [parse(os.path.join(ADR_DIR, f)) for f in adr_files()]


def render_index():
    rows = ["| 编号 | 标题 | 状态 | 结论 |", "| --- | --- | --- | --- |"]
    for m in load_all():
        num = m["file"][4:8]
        link = "[%s](%s)" % (num, m["file"])
        concl = m.get("结论", "").replace("|", "/")
        rows.append("| %s | %s | %s | %s |" % (link, m["title"], m.get("状态", "?"), concl))
    return "\n".join([BEGIN] + rows + [END])


def write_index():
    rendered = render_index()
    if os.path.exists(README):
        text = open(README, encoding="utf-8").read()
        if BEGIN in text and END in text:
            before = text.split(BEGIN)[0]
            after = text.split(END)[1]
            text = before + rendered + after
        else:
            text = rendered + "\n"
    else:
        text = "# ADR 索引（由 adr.py 生成，禁手改表）\n\n" + rendered + "\n"
    open(README, "w", encoding="utf-8").write(text)
    print("[adr] 索引已生成:", README)


def audit():
    problems = []
    metas = load_all()
    nums = [m["file"][4:8] for m in metas]
    if len(nums) != len(set(nums)):
        problems.append("ADR 编号重复")
    for m in metas:
        for field in FIELDS:
            if field not in m or not m[field]:
                problems.append("%s 缺字段: %s" % (m["file"], field))
        if m.get("状态") and m["状态"] not in VALID_STATUS:
            problems.append("%s 状态非法: %s" % (m["file"], m["状态"]))
    # 索引是否过期
    if os.path.exists(README):
        text = open(README, encoding="utf-8").read()
        if BEGIN in text and END in text:
            current = text.split(BEGIN)[1].split(END)[0].strip()
            if current != render_index().split(BEGIN)[1].split(END)[0].strip():
                problems.append("索引过期：请跑 adr.py index --write")
    print("[adr audit] ADR数=%d 问题数=%d" % (len(metas), len(problems)))
    for p in problems:
        print("  -", p)
    if not problems:
        print("  ✅ 无问题")


def main():
    args = sys.argv[1:]
    if not args:
        print("用法: adr.py index --write | list | audit")
        return
    if args[0] == "index" and "--write" in args:
        write_index()
    elif args[0] == "list":
        for m in load_all():
            print("%s [%s] %s" % (m["file"][4:8], m.get("状态", "?"), m["title"]))
    elif args[0] == "audit":
        audit()
    else:
        print("用法: adr.py index --write | list | audit")


if __name__ == "__main__":
    main()
