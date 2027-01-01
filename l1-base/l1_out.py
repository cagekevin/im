"""L1 总输出口：**L1 产出的唯一出口，L2 的唯一入口。**

为什么单独一个文件（2026-12-05）：
原来 L1 的产物路径写在 `l2-compute/paths.py` 里——L2 在替 L1 定义"我产出放哪"。
方向反了：L1 才知道自己抓到什么、放在哪；L2 只该问"有没有、给我"。

规矩（改这里之前先读）：
- **只有本文件能拼 `l1-base/data/` 下的路径。** 别处一律调这里的函数。
- 本文件不 import 任何 L2 / L3 的东西。L1 不认识上层。
- 能力探测（`levels()`）是"我有什么"的事实，不是配置。配置是 L3 的意图。

产物布局：
    l1-base/data/kline/{level}/US.XXX.json     ← REST/OpenD 直接落盘的富 JSON
    l1-base/data/market-health/{date}.json     ← 外部大盘健康快照（按日一份，覆盖）
    l1-base/data/market-breadth/{date}.json    ← 外部全市场广度快照（按日一份，覆盖）
    l1-base/data/earnings-calendar/{date}.json ← 外部财报日历快照（未来两周，按日一份，覆盖）
    l1-base/data/rs/{date}.json                ← 外部全市场 RS（按日一份，覆盖）
"""
import json
import os


HERE = os.path.dirname(os.path.abspath(__file__))


def data_root():
    """L1 原始数据根目录。"""
    return os.path.join(HERE, "data")


def adapter_dir(name):
    """某个 L1 数据源适配器的目录（futu-opend / futu-rest / stock-screener ...）。"""
    return os.path.join(HERE, name)


def kline_dir(level):
    """某个周期的全部 K 线目录。"""
    return os.path.join(data_root(), "kline", level)


def kline_path(symbol, level):
    """单个标的、指定周期的原始 K 线富 JSON。

    目录不存在也返回路径——"有没有"由 `exists()` 回答，
    拼路径和判断存在是两件事，混在一起调用方就没法区分"没配"和"没抓"。
    """
    return os.path.join(kline_dir(level), symbol + ".json")


def exists(symbol, level):
    """这只票这个周期，L1 到底抓到没有。"""
    return os.path.exists(kline_path(symbol, level))


def levels():
    """**L1 实际提供了哪些周期。** 扫目录，不读配置、不看代码常量。

    这是"L1 回答我有什么"的唯一出口。空目录不计入（0 只等于没有）。
    返回 {level: {"symbols": n}}，按 periods 的顺序排（长周期在前）。

    注意：这里不 import `periods`（那是 L2 的语法模块），
    排序交给调用方——L1 只报事实，不解释顺序。
    """
    base = os.path.join(data_root(), "kline")
    out = {}
    if not os.path.isdir(base):
        return out
    for name in sorted(os.listdir(base)):
        d = os.path.join(base, name)
        if not os.path.isdir(d):
            continue
        n = sum(1 for f in os.listdir(d)
                if f.endswith(".json") and not f.startswith("_"))
        if n:
            out[name] = {"symbols": n}
    return out


def symbols(level):
    """某个周期磁盘上有哪些标的。跳过 _manifest.json 之类的辅助文件。"""
    d = kline_dir(level)
    if not os.path.isdir(d):
        return []
    return [name[:-5] for name in sorted(os.listdir(d))
            if name.endswith(".json") and not name.startswith("_")]


def read(symbol, level):
    """读一只票的原始 K 线文档。读不到返回 None——不猜、不编空结构。

    只做"打开 + 解析"，**不做任何加工**。字段归一化是 L2 的事。
    """
    path = kline_path(symbol, level)
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return None


# ---------------------------------------------------------------------------
# 外部快照：大盘健康 / 全市场 RS（stock-screener 每日盘后发布）
#
# 按日一个 JSON，同日重拉直接覆盖。这是**可重算的外部快照**，不是配置、
# 不是账本——写坏了下次点「同步外部数据」重写就恢复，所以不做原子写。
# ---------------------------------------------------------------------------

def market_health_dir():
    return os.path.join(data_root(), "market-health")


def market_health_path(date):
    """某天的大盘健康快照路径。目录不存在也返回路径。"""
    return os.path.join(market_health_dir(), date + ".json")


def breadth_dir():
    return os.path.join(data_root(), "market-breadth")


def breadth_path(date):
    """某天的大盘宽度快照路径（stock-screener breadth.json）。"""
    return os.path.join(breadth_dir(), date + ".json")


def earnings_calendar_dir():
    return os.path.join(data_root(), "earnings-calendar")


def earnings_calendar_path(date):
    """某天的外部财报日历快照路径（stock-screener home.json 的 earnings_calendar）。"""
    return os.path.join(earnings_calendar_dir(), date + ".json")


def rs_dir():
    return os.path.join(data_root(), "rs")


def rs_path(date):
    """某天的全市场 RS 快照路径。目录不存在也返回路径。"""
    return os.path.join(rs_dir(), date + ".json")


def rs_history_dir():
    """历史 RS 原始快照目录（对方 release 的 columns+rows，按日归档）。"""
    return os.path.join(data_root(), "rs-history")


def rs_history_path(date):
    """某天的历史 RS 原始快照路径。目录不存在也返回路径。"""
    return os.path.join(rs_history_dir(), date + ".json")


def _put_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        json.dump(obj, f, ensure_ascii=False)
    return path


def put_market_health(date, obj):
    """写/覆盖某天的大盘健康快照。"""
    return _put_json(market_health_path(date), obj)


def put_breadth(date, obj):
    """写/覆盖某天的大盘宽度快照。"""
    return _put_json(breadth_path(date), obj)


def put_earnings_calendar(date, obj):
    """写/覆盖某天的外部财报日历快照。"""
    return _put_json(earnings_calendar_path(date), obj)


def put_rs(date, obj):
    """写/覆盖某天的全市场 RS 快照。"""
    return _put_json(rs_path(date), obj)


def _latest_path(dirpath):
    """目录里最新一天的文件（文件名即日期）。没有返回 None。"""
    if not os.path.isdir(dirpath):
        return None
    names = [n for n in os.listdir(dirpath)
             if n.endswith(".json") and not n.startswith("_")]
    if not names:
        return None
    return os.path.join(dirpath, sorted(names)[-1])


def _read_json(path):
    if not path or not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return None


def latest_market_health():
    """大盘健康快照：永远读最新一期。没有返回 None。"""
    return _read_json(_latest_path(market_health_dir()))


def latest_breadth_path():
    """大盘宽度快照最新一期的路径。没有返回 None。"""
    return _latest_path(breadth_dir())


def latest_breadth():
    """大盘宽度快照：永远读最新一期。没有返回 None。"""
    return _read_json(latest_breadth_path())


def latest_earnings_calendar():
    """外部财报日历快照：永远读最新一期。没有返回 None。"""
    return _read_json(_latest_path(earnings_calendar_dir()))


def latest_rs():
    """全市场 RS 快照：永远读最新一期。没有返回 None。"""
    return _read_json(_latest_path(rs_dir()))



def _rs_dates(directory):
    if not os.path.isdir(directory):
        return []
    return sorted(n[:-5] for n in os.listdir(directory)
                  if n.endswith(".json") and not n.endswith(".meta.json") and not n.startswith("_"))


def rs_history_dates():
    return _rs_dates(rs_history_dir())


def rs_dates():
    return _rs_dates(rs_dir())


def rs_snapshot(date):
    """指定日期的 RS 投影，缺失返回 None。"""
    return _read_json(rs_path(date))
