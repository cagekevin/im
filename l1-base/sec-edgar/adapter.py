"""SEC EDGAR 适配器：抓一手披露 → L1 统一 8 字段 JSON Lines。只抓数，不判断。

用法：
  python adapter.py              # 各标的最近 filing（默认过滤噪音类型）
  python adapter.py --detail US.GOOG 8-K   # 抓某份 8-K 正文（stdout 输出原文文本，非JSONL）

数据源：SEC EDGAR 官方 API（一手·官方级）。配置在本目录 SEC数据源配置.md。
"""
import sys
import os
import json
import urllib.request
import html

# **数据在 JSON，说明在 Markdown。**
# 2026-12-05 之前这里拿 Markdown 表格当数据库：靠 "## 标的 → CIK" 定位、
# 按 | 切单元格。标题改一个字就静默返回空 dict，然后全链路拿空配置跑。
CONFIG = os.path.abspath(os.path.join(os.path.dirname(__file__), "config.json"))


def _cfg():
    with open(CONFIG, encoding="utf-8") as f:
        return json.load(f)
# UA 和噪音类型也从配置读，不写在代码里（SEC 要求 UA 带联系方式，换了要能改）
UA = {"User-Agent": _cfg()["userAgent"]}
FIELDS = ["symbol", "name", "value", "unit", "ts", "source", "field", "raw"]
SKIP_FORMS = list(_cfg()["skipForms"])  # 噪音类型（配置里说明）


def load_cik_map():
    """标的 → CIK：{统一符号: {name, cik}}。"""
    return {k: dict(v) for k, v in _cfg()["cik"].items()}


def _fetch_json(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode("utf-8"))


def _emit(symbol, name, value, unit, ts, field, raw):
    rec = {"symbol": symbol, "name": name, "value": value, "unit": unit,
           "ts": ts, "source": "sec_edgar", "field": field, "raw": raw}
    print(json.dumps({k: rec.get(k) for k in FIELDS}, ensure_ascii=False))


def _gap(symbol, name, field, reason):
    _emit(symbol, name, None, "", "", field, "ERROR: " + str(reason))


def recent(limit=10):
    """各标的最近 filing（统一格式）。"""
    for symbol, meta in load_cik_map().items():
        cik = meta["cik"]
        try:
            d = _fetch_json("https://data.sec.gov/submissions/CIK%s.json" % cik)
            r = d["filings"]["recent"]
            count = 0
            for i in range(len(r["form"])):
                form = r["form"][i]
                if form in SKIP_FORMS:
                    continue
                items = r.get("items", [""] * len(r["form"]))[i]
                raw = (form + (" | " + items if items else ""))
                # value 用序号(数值)，accession 放 raw —— 保持 value 是数值的契约
                _emit(symbol, meta["name"], len(r["form"]) - i, "序号",
                      r["filingDate"][i], form, r["accessionNumber"][i] + " | " + raw)
                count += 1
                if count >= limit:
                    break
        except Exception as e:
            _gap(symbol, meta["name"], "filing", e)


def detail(symbol, form_filter):
    """抓某份 filing 正文（stdout 原文，非 JSONL）。"""
    meta = load_cik_map().get(symbol)
    if not meta:
        print("[SEC] 未配置标的:", symbol, file=sys.stderr)
        return
    cik = meta["cik"]
    d = _fetch_json("https://data.sec.gov/submissions/CIK%s.json" % cik)
    r = d["filings"]["recent"]
    for i in range(len(r["form"])):
        if r["form"][i] == form_filter:
            acc = r["accessionNumber"][i].replace("-", "")
            doc = r["primaryDocument"][i]
            url = "https://www.sec.gov/Archives/edgar/data/%s/%s/%s" % (
                cik.lstrip("0"), acc, doc)
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=25) as resp:
                html = resp.read().decode("utf-8", "ignore")
            # 去标签取文本（朴素，不用正则）
            text = html.replace("<", " <").replace(">", "> ")
            print("[SEC] %s %s %s" % (r["filingDate"][i], form_filter, url), file=sys.stderr)
            # 只打印正文片段（去尖括号内内容）
            out, inside = [], False
            for ch in text:
                if ch == "<":
                    inside = True
                elif ch == ">":
                    inside = False
                elif not inside:
                    out.append(ch)
            text_clean = html.unescape("".join(out))  # 解码 &#160; 等 HTML 实体
            print(" ".join(text_clean.split())[:3000])
            return
    print("[SEC] 未找到该类型 filing:", form_filter, file=sys.stderr)


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--detail":
        detail(sys.argv[2], sys.argv[3])
    else:
        recent()
