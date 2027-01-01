"""把 background.py 生成的 background.txt 机械渲染成 HTML（上半部分：纯事实）。

数据源：agents/output/context/background.txt（由 background.py 从原始 JSON 生成）。
本脚本只做格式转换，不读取、不新增、不改写任何数据——TXT 里是什么，HTML 上半部分就是什么。
下半部分（AI 分析）由 --analysis <file> 传入，明确标注为【判断】，与事实隔离。
"""
import argparse
import html
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _boot_agents


def _bold(s):
    """把成对的 **…** 换成 <b>…</b>。"""
    parts = s.split("**")
    if len(parts) < 3:
        return s
    out = parts[0]
    i = 1
    while i + 1 < len(parts):
        out += ("<b>" + parts[i] + "</b>") if parts[i] else "****"
        out += parts[i + 1]
        i += 2
    if i < len(parts):
        out += "**" + parts[i]
    return out


def _code(s):
    """把成对的 `…` 换成 <code>…</code>。"""
    parts = s.split("`")
    if len(parts) < 3:
        return s
    out = parts[0]
    i = 1
    while i + 1 < len(parts):
        out += ("<code>" + parts[i] + "</code>") if parts[i] else "``"
        out += parts[i + 1]
        i += 2
    if i < len(parts):
        out += "`" + parts[i]
    return out


def _heading(ln):
    """行首 1–3 个 # 加空白 → (级别, 标题文字)；不是标题返回 None。"""
    i = 0
    while i < len(ln) and i < 4 and ln[i] == "#":
        i += 1
    if i == 0 or i > 3 or i >= len(ln) or not ln[i].isspace():
        return None
    return i, ln[i:].strip()


def _table_sep(ln):
    """表格分隔行（如 | --- | :---: |）。"""
    t = ln.strip()
    if len(t) < 3 or not t.startswith("|") or not t.endswith("|"):
        return False
    return "-" in t and all(c in "|-: \t" for c in t)


def _list_item(ln):
    """列表项 "- xxx" / "* xxx" → 去掉标记后的文本；不是列表项返回 None。"""
    s = ln.lstrip()
    if len(s) >= 2 and s[0] in "-*" and s[1].isspace():
        return s[1:].lstrip()
    return None


def inline(s):
    """行内 markdown：加粗 + 代码，其余转义。"""
    s = html.escape(s)
    s = _bold(s)
    s = _code(s)
    return s


def md_to_html(lines):
    """极简 markdown → HTML：标题 / 表格 / 列表 / 段落。机械转换，不解释内容。"""
    out = []
    i = 0
    n = len(lines)
    while i < n:
        ln = lines[i].rstrip('\n')
        if not ln.strip():
            i += 1
            continue
        # 标题
        h = _heading(ln)
        if h:
            lvl, title = h
            out.append(f'<h{lvl}>{inline(title)}</h{lvl}>')
            i += 1
            continue
        # 引用
        if ln.startswith('>'):
            out.append(f'<blockquote>{inline(ln.lstrip("> "))}</blockquote>')
            i += 1
            continue
        # 表格：当前行以 | 开头，且下一行是分隔行
        if ln.lstrip().startswith('|') and i + 1 < n and _table_sep(lines[i + 1]):
            header = [c.strip() for c in ln.strip().strip('|').split('|')]
            i += 2  # 跳过表头 + 分隔行
            rows = []
            while i < n and lines[i].lstrip().startswith('|'):
                rows.append([c.strip() for c in lines[i].strip().strip('|').split('|')])
                i += 1
            thead = ''.join(f'<th>{inline(c)}</th>' for c in header)
            tbody = ''.join('<tr>' + ''.join(f'<td>{inline(c)}</td>' for c in r) + '</tr>' for r in rows)
            out.append(f'<table><thead><tr>{thead}</tr></thead><tbody>{tbody}</tbody></table>')
            continue
        # 列表
        if _list_item(ln) is not None:
            items = []
            while i < n and _list_item(lines[i]) is not None:
                items.append(_list_item(lines[i]))
                i += 1
            out.append('<ul>' + ''.join(f'<li>{inline(x)}</li>' for x in items) + '</ul>')
            continue
        # 普通段落（连续非空行合并）
        para = [ln.strip()]
        i += 1
        while i < n and lines[i].strip() and _heading(lines[i]) is None and _list_item(lines[i]) is None and not lines[i].lstrip().startswith('|') and not lines[i].startswith('>'):
            para.append(lines[i].strip())
            i += 1
        out.append(f'<p>{inline(" ".join(para))}</p>')
    return '\n'.join(out)


