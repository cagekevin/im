#!/usr/bin/env python3
"""富途资讯检索（news_search）。

把 curl + 解析 + 时间/标题清洗封装成一行命令，避免每次手写长串。

用法：
    python news_search.py "微软 下跌"
    python news_search.py "Meta Muse retention" --lang en --sort 2 --size 15
    python news_search.py "英伟达" --since 2026-12-01        # 只看某日之后
    python news_search.py "苹果" --type 2                    # 2=公告 3=研报

参数默认值与 futu-stock-digest 一致：size=20、type=1(新闻)、lang=zh-CN、sort=2(按时间)。
只读 public 接口，不依赖 OpenD / futu-api SDK。
"""
import argparse
import datetime
import json
import sys
import urllib.parse
import urllib.request

BASE = "https://ai-news-search.futunn.com/news_search"
UA = "futu-stock-digest/0.0.2 (Skill)"


def clean(s):
    """去掉富途返回里的 <em> 高亮标签。精确替换，不引入正则判断逻辑。"""
    return str(s or "").replace("<em>", "").replace("</em>", "")


def fmt_time(ts):
    """Unix 秒 → UTC 可读时间。时间戳口径不明，统一标 UTC，不臆造时区。"""
    try:
        return datetime.datetime.fromtimestamp(
            int(ts), datetime.timezone.utc).strftime("%Y-%m-%d %H:%M")
    except (ValueError, TypeError, OSError):
        return str(ts)[:16]


def fetch(keyword, size, news_type, lang, sort_type):
    params = urllib.parse.urlencode({
        "keyword": keyword, "size": size, "news_type": news_type,
        "lang": lang, "sort_type": sort_type,
    })
    req = urllib.request.Request(BASE + "?" + params, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def main():
    p = argparse.ArgumentParser(description="富途资讯检索")
    p.add_argument("keyword", help="检索关键词，如 '微软 下跌' / 'Meta Muse'")
    p.add_argument("--size", type=int, default=20, help="条数，默认 20")
    p.add_argument("--type", dest="news_type", type=int, default=1,
                   help="1=新闻(默认) 2=公告 3=研报")
    p.add_argument("--lang", default="zh-CN", help="zh-CN / zh-HK / en")
    p.add_argument("--sort", dest="sort_type", type=int, default=2,
                   help="1=热度 2=时间(默认) 3=关注度")
    p.add_argument("--since", help="只显示该日期及之后，如 2026-12-01")
    p.add_argument("--json", action="store_true", help="输出原始 JSON（含 url）")
    a = p.parse_args()

    try:
        d = fetch(a.keyword, a.size, a.news_type, a.lang, a.sort_type)
    except Exception as e:
        print("请求失败：%s" % e, file=sys.stderr)
        return 1

    if d.get("code") != 0:
        print("接口返回错误：%s" % d.get("message"), file=sys.stderr)
        return 1

    rows = d.get("data") or []
    if a.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return 0

    if not rows:
        print("无相关资讯")
        print("\n以上内容基于公开信息整理，不构成投资建议。")
        return 0

    shown = 0
    for x in rows:
        day = fmt_time(x.get("publish_time"))
        if a.since and day[:10] < a.since:      # 日期部分比较，时分不参与
            continue
        shown += 1
        print("%s UTC | %s" % (day, clean(x.get("title"))))
        print("   %s" % x.get("url", ""))
    if shown == 0:
        print("该日期之后无相关资讯")
    print("\n以上内容基于公开信息整理，不构成投资建议。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
