"""L2 总输出口：**只写，不读。**

L2 只做一件事：**把 Bar 算成事实，存下来。**

## 事实是什么

已经发生过的东西。2026-12-01 那根日线，它的梯子在哪、有没有 CD，
**那天就定死了**，今天算、明天算、十年后算都是同一个答案。

所以：算一次，存永久，永不修改，只追加。

## 一张表

**一根 Bar 的全部计算结果 = 一行。**

    output/facts/{level}/{symbol}.jsonl

```json
{"asOf": "2026-12-01T16:00:00-05:00",
 "close": 739.18, "open": 733.1, "high": 740.735, "low": 732.98,
 "blueUpper": 744.14, "blueLower": 732.47, "blueMid": 738.3,
 "yellowUpper": 753.59, "yellowLower": 744.79, "yellowMid": 749.19,
 "position": 1, "blueOverYellow": false, "bars": 747,
 "cdBuy": false, "cdSell": false,
 "chg20": 1.2, "chg60": 5.3, "distHigh": -2.1, "pct250": 88.5,
 "distBlueUpper": -0.67}
```

**以后加任何指标，就往这一行加字段。** 不建新表、不改结构。
字段定义只有一处：`Fact`；`CORE_FIELDS` 从它派生。老表缺字段会被
`scan.fill()` 自动全量重建——不需要为新字段写补丁，也不会静默显示空值。

## 为什么按 symbol 分文件

读总是按标的读（"SPY 的历史"）。按 symbol 一个文件 → 查一只票只读一个文件。

按 level 存一个大文件 → 查一只票要扫全表。

## 为什么 L2 不提供数据查询

**L2 只计算并写入。** 谁要用数据，自己读文件——L2 不提供 `load_*`
替上层决定"该怎么查"，因为那取决于上层要什么，L2 不知道。

写入本身包含读：`append_facts()` 读老表按 asOf 覆盖，`facts_state()` 判断老表缺不缺字段。它们答的是"这张表该怎么写"，是写入的一部分，不是给上层的数据查询。

## 没有版本号

公式就那一套，没有"新算法"。所以没有 `rev`、没有 `calcRev`。
"""
import json
import os
from dataclasses import asdict, dataclass, fields

_HERE = os.path.dirname(os.path.abspath(__file__))
import _boot_l2  # noqa: E402,F401  sys.path 只在这里设一次

import metrics

ROOT = os.path.abspath(os.path.join(_HERE, ".."))

# 路径显示口径的唯一实现是 paths.rel（跨盘退回绝对路径 + 分隔符统一 "/"）。
from paths import rel  # noqa: E402,F401


# ---------------------------------------------------------------------------
# Fact = 事实表的 schema
# ---------------------------------------------------------------------------

@dataclass
class Fact:
    """某一根 Bar 上的客观计算结果。字段对齐架构 3.3。

    **这个类就是事实表 schema 的唯一定义。** 加一个 core 字段只改这里一处：
    `CORE_FIELDS` 从它派生、缺字段检测拿它比对、写入也用它过滤。
    不再需要"给某个新字段单独写个补丁函数"——那是每次加字段都要重写一遍的
    临时做法，而且漏一次就静默显示空值。
    """
    symbol: str
    level: str
    asOf: str          # 该 Bar 的收盘时刻，ISO8601 带时区
    close: float
    open: float
    high: float
    low: float
    blueUpper: float
    blueLower: float
    blueMid: float
    yellowUpper: float
    yellowLower: float
    yellowMid: float
    position: int      # 2 站上 / 1 带内 / 0 跌破
    blueOverYellow: bool
    bars: int          # 参与计算的根数
    # CD：**这根 Bar 上**有没有。它是这根 Bar 的事实，不是"最近几天"的查询结果。
    # 要问"5 日内有没有"，数最后 N 行的这个字段，不要另存一份。
    cdBuy: bool = False
    cdSell: bool = False
    # 距离类（同一根 Bar 算出来的，也是事实）
    chg: float = None             # 本根相对前收盘涨跌 %（= return_over_n(closes,1)）
    chg20: float = None           # 20 日涨跌 %
    chg60: float = None           # 60 日涨跌 %
    distHigh: float = None        # 距 250 日高点 %
    pct250: float = None          # 自身 250 日价格分位 0-100
    distBlueUpper: float = None   # 距参考沿 %（站上=上沿，其余=下沿；正=在沿上方）


# 不写进每一行的字段：symbol/level 在文件名里；可选指标由 metrics 开关决定。
_NOT_IN_ROW = frozenset(("symbol", "level")) | frozenset(metrics.ALL)

# 必须写在每一行的字段（值是 None 也要写）。**从 Fact 派生，不手写第二份。**
CORE_FIELDS = tuple(f.name for f in fields(Fact) if f.name not in _NOT_IN_ROW)


# ---------------------------------------------------------------------------
# 路径
# ---------------------------------------------------------------------------

def facts_path(level, symbol):
    """某只票某个周期的事实表。一根 Bar 一行，历史累积。"""
    return os.path.join(_HERE, "output", "facts", level, symbol + ".jsonl")


# ---------------------------------------------------------------------------
# 写
# ---------------------------------------------------------------------------