CSS = """
:root{--bg:#0f1115;--panel:#171a21;--line:#2a2f3a;--text:#e6e8ec;--muted:#8b93a3;--accent:#4a9eff;--gold:#f1c40f;--green:#35c46a;--red:#ff5c5c;--judge:#e8912d}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:14px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;padding:24px 32px;max-width:1200px;margin:0 auto}
h1{font-size:22px;margin:0 0 4px}h2{font-size:17px;margin:26px 0 10px;padding-left:10px;border-left:3px solid var(--accent)}
h3{font-size:15px;margin:16px 0 8px;color:var(--gold)}
.meta{color:var(--muted);font-size:13px;margin-bottom:18px}
.fact{background:#12151b;border:1px solid #2a2f3a;border-radius:8px;padding:16px 20px}
.judge{background:#1e1a12;border:1px solid #5a3a12;border-radius:8px;padding:16px 20px;margin-top:28px}
.judge h2{border-left-color:var(--judge)}
.banner{padding:12px 16px;border-radius:8px;margin-bottom:18px;font-size:13px}
.banner.f{background:#16283c;border:1px solid #2b4f78}
.banner.j{background:#3a2a12;border:1px solid #6b4f1f;color:#ffd9a0}
table{width:100%;border-collapse:collapse;margin:8px 0 16px;font-size:13px}
th,td{border:1px solid var(--line);padding:6px 9px;text-align:left}
th{background:#1e222b;color:var(--muted);font-weight:600}
b{color:#fff}code{background:#222733;padding:1px 5px;border-radius:3px;font-size:12px}
ul{margin:6px 0;padding-left:22px}li{margin:3px 0}
blockquote{border-left:3px solid var(--muted);color:var(--muted);margin:6px 0;padding-left:12px;font-size:13px}
p{margin:6px 0}
"""


def main():
    ap = argparse.ArgumentParser(description="background.txt → HTML（上半事实 + 下半判断）")
    ap.add_argument("--txt", default=os.path.join(_boot_agents.OUTPUT_DIR, "context", "background.txt"))
    ap.add_argument("--analysis", help="AI 判断输入的 markdown 文件（可选）")
    ap.add_argument("--out", default=os.path.join(_boot_agents.OUTPUT_DIR, "context", "report.html"))
    args = ap.parse_args()

    lines = open(args.txt, encoding='utf-8').read().splitlines()
    fact_html = md_to_html(lines)

    parts = ['<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8">',
             '<meta name="viewport" content="width=device-width, initial-scale=1.0">',
             '<title>大盘背景分析</title>', f'<style>{CSS}</style></head><body>',
             '<h1>大盘背景分析</h1>',
             '<div class="meta">上半 = 脚本事实（逐字来自 background.txt，无 AI 加工）；下半 = AI 判断（可能错，附失效条件）</div>',
             '<div class="banner f"><b>【事实层】</b>以下内容由 background.py 从原始 JSON 生成，本页仅做格式转换，未增删任何数据。可对照 background.txt 逐字核对。</div>',
             '<div class="fact">', fact_html, '</div>']

    if args.analysis and os.path.exists(args.analysis):
        judge_lines = open(args.analysis, encoding='utf-8').read().splitlines()
        parts.append('<div class="banner j"><b>【判断层】</b>以下为 AI 现场推演，不是数据。每条判断附"错了会怎样"，答不出即不成立。</div>')
        parts.append('<div class="judge">')
        parts.append(md_to_html(judge_lines))
        parts.append('</div>')

    parts.append('</body></html>')
    open(args.out, 'w', encoding='utf-8').write('\n'.join(parts))
    print(f'写入 {args.out}（事实层 {len(lines)} 行 TXT 机械转换）')


if __name__ == '__main__':
    main()
