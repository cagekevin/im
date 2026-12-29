"""固定回测价格快照的下载与校验。"""
import gzip
import hashlib
import json
import os
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import l1_out

DATA_DIR = l1_out.backtest_dir()
NAME = "daily-price-us-20261217.json.gz"
PATH = os.path.join(DATA_DIR, NAME)
URL = ("https://github.com/xang1234/stock-screener/releases/download/"
       "daily-price-data/" + NAME)
SHA256 = "3b7492e5de4cef144b59cc7340e459ba6e5ffb66c558982da751967ca8c07c03"
def fetch():
    os.makedirs(DATA_DIR, exist_ok=True)
    if os.path.exists(PATH):
        h = hashlib.sha256()
        with open(PATH, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        if h.hexdigest() == SHA256:
            print("[fetch] 已存在且校验通过：%s" % PATH)
            return 0
        print("[fetch] 校验不符，重新下载", file=sys.stderr)
    req = urllib.request.Request(URL, headers={"User-Agent": "im-backtest"})
    print("[fetch] 下载 %s ..." % URL, flush=True)
    raw = urllib.request.urlopen(req, timeout=300).read()
    with open(PATH, "wb") as f:
        f.write(raw)
    h = hashlib.sha256(raw).hexdigest()
    if h != SHA256:
        print("[fetch] !! sha256 不符：期望 %s 实得 %s" % (SHA256, h), file=sys.stderr)
        return 1
    print("[fetch] 下载完成，校验通过：%s" % PATH)
    return 0


def load():
    if not os.path.exists(PATH):
        raise RuntimeError("没有数据 %s，先跑 --fetch" % PATH)
    h = hashlib.sha256()
    with open(PATH, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    if h.hexdigest() != SHA256:
        raise RuntimeError("数据校验不符：%s（先跑 --fetch 重下）" % PATH)
    with gzip.open(PATH, "rb") as f:
        doc = json.load(f)
    return doc



if __name__ == "__main__":
    raise SystemExit(fetch())
