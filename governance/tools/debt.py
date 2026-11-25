"""债务账本唯一写入口 + 只读体检。只出事实，恒 exit 0（不是门禁）。

用法：
  python debt.py list                    # 活账待办
  python debt.py add --area L1 --summary "..." --class 结构债 --rate 中 --anchor ADR-0001
  python debt.py resolve TD-01-1 --note "..."   # 移入归档
  python debt.py audit                   # 体检：锚点真实存在？ID重复？
"""
import sys
import os

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "daily"))
ACTIVE = os.path.join(BASE, "债务.md")
ARCHIVE = os.path.join(BASE, "债务-归档.md")
HEADER = "| TD-ID | 区域 | 现象摘要 | 归类 | 利息率 | 状态 | 锚点 |"
SEP = "| ----- | ---- | -------- | ---- | ------ | ---- | ---- |"


def is_tid(s):
    """判断是否是 TD-区-号 格式的 ID，不用正则。排除表头 'TD-ID'。
    区域允许字母/中文（L1/L2/治理），序号必须是数字。"""
    if not s.startswith("TD-"):
        return False
    parts = s.split("-")
    return len(parts) == 3 and bool(parts[1]) and parts[1] != "ID" and parts[2].isdigit()


def read_rows(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if s.startswith("| TD-") and is_tid(s.strip("|").split("|")[0].strip()):
                cells = [c.strip() for c in s.strip("|").split("|")]
                if len(cells) == 7:
                    rows.append(cells)
    return rows


def write_rows(path, rows):
    lines = ["# 债务账本（由 debt.py 管理，禁手改表格行）", "", HEADER, SEP]
    lines += ["| " + " | ".join(r) + " |" for r in rows]
    open(path, "w", encoding="utf-8").write("\n".join(lines) + "\n")


def anchor_exists(anchor):
    """锚点必须是 governance 下真实存在的 .md 文件（按文件名或编号找）。"""
    for root, _, files in os.walk(os.path.dirname(BASE)):
        for f in files:
            if f.endswith(".md") and (f == anchor or anchor in f):
                return True
    return False


def next_id(rows, area):
    nums = [int(r[0].split("-")[-1]) for r in rows if r[0].startswith("TD-" + area + "-") and is_tid(r[0])]
    return "TD-%s-%d" % (area, max(nums) + 1 if nums else 1)


def main():
    args = sys.argv[1:]
    if not args:
        print("用法: debt.py list | add | resolve | audit")
        return
    cmd = args[0]
    active = read_rows(ACTIVE) if os.path.exists(ACTIVE) else []
    archived = read_rows(ARCHIVE) if os.path.exists(ARCHIVE) else []

    if cmd == "list":
        print("[债务] 活账待办 %d 条:" % len(active))
        for r in active:
            print("  %s [%s] %s" % (r[0], r[5], r[2]))

    elif cmd == "add":
        opts = {}
        for i in range(1, len(args) - 1, 2):
            opts[args[i]] = args[i + 1]
        area = opts.get("--area", "")
        summary = opts.get("--summary", "")
        anchor = opts.get("--anchor", "")
        if not area or not summary or not anchor:
            print("[债务] add 需要 --area --summary --anchor")
            return
        if not anchor_exists(anchor):
            print("[债务] 锚点不存在:", anchor)
            return
        tid = next_id(active + archived, area)
        active.append([tid, area, summary, opts.get("--class", "—"), opts.get("--rate", "低"), "待还", anchor])
        write_rows(ACTIVE, active)
        print("[债务] 已登记:", tid)

    elif cmd == "resolve":
        if len(args) < 2:
            print("[债务] resolve 需要 TD-ID")
            return
        tid = args[1]
        hit = [r for r in active if r[0] == tid]
        if not hit:
            print("[债务] 活账无此 ID:", tid)
            return
        r = hit[0]
        r[5] = "已解决"
        active = [x for x in active if x[0] != tid]
        archived.append(r)
        write_rows(ACTIVE, active)
        write_rows(ARCHIVE, archived)
        print("[债务] 已归档:", tid)

    elif cmd == "audit":
        allrows = active + archived
        problems = []
        ids = [r[0] for r in allrows]
        if len(ids) != len(set(ids)):
            problems.append("TD-ID 重复")
        for r in active:
            if not anchor_exists(r[6]):
                problems.append("%s 锚点不存在: %s" % (r[0], r[6]))
        print("[债务 audit] 活账=%d 归档=%d 问题数=%d" % (len(active), len(archived), len(problems)))
        for p in problems:
            print("  -", p)
        if not problems:
            print("  ✅ 无问题")
    else:
        print("用法: debt.py list | add | resolve | audit")


if __name__ == "__main__":
    main()
