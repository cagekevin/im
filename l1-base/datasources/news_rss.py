"""Google News RSS 抓取 → 统一格式（新闻标题）。只抓数，不判断。

来源：Google News RSS（免费）。与 OpenD 的 get_search_news 是两个不同源。
输出：8字段 JSON Lines，field=news_title，raw=标题。
注意：RSS 也会混旧闻，按 publish_date 过滤由 L3 做（能力清单坑6）。
"""
import sys
import json
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

FIELDS = ["symbol", "name", "value", "unit", "ts", "source", "field", "raw"]
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"}
QUERIES = {
    "美联储/利率": "Fed rate cut 2026 Federal Reserve",
    "AI资本开支": "AI capex semiconductor data center",
    "信用/流动性": "credit spread liquidity stress",
}


MONTHS = {"Jan": "01", "Feb": "02", "Mar": "03", "Apr": "04", "May": "05", "Jun": "06",
          "Jul": "07", "Aug": "08", "Sep": "09", "Oct": "10", "Nov": "11", "Dec": "12"}


def _norm_date(s):
    """RSS 日期 'Mon, 23 Nov 2026 ...' → 'YYYY-MM-DD'。朴素切分，不用正则。"""
    parts = s.replace(",", " ").split()
    for i, p in enumerate(parts):
        if p in MONTHS and i + 1 < len(parts):
            day = parts[i - 1].zfill(2) if i > 0 else "01"
            year = parts[i + 1]
            return year + "-" + MONTHS[p] + "-" + day
    return s[:10]


def _emit(keyword, title, pub, idx):
    rec = {"symbol": "NEWS." + str(idx), "name": keyword, "value": idx, "unit": "序号",
           "ts": pub, "source": "google_news_rss", "field": "news_title", "raw": title}
    print(json.dumps({k: rec.get(k) for k in FIELDS}, ensure_ascii=False))


def fetch(keyword, query, limit=5):
    url = ("https://news.google.com/rss/search?q=" + urllib.parse.quote(query)
           + "&hl=en-US&gl=US&ceid=US:en")
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        root = ET.fromstring(r.read())
    items = root.findall(".//item")[:limit]
    for i, it in enumerate(items, 1):
        title = (it.findtext("title") or "")[:160]
        pub_raw = it.findtext("pubDate") or ""
        pub = _norm_date(pub_raw)
        _emit(keyword, title, pub, i)


if __name__ == "__main__":
    for kw, q in QUERIES.items():
        try:
            fetch(kw, q)
        except Exception as e:
            print("[news_rss] %s 失败: %s" % (kw, e), file=sys.stderr)