def _row(f, enabled=None):
    """Fact → 事实表的一行。

    三态（2026-12-12，PLAN-25）：
      字段有值   = 算得出
      字段不存在 = 不该算——开关关着，或前提不足（len < min_bars）
      null       = 不许出现：算错时 scan.optional_metrics() 已抛异常，
                   不会静默落 null（用户原则：要么算对要么算错）

    所以可选指标只在"开着且值不是 None"时写进这一行。
    None 意味着没算（前提不足），字段不存在；不是"算了算不出"。
    旧口径"null = 算了但算不出"已废弃。

    `enabled` 默认取 `metrics.enabled()`，两个写入调用点不用改签名。
    `symbol` / `level` 不写进行里（它们在文件名里），省空间。
    """
    on = metrics.enabled() if enabled is None else enabled
    d = asdict(f)
    # symbol / level 在文件名里，不写进每一行
    d.pop("symbol", None)
    d.pop("level", None)
    out = {k: v for k, v in d.items() if k in CORE_FIELDS}
    # 可选指标：开着且算得出（值非 None）才写；没算（None）不写字段
    for k, v in d.items():
        if k in CORE_FIELDS or k not in on or v is None:
            continue
        out[k] = v
    return out


def row_of(fact, enabled=None):
    """公开：Fact → 事实表的一行。供 L3 展示层把 live Fact 裁成落盘形状。

    只是 `_row` 的导出——"一行长什么样"只有 `_row` 一处实现，
    展示层不许自己按字段清单拼（那就是第二份口径）。
    """
    return _row(fact, enabled)


def fact_levels():
    """事实表里有数据的周期。**只读目录，不读内容。**

    为什么归 L2：这是"我算过哪些周期"的事实，和"我要算哪些周期"（L3 意图）不同。
    共振要数"几个周期在说同一件事"——事实表里有几个周期就该数几个，
    意图管的是"哪些周期要做开平仓判定"，两件事。

    返回 {level: 标的数}，按周期从长到短由调用方排（L2 不认识周期顺序的语义）。
    """
    base = os.path.join(_HERE, "output", "facts")
    out = {}
    if not os.path.isdir(base):
        return out
    for name in sorted(os.listdir(base)):
        d = os.path.join(base, name)
        if not os.path.isdir(d):
            continue
        n = sum(1 for f in os.listdir(d)
                if f.endswith(".jsonl") and not f.startswith("_"))
        if n:
            out[name] = n
    return out


def fact_symbols(level):
    """事实表里有数据的标的名单（只读目录，不读内容）。"""
    base = os.path.join(_HERE, "output", "facts", level)
    if not os.path.isdir(base):
        return []
    return sorted(f[:-6] for f in os.listdir(base)
                  if f.endswith(".jsonl") and not f.startswith("_"))


def last_asof(level, symbol):
    rows = read_fact_rows(level, symbol)
    return rows[-1].get("asOf") if rows else None


def read_fact_rows(level, symbol):
    """读事实表全部行（坏行跳过）。路径只从 facts_path 取——测试会 mock 它。"""
    path = facts_path(level, symbol)
    if not os.path.exists(path):
        return []
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return sorted(rows, key=lambda r: r.get("asOf") or "")


def facts_state(level, symbol, rows=None):
    """一次读文件，同时给出 (最新 asOf, 缺失的 core 字段, 已有行数)。

    为什么合在一起：scan.fill 要同时问"数据到哪了""schema 是不是旧的"
    "短历史表是不是已经补全"。分几次读同一份文件既浪费，
    又可能在两次之间被写入，得出互相矛盾的结论。

    **不认字段名，只认 CORE_FIELDS。** 以后加任何 core 字段，这里自动认出老表，
    不需要为新字段写补丁函数。可选指标不算缺——没写 = 指标关着，不是数据坏。
    """
    expected = frozenset(CORE_FIELDS)
    latest, missing, count = None, frozenset(), 0
    for row in (read_fact_rows(level, symbol) if rows is None else rows):
        count += 1
        v = row.get("asOf")
        if v and (latest is None or v > latest):
            latest = v
        missing |= expected.difference(row)
    return latest, missing, count


def _write_rows(path, rows):
    """原子替换整张事实表。只在 schema 重建时用；日常写入走 append_facts。"""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def append_facts(facts, replace=False, existing=None):
    """把一批 Fact 写进事实表。返回**本次传入**的行数。

    同一 asOf 以这次算出来的为准：老行被覆盖，新行按 asOf 排序追加。
    同一根 Bar 仍然只有一行，幂等性没丢——变的是"又算了一次"时以新值为准：
    周期未收完时源 Bar 本来就会变（周线 asOf 固定在周一，OHLC 随日线走），
    不覆盖就会把周中的旧快照当成最终事实。

    `replace=True` 是**整表重建**：传进来的 facts 就是全部内容，老表里多出来的行删掉。
    只有 schema 升级走这条路。两种模式都走 `_write_rows` 原子替换，
    不会写到一半留下两行同 asOf。

    按 (level, symbol) 分组，一组一个文件，一次写完。
    """
    if not facts:
        return 0

    by_key = {}
    for f in facts:
        by_key.setdefault((f.level, f.symbol), []).append(f)

    n = 0
    for (level, symbol), group in by_key.items():
        path = facts_path(level, symbol)
        if replace:
            rows = {}
        else:
            old = existing if existing is not None else read_fact_rows(level, symbol)
            rows = {r["asOf"]: r for r in old if r.get("asOf")}
        for f in group:
            rows[f.asOf] = _row(f)
        _write_rows(path, [rows[k] for k in sorted(rows)])
        n += len(group)
    return n



def chanlun_screen_path(level):
    return os.path.join(_HERE, "output", "chanlun-screen", level + ".json")


def read_chanlun_screen(level):
    path = chanlun_screen_path(level)
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_chanlun_screen(level, doc):
    from atomic_json import write_json
    path = chanlun_screen_path(level)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    write_json(path, doc)
    return path
