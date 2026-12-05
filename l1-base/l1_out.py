"""L1 总输出口：**L1 产出的唯一出口，L2 的唯一入口。**

为什么单独一个文件（2026-12-05）：
原来 L1 的产物路径写在 `l2-processing/paths.py` 里——L2 在替 L1 定义"我产出放哪"。
方向反了：L1 才知道自己抓到什么、放在哪；L2 只该问"有没有、给我"。

规矩（改这里之前先读）：
- **只有本文件能拼 `l1-base/data/` 下的路径。** 别处一律调这里的函数。
- 本文件不 import 任何 L2 / L3 的东西。L1 不认识上层。
- 能力探测（`levels()`）是"我有什么"的事实，不是配置。配置是 L3 的意图。

产物布局：
    l1-base/data/kline/{level}/US.XXX.json     ← REST/OpenD 直接落盘的富 JSON
"""
import json
import os
import sys

import _boot_l1  # noqa: E402,F401  sys.path 只在这里设一次

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))


def data_root():
    """L1 原始数据根目录。"""
    return os.path.join(HERE, "data")


def legacy_data_dir():
    """旧版 8 字段 JSONL 的落盘目录（datasources/ 还在用）。"""
    return os.path.join(data_root(), "基础数据")


def adapter_dir(name):
    """某个 L1 数据源适配器的目录（futu-opend / futu-rest / sec-edgar ...）。"""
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
