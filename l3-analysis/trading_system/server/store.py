"""Fact / Signal 的落盘调度。

为什么还要这一层（P4-a 的隐藏前置）：
`scan.py` 是纯函数、不写盘（这是对的）。但没有落盘，`/api/overview?date=2026-12-03`
就只能"用今天的代码重算昨天"——PRD 3.5.1 明令禁止。

**落盘这件事本身归 L2**（`l2_out.append_facts`）：写哪、怎么写、幂等键、rev 取舍，
都是 L2 产物的定义。本文件只负责"什么时候写"——那是编排，归 L3。

2026-12-05 改：
以前这里自己 `open(paths.l2_facts(date), "a")`，等于 L3 在决定 L2 的产物长什么样。
现在只调 `l2_out`，L3 不再碰 L2 的目录结构和文件格式。
"""
import sys
import os
import json

# 直接运行本文件时 sys.path[0] 是 server/，找不到上一级的 _boot_trading。
# 只加这一行（父目录），加完立刻交给 _boot_trading——路径规则仍只有一处。
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _boot_trading  # noqa: E402,F401  sys.path 只在这里设一次

import executor
import l2_out
import paths


def append_run(b, date=None):
    """把一轮 build 的 Fact 落盘。

    写盘细节（锁、fsync、按 symbol 累积、asOf 幂等）全在 `l2_out`，
    这里只管传数据。
    """
    date = date or b["today"]
    n = l2_out.append_facts(b["facts"])
    return {"date": date, "runId": b["runId"], "facts": n}


def archive_today(date=None):
    """跑一轮 build 并落盘。这个是 CLI，不是 GET —— 读接口绝不落盘。"""
    b = executor.build("daily", date)
    if not b["facts"]:
        print("没有可落盘的 Fact（缺口：%s）" % (b["gaps"] or "无"))
        return 1
    info = append_run(b, date)
    print("[落盘] %s · %s · 新增 %d 行"
          % (info["date"], info["runId"], info["facts"]))
    return 0


def main():
    import argparse
    ap = argparse.ArgumentParser(description="把一轮 Fact/Signal 落盘（只追加）")
    ap.add_argument("--date", default=None, help="跑数日期，默认今天（美东）")
    a = ap.parse_args()
    return archive_today(a.date)


if __name__ == "__main__":
    sys.exit(main())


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
# 30m 一只 1000 行 × 86 只 ≈ 8.6 万行，全部驻留内存约 30MB，可以接受。
_FACTS_CACHE = {}
_FACTS_CACHE_MAX = 1200       # 6 周期 × 200 只，够了


def clear_cache():
    """清空事实表缓存。写事实表之后必须调。"""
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

    hit = _FACTS_CACHE.get((level, symbol))
    if hit and hit[0] == stamp:
        return hit[1]

    rows, bad = [], 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                bad += 1
    if bad:
        print("[store] 警告：%s 有 %d 行无法解析，已跳过" % (path, bad),
              file=sys.stderr)
    rows.sort(key=lambda r: r.get("asOf") or "")

    if len(_FACTS_CACHE) >= _FACTS_CACHE_MAX:
        _FACTS_CACHE.clear()      # 简单粗暴：满了就清，比 LRU 少一堆代码
    _FACTS_CACHE[(level, symbol)] = (stamp, rows)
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

CD_BREADTH_SPY = "US.SPY"       # 对比基准：SPY 收盘价，与回测基准同一只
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

    每天出两个 CD 口径的计数与比例（buy 抄底 / sell 卖出），外加涨跌家数的
    净占比（涨-跌）÷当天总数，范围 -100~+100，0 轴居中。分母是**当天有数据
    的股票数**——早期只有 82 只票有数据，用固定 188 会把比例系统性压低。
    不足 MIN_N 只的日子比例为 None（"算不出"，不填 0）。

    返回扁平 dict，等长数组供前端只读、零计算：
      dates, spy, n, buyC/buyP, sellC/sellP, upC, downC, netP
    """
    by = {}                       # date -> [n, buy, sell, up, down]
    spy_close = {}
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
            if sym == CD_BREADTH_SPY:
                spy_close[dt] = r.get("close")

    dates = sorted(by)
    out = {
        "dates": dates,
        "spy": [], "n": [],
        "buyC": [], "buyP": [], "sellC": [], "sellP": [],
        "upC": [], "downC": [], "netP": [],
    }
    for dt in dates:
        n, buy, sell, up, down = by[dt]
        enough = n >= CD_BREADTH_MIN_N
        out["n"].append(n)
        out["spy"].append(spy_close.get(dt))
        out["upC"].append(up)
        out["downC"].append(down)
        out["netP"].append(round(100.0 * (up - down) / n, 2) if enough else None)
        for key, c in (("buy", buy), ("sell", sell)):
            out[key + "C"].append(c)
            out[key + "P"].append(round(100.0 * c / n, 2) if enough else None)
    return out


