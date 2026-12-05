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

## 为什么按 symbol 分文件

读总是按标的读（"SPY 的历史"）。按 symbol 一个文件 → 查一只票只读一个文件。

按 level 存一个大文件 → 查一只票要扫全表。

## 为什么 L2 不提供读接口

**L2 只计算。** 读是读者的事——谁要用谁自己读文件。

L2 提供 `load_*` 就是在替上层决定"该怎么查"，
而"该怎么查"取决于上层要什么，L2 不知道。

## 没有版本号

公式就那一套，没有"新算法"。所以没有 `rev`、没有 `calcRev`。
"""
import json
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
import _boot_l2  # noqa: E402,F401  sys.path 只在这里设一次

import appendlog

ROOT = os.path.abspath(os.path.join(_HERE, ".."))

# 路径显示口径的唯一实现是 paths.rel（跨盘退回绝对路径 + 分隔符统一 "/"）。
from paths import rel  # noqa: E402,F401


# ---------------------------------------------------------------------------
# 路径
# ---------------------------------------------------------------------------

def facts_path(level, symbol):
    """某只票某个周期的事实表。一根 Bar 一行，历史累积。"""
    return os.path.join(_HERE, "output", "facts", level, symbol + ".jsonl")


# ---------------------------------------------------------------------------
# 写
# ---------------------------------------------------------------------------

# 这些字段即使值是 None 也要写进事实表——它们是 Fact 的主体，不是可选指标。
CORE_FIELDS = (
    "asOf", "close", "open", "high", "low",
    "blueUpper", "blueLower", "blueMid",
    "yellowUpper", "yellowLower", "yellowMid",
    "position", "blueOverYellow", "bars",
    "cdBuy", "cdSell",
)


def _row(f):
    """Fact → 事实表的一行。

    **可选指标关掉时不写进这一行**（不是写 null）。

    区别很重要：
      字段不存在 = 指标关着，本来就没算
      字段是 null = 算了但算不出（数据不够）

    如果全写进去，读的人分不清"没算"和"算不出"——
    而这两件事的处理方式完全不同（前者打开开关重算，后者要补数据）。

    `symbol` / `level` 不写进行里（它们在文件名里），省空间。
    """
    from dataclasses import asdict
    d = asdict(f)
    # symbol / level 在文件名里，不写进每一行
    d.pop("symbol", None)
    d.pop("level", None)
    out = {k: v for k, v in d.items() if k in CORE_FIELDS}
    # 可选指标：只有真算过（不是默认 None）才写
    for k, v in d.items():
        if k in CORE_FIELDS:
            continue
        if v is not None:
            out[k] = v
    return out


def _existing_asofs(path):
    """这个文件里已经有哪些 asOf。

    事实是已经发生过的东西，同一根 Bar 不可能有两个状态。
    写之前先看 asOf 是否已存在，存在就跳过。
    """
    if not os.path.exists(path):
        return set()
    out = set()
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                out.add(json.loads(line).get("asOf"))
            except json.JSONDecodeError:
                continue
    return out


def append_facts(facts):
    """把一批 Fact 写进事实表。返回**新写入**的行数。

    同一根 Bar 只写一次：同一根 Bar 不可能有两个状态。
    没有这个检查，同一天跑两次就会写两行同样的数据——
    那不是"追加历史"，那是把同一件事记了两遍。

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
        have = _existing_asofs(path)
        fresh = [f for f in group if f.asOf not in have]
        if not fresh:
            continue
        n += appendlog.append_lines(path, [_row(f) for f in fresh])
    return n
