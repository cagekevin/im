"""L2 总输出口：事实表的唯一读写/发布 owner。

L2 只做一件事：**把已收盘 Bar 算成事实，存下来。**

## 事实是什么

已经发生过的东西。2026-12-01 那根日线，它的梯子在哪、有没有 CD，
**那天就定死了**，今天算、明天算、十年后算都是同一个答案。

所以：只收已收盘 Bar，算一次，存永久；常规只追加，不改写。

## 一张表（平铺事实表）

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
字段定义只有一处：`Fact`；`CORE_FIELDS` 从它派生。无条件可选指标登记在
`metrics.ALL`。老表缺字段或启用中的无条件可选指标时，`scan.fill()` 报缺
（`schema_old`），不在运行时重建或改写历史；schema 升级如需处理，离开运行时
作为一次性离线治理单独决定。

生产节奏是每天一次批处理：K 线、RS 更新完 → 扫描一次 facts → 其余时间只读。
所以事实表就是平铺文件，不建代目录、指针、发布锁、请求钉代。单个文件用
临时文件 + `os.replace` 原子替换；批量扫描中途失败则本次任务报错，下次按
asOf 补齐，不承诺跨文件原子。

规则只有一条：只追加比表内最新 asOf 更大的已收盘 Bar。运行时没有 replace /
rebuild / 整表覆盖入口。

## 为什么按 symbol 分文件

读总是按标的读（"SPY 的历史"）。按 symbol 一个文件 → 查一只票只读一个文件。

按 level 存一个大文件 → 查一只票要扫全表。

## 读写入口

- 写：唯一写入口 `append_facts(facts)`（只收 `Fact` 批次；从盘上读旧表，所有校验
  通过才逐文件写；只追加更大 asOf，重复/旧位置拒绝）。
- 读：`read_fact_rows(level, symbol)` / `facts_path(level, symbol)` /
  `fact_levels` / `fact_symbols`；缺文件才是空，坏行/读失败抛错。

## 没有数据版本字段

公式就那一套，没有"新算法"。所以没有 `rev`、没有 `calcRev`、没有
`computedAt`、没有 dataVersion。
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

# 事实表根目录（平铺布局：output/facts/{level}/{symbol}.jsonl）。
FACTS_ROOT = os.path.join(_HERE, "output", "facts")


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
    # 逐 Bar 筛选/个股字段（PLAN-40 I3）：公式在 indicators，登记在 metrics.ALL。
    # 字段名与 scanner_fields.json 的 column 对齐，读模型直接取，不再请求内现算。
    perf_week: float = None
    perf_month: float = None
    perf_3m: float = None
    perf_6m: float = None
    ema_10_distance: float = None
    ema_20_distance: float = None
    ema_50_distance: float = None
    se_atr14_pct: float = None
    week_52_high_distance: float = None
    week_52_low_distance: float = None
    gap_percent: float = None
    ema50_retest: bool = None
    ema50_trigger: float = None
    ema50_pullback_atr: float = None
    ema50_swing_high: float = None
    ema50_runup_atr: float = None
    gap_fade: bool = None
    gap_fade_gap_pct: float = None
    gap_fade_close_pos: float = None


# 不写进每一行的字段：symbol/level 在文件名里；可选指标由 metrics 开关决定。
_NOT_IN_ROW = frozenset(("symbol", "level")) | frozenset(metrics.ALL)

# 必须写在每一行的字段（值是 None 也要写）。**从 Fact 派生，不手写第二份。**
CORE_FIELDS = tuple(f.name for f in fields(Fact) if f.name not in _NOT_IN_ROW)


class FactWriteConflict(RuntimeError):
    """事实表只追加：重复/旧 asOf 的写入是冲突，本次写入失败，不覆盖。"""


# ---------------------------------------------------------------------------
# 路径
# ---------------------------------------------------------------------------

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


def facts_path(level, symbol):
    """某只票某周期的事实表平铺路径。"""
    return os.path.join(FACTS_ROOT, level, symbol + ".jsonl")


def fact_levels():
    """事实表里有数据的周期。**只读目录，不读内容。**"""
    out = {}
    if not os.path.isdir(FACTS_ROOT):
        return out
    for name in sorted(os.listdir(FACTS_ROOT)):
        d = os.path.join(FACTS_ROOT, name)
        if not os.path.isdir(d):
            continue
        n = sum(1 for f in os.listdir(d)
                if f.endswith(".jsonl") and not f.startswith("_"))
        if n:
            out[name] = n
    return out


def fact_symbols(level):
    """事实表里有数据的标的名单（只读目录，不读内容）。"""
    base = os.path.join(FACTS_ROOT, level)
    if not os.path.isdir(base):
        return []
    return sorted(f[:-6] for f in os.listdir(base)
                  if f.endswith(".jsonl") and not f.startswith("_"))


def last_asof(level, symbol):
    rows = read_fact_rows(level, symbol)
    return rows[-1].get("asOf") if rows else None


def read_fact_rows(level, symbol):
    """读事实表全部行。

    - 文件不存在 → []（确实还没算这只票）；
    - 读盘失败 / 坏 JSON 行 → 原样抛错（不跳过、不降级成空）。
    """
    path = facts_path(level, symbol)
    try:
        f = open(path, encoding="utf-8")
    except FileNotFoundError:
        return []
    rows = []
    with f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise json.JSONDecodeError(
                    "事实表坏 JSON 行 %s:%d: %s" % (path, lineno, exc.msg),
                    exc.doc, exc.pos) from exc
    return sorted(rows, key=lambda r: r.get("asOf") or "")


def facts_state(level, symbol, rows=None):
    """一次读文件，同时给出 (最新 asOf, 缺失的 schema 字段, 已有行数)。

    缺失 = CORE_FIELDS 缺字段，或**启用中的无条件可选指标**在前提已满足
    （bars >= min_bars）的行上缺字段。条件形态（命中才写）不算缺——零命中
    不等于 schema 旧。不认具体字段名，以后加无条件指标自动被检测为缺口
    （`scan.fill` 报 `schema_old`，不重建）。
    """
    expected = frozenset(CORE_FIELDS)
    on = metrics.enabled()
    check = []
    for name in on:
        if name in metrics.CONDITIONAL:
            continue
        mb = metrics.min_bars(name)
        if mb is not None:
            check.append((name, mb))
    latest, missing, count = None, frozenset(), 0
    for row in (read_fact_rows(level, symbol) if rows is None else rows):
        count += 1
        v = row.get("asOf")
        if v and (latest is None or v > latest):
            latest = v
        missing |= expected.difference(row)
        bars = row.get("bars") or 0
        for name, mb in check:
            if bars >= mb and name not in row:
                missing |= {name}
    return latest, missing, count


def _write_rows(path, rows):
    """原子替换单只票单周期的整张事实表。"""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = "%s.%d.tmp" % (path, os.getpid())
    try:
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass


def _merge_append_rows(level, symbol, group):
    """读盘上旧表，把一批严格更新的 Fact 合并成完整行表（私有，不写盘）。

    旧表始终从盘上读取，不接受调用方传入基表；同批/旧 asOf 拒绝整批。
    """
    asofs = [f.asOf for f in group]
    if len(set(asofs)) != len(asofs):
        raise FactWriteConflict("同一批事实里 asOf 重复: %s %s" % (level, symbol))
    old = read_fact_rows(level, symbol)
    latest = max((r.get("asOf") or "" for r in old), default="")
    stale = [a for a in asofs if a <= latest]
    if stale:
        raise FactWriteConflict(
            "事实表只追加，拒绝旧位置写入: %s %s asOf=%s latest=%s"
            % (level, symbol, min(stale), latest or "-"))
    rows = {r["asOf"]: r for r in old if r.get("asOf")}
    for f in group:
        rows[f.asOf] = _row(f)
    return [rows[k] for k in sorted(rows)]


def append_facts(facts):
    """事实表唯一写入口：只接收 Fact 批次，只追加比盘上最新 asOf 更大的行。

    先全部校验（缺 asOf、批内重复、旧位置）再逐文件原子写；不接受行表、
    不接受调用方提供基表，没有 replace/rebuild 开关。
    """
    facts = list(facts)
    if not facts:
        return 0
    by_key = {}
    for idx, f in enumerate(facts):
        if not f.asOf:
            raise FactWriteConflict("事实缺少 asOf: %s %s #%d"
                                    % (f.level, f.symbol, idx))
        by_key.setdefault((f.level, f.symbol), []).append(f)
    updates = {}
    for (level, symbol), group in by_key.items():
        updates[(level, symbol)] = _merge_append_rows(level, symbol, group)
    for (level, symbol), rows in updates.items():
        _write_rows(facts_path(level, symbol), rows)
    return len(facts)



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
