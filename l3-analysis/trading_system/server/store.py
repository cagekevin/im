"""L3 请求使用的事实表解析缓存。"""
import os
import sys
from collections import OrderedDict
from threading import Lock

import _boot_trading
import l2_out

# ---------------------------------------------------------------------------
# 读事实表（L3 的读取层）
#
# L2 只写不读（l2_out 只提供 append_facts + facts_path）。
# 读是读者的事——L3 需要什么形状，就在这里组装。
#
# 事实表是"一根 Bar 一行"的 jsonl，按 asOf 升序。
# 这里不重算任何东西，只读文件、排序、切片。
# ---------------------------------------------------------------------------

# 事实表读取缓存：{(level, symbol): (stamp, rows)}
#
# 为什么必须有（2026-12-05）：
# 一次页面加载要调 read_facts 约 600 次（86 只 × 6 周期 + 窗口查询），
# 每次都 `json.loads` 整个文件——30 万行，实测 3.6 秒，**每次刷新都重来**。
# 这就是"同一个页面第二次进入还是很慢"的原因：build 有缓存，读没有。
#
# 为什么用 (mtime, size) 当指纹：
# 事实表是**只追加**的，加了一行 size 就变；文件被替换 mtime 就变。
# 两者任一变化都重读，不会出现"显示旧数据"。
#
# 为什么缓存整个文件而不是窗口：
# 窗口查询（`[-n:]`）只是切片，缓存整份才让 6 个周期共用一次解析。
# 当前六周期共 1614 份文件。满额只逐出最久未使用的一份，避免全表反复解析。
_FACTS_CACHE = OrderedDict()
_FACTS_CACHE_MAX = 2000
_FACTS_CACHE_LOCK = Lock()


def clear_cache():
    """清空事实表缓存。写事实表之后必须调。"""
    with _FACTS_CACHE_LOCK:
        _FACTS_CACHE.clear()


def warm_cache(levels):
    """启动时预热全部事实表进 `_FACTS_CACHE`，避免首个请求撞冷启动。

    只读、复用 `read_facts` 的 (mtime,size) 指纹，不改任何数据；
    由事实表 owner 自己提供，路由层只起线程调用，不绕过 ctx 读盘。
    """
    for lv in levels:
        for sym in cd_breadth_symbols(lv):
            read_facts(lv, sym)


def read_facts(level, symbol):
    """读某只票某个周期的全部事实，按 asOf 升序。

    文件不存在返回 []（"还没算"由调用方判断，不是这里编一个空）。

    **返回的是缓存里的列表本身，调用方不许原地改它。** 只读才是对的：
    事实是已经发生过的东西，谁都不该在读取时改。
    """
    path = l2_out.facts_path(level, symbol)
    if not os.path.exists(path):
        return []

    try:
        st = os.stat(path)
        stamp = (st.st_mtime_ns, st.st_size)
    except OSError:
        return []

    key = (level, symbol)
    with _FACTS_CACHE_LOCK:
        hit = _FACTS_CACHE.get(key)
        if hit and hit[0] == stamp:
            _FACTS_CACHE.move_to_end(key)
            return hit[1]

    rows = l2_out.read_fact_rows(level, symbol)

    with _FACTS_CACHE_LOCK:
        _FACTS_CACHE[key] = (stamp, rows)
        _FACTS_CACHE.move_to_end(key)
        if len(_FACTS_CACHE) > _FACTS_CACHE_MAX:
            _FACTS_CACHE.popitem(last=False)
    return rows


# ---------------------------------------------------------------------------
# 全市场 CD 广度（展示用时间序列）
#
# 回答"每天有多少比例的股票出了 CD"。这是**横截面统计**——不是单只票的事实，
# 也不是判定：只在观察台展示，不进账本、不进 build。
# 数据来自 L2 事实表已有的 cdBuy/cdSell，不重算指标、不下判断。
#
# 不做聚合结果缓存：事实表追加后 read_facts 的 (mtime, size) 指纹会变并重读，
# 于是每次请求现算的结果天然跟着数据更新——这就是"跟着每天数据自动更新"。
# 一轮里 ctx 只调一次（惰性属性），所以一屏只算一次。
# ---------------------------------------------------------------------------

CD_BREADTH_MIN_N = 20           # 当天有数据的股票少于此数，比例算不出（早期数据不足）


def cd_breadth_symbols(level="daily"):
    """事实表里某周期实际有哪些标的（扫目录，路径从 l2_out 拼，不硬编码）。"""
    base = os.path.dirname(l2_out.facts_path(level, "_"))
    if not os.path.isdir(base):
        return []
    return [name[:-6] for name in os.listdir(base)
            if name.endswith(".jsonl") and not name.startswith("_")]


def cd_breadth_series(level="daily"):
    """全市场 CD 广度序列，按日期升序。

    每天出两个 CD 口径的计数与比例（buy 抄底 / sell 卖出）及涨跌家数。
    分母是**当天有数据
    的股票数**——早期只有 82 只票有数据，用固定 188 会把比例系统性压低。
    不足 MIN_N 只的日子比例为 None（"算不出"，不填 0）。

    返回扁平 dict，等长数组供前端只读、零计算：
      dates, n, buyC/buyP, sellC/sellP, upC, downC
    """
    by = {}                       # date -> [n, buy, sell, up, down]
    for sym in cd_breadth_symbols(level):
        for r in read_facts(level, sym):
            dt = (r.get("asOf") or "")[:10]
            if not dt:
                continue
            e = by.get(dt)
            if e is None:
                e = by[dt] = [0, 0, 0, 0, 0]
            e[0] += 1
            b, s = bool(r.get("cdBuy")), bool(r.get("cdSell"))
            e[1] += b
            e[2] += s
            chg = r.get("chg")
            if chg is not None:
                if chg > 0:
                    e[3] += 1
                elif chg < 0:
                    e[4] += 1

    dates = sorted(by)
    out = {
        "dates": dates,
        "n": [],
        "buyC": [], "buyP": [], "sellC": [], "sellP": [],
        "upC": [], "downC": [],
    }
    for dt in dates:
        n, buy, sell, up, down = by[dt]
        enough = n >= CD_BREADTH_MIN_N
        out["n"].append(n)
        out["upC"].append(up)
        out["downC"].append(down)
        for key, c in (("buy", buy), ("sell", sell)):
            out[key + "C"].append(c)
            out[key + "P"].append(round(100.0 * c / n, 2) if enough else None)
    return out


