#!/usr/bin/env python3
"""股票筛选器事实查询（AI 用只读工具，项目附属品）。

**筛选行不自己拼**：每行经项目唯一 owner `read_model.scanner_row(ctx, sym, full, level)`
构造（按 `config/scanner_fields.json` 的 source 取值：external → 外部快照 `full`，
local → `data_ctx.RoundContext().facts(level, sym)`；身份列 symbol/name/concept/rs 固定附上）。
因此：
- 我们的价格/涨幅/本地指标走自己的事实表（有数据才有值，缺值显示 —，不填 0）；
- 概念走我们自己的 watchlist（`ctx.concept_of`），只有清单成员有概念；
- 以后 `scanner_fields.json` 新增 source=local 字段（如抄底指标/某周期），CLI 不改即可用；
- `spark` 是 `shape=series` 的展示列，**只可展示、不可筛选/排序/取值统计**。

池子（2026-12-20 定）：
- `--universe market`（默认）：`rs-history` 里 **rs_rating 非空**的行（只筛有 RS 的票，
  2026-12-18 为 5124 只）作为大股票池；本地字段只对有本地事实的票有值。
- `--universe watchlist`：我们的清单投影 `rs/{date}.json`（有 RS 的清单成员，2026-12-18 为 172 只），
  核心观察池：外部字段 + 本地价格/概念/本地指标齐全；进入 Watchlist 后才观察其他周期。

脚本只负责读快照、调 owner、按 `scanner_expr` 求值、排序、输出；不联网、不写回源数据，
唯一写盘是 `--out` 指定路径（如 `output/scanner/...`）。只出事实与候选行，不下买卖结论。

用法：
  python3 agents/scripts/scanner_action.py --fields
  python3 agents/scripts/scanner_action.py --presets
  python3 agents/scripts/scanner_action.py --dates
  python3 agents/scripts/scanner_action.py --values gicsSector
  python3 agents/scripts/scanner_action.py --preset minervini --limit 20
  python3 agents/scripts/scanner_action.py --where 'rsRating>=90' --where 'stage=2'
  python3 agents/scripts/scanner_action.py --universe watchlist --where 'localPrice>=100'
  python3 agents/scripts/scanner_action.py --universe watchlist --level 4h --where 'localChg>=2' --limit 30
  python3 agents/scripts/scanner_action.py --where 'gicsSector=Technology' --sort perf_3m --limit 30
  python3 agents/scripts/scanner_action.py --symbols AAPL,NVDA --columns symbol,name,concept,rs_rating,localPrice
  python3 agents/scripts/scanner_action.py --expr '{"required":{"conditions":[{"kind":"range","field":"rs_rating","min":90}]}}'
  python3 agents/scripts/scanner_action.py --preset minervini --out output/scanner/minervini.txt
  python3 agents/scripts/scanner_action.py --where 'rsRating>=90' --json

--where 语法（可重复，全部 AND；shell 里含 >= / <= 请加引号）：
  range 字段：FIELD>=N / FIELD<=N / FIELD=N（模型是闭区间，不支持严格 > 或 <）
  boolean 字段：FIELD=true / FIELD=false
  categorical 字段：FIELD=A / FIELD=A,B / FIELD!=A（!= 为排除）
  text 字段：FIELD=文本（子串匹配，大小写不敏感）
  字段名可写 camelCase 或 snake 列名；series 展示列（spark）不可筛选，会报错。
"""
import argparse
import contextlib
import io
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, "..", ".."))
_L1 = os.path.join(_ROOT, "l1-base")
_L2 = os.path.join(_ROOT, "l2-compute")
_TRADING = os.path.join(_ROOT, "l3-analysis", "trading_system")
for _p in (_L1, _L2, _TRADING, os.path.join(_TRADING, "server")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import data_ctx     # noqa: E402  本地事实/清单上下文唯一入口
import l1_out       # noqa: E402  L1 总输出口（快照路径）
import read_model   # noqa: E402  筛选统一行 scanner_row / sort_key / SCANNER_DEFAULT_SORT
import scanner_expr as sx  # noqa: E402  筛选器表达式与字段归一 owner

_CONFIG = os.path.join(_TRADING, "config")
DEFAULT_LIMIT = 50
DEFAULT_UNIVERSE = "market"
DEFAULT_LEVEL = "daily"
IDENTITY_KEYS = ("symbol", "name", "concept", "rs")
_MARKET_COLUMNS = [
    "symbol", "name", "rs_rating", "rs_rating_1m", "rs_rating_3m",
    "rs_rating_12m", "stage", "current_price", "price_change_1d",
    "week_52_high_distance", "perf_week", "perf_3m", "adv_usd",
    "volume_surge", "action_state", "gics_sector",
]
_WATCH_COLUMNS = _MARKET_COLUMNS[:2] + ["concept"] + _MARKET_COLUMNS[2:]
_WHERE_OPS = (">=", "<=", "!=", ">", "<", "=")


# --------------------------------------------------------------------------- 配置 / 文案
def _load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _presets():
    doc = _load_json(os.path.join(_CONFIG, "scanner_presets.json"))
    return doc.get("presets") or []


def _labels():
    return _load_json(os.path.join(_CONFIG, "scanner_labels.json"))


# --------------------------------------------------------------------------- 字段解析
def _is_filterable(rec):
    """可筛选字段：kind 非空且 shape 不是 series（spark 是展示列，不可筛选）。"""
    return bool(rec.get("kind")) and rec.get("shape") != "series"


def _require_filterable(name):
    camel, rec = sx.resolve_field(name)
    if rec is None:
        raise ValueError("未知字段 %r（--fields 查看可用字段）" % name)
    if not _is_filterable(rec):
        raise ValueError("字段 %s 是展示列（shape=series），不可筛选/排序/取值统计" % name)
    return camel, rec


def _local_columns():
    return sorted({rec["column"] for rec in sx.fields().values()
                   if rec.get("source") == "local" and _is_filterable(rec)})


# --------------------------------------------------------------------------- 快照 / 统一行
def _dates_of(dirpath):
    if not os.path.isdir(dirpath):
        return []
    out = []
    for name in os.listdir(dirpath):
        if not name.endswith(".json") or name.startswith("_") or name.endswith(".meta.json"):
            continue
        out.append(name[:-5])
    return sorted(out)


def _resolve_date(arg, universe):
    dates = _dates_of(l1_out.rs_history_dir() if universe == "market" else l1_out.rs_dir())
    if not dates:
        if universe == "market":
            raise ValueError("rs-history 目录没有原始快照；先跑 "
                             "python3 agents/scripts/download_rs_history.py --days 30")
        raise ValueError("rs/ 目录没有清单投影快照；先跑 download_rs_history.py --rebuild")
    if arg:
        if arg not in dates:
            raise ValueError("没有 %s 的 %s 快照（--dates 查看已有日期）"
                             % (arg, "rs-history" if universe == "market" else "rs/"))
        return arg
    return dates[-1]


def _load_rows(args):
    """构建筛选行。唯一行构造走 read_model.scanner_row(ctx, sym, full, level)。"""
    ctx = data_ctx.RoundContext()
    if args.universe == "watchlist":
        date = _resolve_date(args.date, "watchlist")
        path = l1_out.rs_path(date)
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
        by_symbol = doc.get("bySymbol") or {}
        rows = []
        for sym in ctx.watch_symbols:
            rec = by_symbol.get(sym)
            if not isinstance(rec, dict):
                continue
            full = rec.get("full")
            if not isinstance(full, dict):
                continue
            row = read_model.scanner_row(ctx, sym, full, level=args.level)
            row["rs"] = rec.get("rs")
            rows.append(row)
        meta = {
            "universe": "watchlist",
            "asOf": doc.get("date") or date,
            "path": path,
            "scanned": len(ctx.watch_symbols),
            "poolRows": len(rows),
            "rsUniverse": doc.get("universe"),
            "level": args.level,
        }
        return meta, rows

    date = _resolve_date(args.date, "market")
    path = l1_out.rs_history_path(date)
    if not os.path.exists(path):
        raise ValueError("快照文件不存在：%s" % path)
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    cols = doc.get("columns") or []
    raw = doc.get("rows") or []
    if not cols:
        raise ValueError("快照缺 columns，无法解析：%s" % path)
    rows = []
    for vals in raw:
        full = dict(zip(cols, vals))
        if full.get("rs_rating") is None:
            continue                    # 只筛有 RS 的票（大股票池）
        sym = full.get("symbol")
        if isinstance(sym, str) and sym and not sym.startswith("US."):
            sym = "US." + sym
        rows.append(read_model.scanner_row(ctx, sym, full, level=args.level))
    meta = {
        "universe": "market",
        "asOf": doc.get("as_of_date") or date,
        "path": path,
        "allRows": len(raw),
        "poolRows": len(rows),
        "rsUniverse": (raw[0][cols.index("rs_universe_size")]
                       if raw and "rs_universe_size" in cols else None),
        "level": args.level,
    }
    return meta, rows


# --------------------------------------------------------------------------- 显示辅助
def _num_text(value):
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _describe_condition(cond):
    kind = cond.get("kind")
    field = cond.get("field")
    if kind == "range":
        lo, hi = cond.get("min"), cond.get("max")
        if lo is not None and hi is not None and lo == hi:
            return "%s=%s" % (field, _num_text(lo))
        if lo is not None and hi is None:
            return "%s>=%s" % (field, _num_text(lo))
        if lo is None and hi is not None:
            return "%s<=%s" % (field, _num_text(hi))
        return "%s[%s..%s]" % (field, _num_text(lo), _num_text(hi))
    if kind == "boolean":
        return "%s=%s" % (field, "true" if cond.get("value") else "false")
    if kind == "categorical":
        op = "!=" if cond.get("mode") == "exclude" else "="
        return "%s%s%s" % (field, op, ",".join(str(v) for v in (cond.get("values") or [])))
    if kind == "text":
        return "%s~%s" % (field, cond.get("pattern"))
    return json.dumps(cond, ensure_ascii=False)


def _describe_expression(expr):
    parts = []
    req = (expr or {}).get("required") or {}
    if isinstance(req, dict):
        for raw in req.get("conditions") or []:
            c = sx.condition_from_frontend(raw)
            if c is not None:
                parts.append(_describe_condition(raw))
    for g in (expr or {}).get("groups") or []:
        if not isinstance(g, dict) or not g.get("enabled", True):
            continue
        join = g.get("match", "all")
        sub = []
        for raw in g.get("conditions") or []:
            c = sx.condition_from_frontend(raw)
            if c is not None:
                sub.append(_describe_condition(raw))
        parts.append("(%s)" % (" & " if join == "all" else " | ").join(sub))
    join_top = (expr or {}).get("group_join", "any")
    if (expr or {}).get("groups"):
        return (" & " if join_top == "all" else " | ").join(parts)
    return "; ".join(parts)


def _expression_fields(expr):
    """表达式里出现的字段（camel 或 snake），供识别是否用本地字段。"""
    names = []
    for src in ((expr or {}).get("required") or {}, ):
        if isinstance(src, dict):
            for raw in (src.get("conditions") or []):
                if isinstance(raw, dict) and raw.get("field"):
                    names.append(raw.get("field"))
    for g in (expr or {}).get("groups") or []:
        if isinstance(g, dict):
            for raw in (g.get("conditions") or []):
                if isinstance(raw, dict) and raw.get("field"):
                    names.append(raw.get("field"))
    return names


def _uses_local_field(expr, col_specs):
    local_cols = set(_local_columns())
    if not local_cols:
        return False
    for name in _expression_fields(expr):
        _camel, rec = sx.resolve_field(name)
        if rec is not None and rec.get("source") == "local":
            return True
    for _key, col in col_specs:
        if col in local_cols:
            return True
    return False


def _cell_text(value):
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        if value != value:
            return "—"
        if value.is_integer():
            return str(int(value))
        return ("%.2f" % value).rstrip("0").rstrip(".")
    if isinstance(value, (list, tuple)):
        return "、".join(_cell_text(v) for v in value) if value else "—"
    return str(value)


def _print_table(col_specs, rows):
    headers = [key for key, _col in col_specs]
    data = [[_cell_text(r.get(col)) for _key, col in col_specs] for r in rows]
    widths = []
    for i, h in enumerate(headers):
        w = len(h)
        for row in data:
            if len(row[i]) > w:
                w = len(row[i])
        widths.append(w)
    def _line(vals):
        return "  ".join(vals[i].ljust(widths[i]) for i in range(len(headers)))
    print(_line(headers))
    print("  ".join("-" * w for w in widths))
    for row in data:
        print(_line(row))


def _local_covered(rows):
    cols = _local_columns()
    if not cols:
        return 0
    return sum(1 for r in rows if any(r.get(c) is not None for c in cols))


# --------------------------------------------------------------------------- 信息模式
def _print_fields(labels):
    fs = sx.fields()
    lab_fields = labels.get("fields") or {}
    groups_cn = labels.get("groups") or {}
    print("筛选字段（共 %d；camelCase 与 column 均可用于 --where/--expr/--columns）" % len(fs))
    print("%-24s %-34s %-11s %-10s %-12s %-10s %s"
          % ("camelCase", "column", "kind", "source", "group", "可筛选", "中文"))
    for camel in sorted(fs, key=lambda k: ((fs[k].get("group") or ""), k)):
        rec = fs[camel]
        print("%-24s %-34s %-11s %-10s %-12s %-10s %s" % (
            camel,
            rec.get("column") or "—",
            rec.get("kind") or "—",
            rec.get("source") or "external",
            groups_cn.get(rec.get("group") or "", rec.get("group") or "—"),
            "是" if _is_filterable(rec) else "否(展示)",
            lab_fields.get(camel, camel),
        ))
    local = sorted(k for k, r in fs.items() if r.get("source") == "local")
    if local:
        print("\n本地字段（source=local，来自 ctx.facts(level=--level)，有数据才有值，缺值显示 —）：%s"
              % ", ".join(local))
    print("\n注意：shape=series 的展示列（如 spark 折线数组）不可筛选/排序/取值统计。")
    print("缺失值策略（沿用 scanner_expr）：range / boolean / categorical include 缺值不命中；"
          "categorical exclude 缺值命中；text 缺值不命中。")


def _print_presets(labels):
    presets = _presets()
    preset_cn = labels.get("preset") or {}
    print("筛选预设（共 %d；来源 config/scanner_presets.json）" % len(presets))
    for p in presets:
        pid = p.get("id")
        print("\n[%s] %s · sort_by=%s %s"
              % (pid, preset_cn.get(pid, p.get("name") or pid),
                 p.get("sort_by") or read_model.SCANNER_DEFAULT_SORT,
                 p.get("sort_order") or "desc"))
        if p.get("description"):
            print("  %s" % p.get("description"))
        expr = sx.filters_to_expression(p.get("filters"))
        print("  条件: %s" % (_describe_expression(expr) or "无"))


def _print_dates(universe):
    dates = _dates_of(l1_out.rs_history_dir() if universe == "market" else l1_out.rs_dir())
    label = "rs-history" if universe == "market" else "rs/ 清单投影"
    if not dates:
        print("(没有 %s 快照)" % label)
        return
    print("%s 快照日期（%d 天）：" % (label, len(dates)))
    for d in dates:
        print("  %s" % d)
    print("最新: %s" % dates[-1])


def _print_values(field, rows, meta):
    if field in ("concept", "symbol", "name"):
        col = field
    else:
        _camel, rec = _require_filterable(field)
        col = rec["column"]
    counts = {}
    for r in rows:
        v = r.get(col)
        if v is None:
            key = "(空值)"
        elif isinstance(v, bool):
            key = "true" if v else "false"
        elif isinstance(v, (list, tuple)):
            key = "、".join(str(x) for x in v) if v else "(空值)"
        elif isinstance(v, dict):
            key = json.dumps(v, ensure_ascii=False)
        else:
            key = str(v)
        counts[key] = counts.get(key, 0) + 1
    ordered = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    title = field if field in ("concept", "symbol", "name") else "%s（column=%s）" % (field, col)
    print("字段 %s 取值分布 · universe=%s · 快照 %s · %d 行"
          % (title, meta["universe"], meta["asOf"], len(rows)))
    for key, n in ordered[:40]:
        print("  %-48s %6d" % (key, n))
    if len(ordered) > 40:
        print("  ... 其余 %d 种取值省略（只列前 40）" % (len(ordered) - 40))


# --------------------------------------------------------------------------- 条件构造
def _parse_where(spec):
    hit_op, hit_idx = None, -1
    for op in _WHERE_OPS:
        idx = spec.find(op)
        if idx != -1 and (hit_op is None or idx < hit_idx):
            hit_op, hit_idx = op, idx
    if hit_op is None:
        raise ValueError("--where 格式应为 FIELD>=N / FIELD<=N / FIELD=VALUE / FIELD!=VALUE：%r" % spec)
    name = spec[:hit_idx].strip()
    val = spec[hit_idx + len(hit_op):].strip()
    if not name or not val:
        raise ValueError("--where 条件缺字段或值：%r" % spec)
    _camel, rec = _require_filterable(name)
    col = rec["column"]
    kind = rec.get("kind")
    if kind == "range":
        if hit_op not in (">=", "<=", "="):
            raise ValueError("数值字段 %s 只支持 >= / <= / =（表达式是闭区间）：%r" % (name, spec))
        try:
            num = float(val)
        except ValueError:
            raise ValueError("数值字段 %s 的值不是数字：%r" % (name, val))
        if hit_op == "=":
            return {"kind": "range", "field": col, "min": num, "max": num}
        if hit_op == ">=":
            return {"kind": "range", "field": col, "min": num, "max": None}
        return {"kind": "range", "field": col, "min": None, "max": num}
    if kind == "boolean":
        if hit_op != "=":
            raise ValueError("布尔字段 %s 只支持 =true / =false：%r" % (name, spec))
        low = val.casefold()
        if low == "true":
            want = True
        elif low == "false":
            want = False
        else:
            raise ValueError("布尔字段 %s 只能写 true / false：%r" % (name, val))
        return {"kind": "boolean", "field": col, "value": want}
    if kind == "categorical":
        vals = [x.strip() for x in val.split(",") if x.strip()]
        if not vals:
            raise ValueError("分类字段 %s 缺少取值：%r" % (name, spec))
        if hit_op in ("=", "!="):
            return {"kind": "categorical", "field": col, "values": vals,
                    "mode": "exclude" if hit_op == "!=" else "include"}
        raise ValueError("分类字段 %s 只支持 = / !=（多个值用逗号分隔）" % name)
    if kind == "text":
        if hit_op != "=":
            raise ValueError("文本字段 %s 只支持 =（子串匹配）：%r" % (name, spec))
        return {"kind": "text", "field": col, "pattern": val}
    raise ValueError("字段 %s 类型未知：%r" % (name, rec.get("kind")))


def _load_expression(arg):
    text = arg
    if arg.startswith("@"):
        with open(arg[1:], encoding="utf-8") as f:
            text = f.read()
    try:
        expr = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError("--expr 不是合法 JSON：%s" % exc)
    if not isinstance(expr, dict):
        raise ValueError("--expr 必须是 JSON 对象（canonical expression）")
    cond_sources = []
    req = expr.get("required")
    if isinstance(req, dict):
        cond_sources.extend(req.get("conditions") or [])
    for g in expr.get("groups") or []:
        if isinstance(g, dict):
            cond_sources.extend(g.get("conditions") or [])
    bad = []
    for raw in cond_sources:
        if not isinstance(raw, dict):
            bad.append(str(raw))
            continue
        field = raw.get("field")
        _camel, rec = sx.resolve_field(field)
        if rec is None:
            bad.append(str(field))
            continue
        if not _is_filterable(rec):
            bad.append("%s(展示列不可筛选)" % field)
            continue
        if sx.condition_from_frontend(raw) is None:
            bad.append("%s(条件无效)" % field)
    if bad:
        raise ValueError("--expr 有未知/不可用字段或无效条件：%s" % ", ".join(bad))
    return expr


def _build_expression(args, presets):
    if args.expr is not None and (args.preset or args.where):
        raise ValueError("--expr 不能与 --preset / --where 混用（表达式已含完整条件）")
    preset = None
    if args.expr is not None:
        return _load_expression(args.expr), None
    if args.preset:
        preset = next((p for p in presets if p.get("id") == args.preset), None)
        if preset is None:
            raise ValueError("未知预设 %r（--presets 查看）" % args.preset)
        expr = sx.filters_to_expression(preset.get("filters"))
    else:
        expr = sx.empty_expression()
    extra = [_parse_where(w) for w in args.where]
    if extra:
        expr = dict(expr)
        req = dict(expr.get("required") or {})
        req["conditions"] = list(req.get("conditions") or []) + extra
        expr["required"] = req
    return expr, preset


# --------------------------------------------------------------------------- 列 / 排序
def _resolve_column_spec(token):
    t = token.strip()
    if t == "company_name":
        t = "name"                      # 身份列 name 的别名
    if t in IDENTITY_KEYS:
        return t, t
    _camel, rec = sx.resolve_field(t)
    if rec is not None:
        return rec["column"], rec["column"]
    raise ValueError("未知列 %r（--fields 查看筛选字段；身份列 symbol/name/concept/rs 可直接用）" % token)


def _resolve_columns(arg, universe):
    if not arg:
        tokens = _WATCH_COLUMNS if universe == "watchlist" else _MARKET_COLUMNS
    else:
        tokens = [x.strip() for x in arg.split(",") if x.strip()]
        if not tokens:
            raise ValueError("--columns 不能为空")
    out = []
    seen = set()
    for tok in tokens:
        key, col = _resolve_column_spec(tok)
        if key in seen:
            continue
        seen.add(key)
        out.append((key, col))
    return out


def _resolve_sort_column(field):
    if field == "company_name":
        field = "name"
    if field in IDENTITY_KEYS:
        return field
    _camel, rec = sx.resolve_field(field)
    if rec is None:
        raise ValueError("未知排序字段 %r（--fields 查看字段表）" % field)
    if not _is_filterable(rec):
        raise ValueError("排序字段 %r 是展示列（shape=series），不可排序" % field)
    return rec["column"]


# --------------------------------------------------------------------------- 主流程
def dispatch(args):
    labels = _labels()
    if args.fields:
        _print_fields(labels)
        return
    if args.presets:
        _print_presets(labels)
        return
    if args.dates:
        _print_dates(args.universe)
        return

    if args.limit < 0:
        raise ValueError("--limit 不能为负（0 表示全部）")
    presets = _presets()
    expr, preset = _build_expression(args, presets)
    meta, rows = _load_rows(args)

    if args.values:
        _print_values(args.values, rows, meta)
        return

    scope = rows
    symbols_note = None
    if args.symbols:
        wanted = set()
        for tok in args.symbols.split(","):
            t = tok.strip().upper()
            if not t:
                continue
            wanted.add(t if t.startswith("US.") else "US." + t)
        scope = [r for r in rows if r.get("symbol") in wanted]
        symbols_note = "限定代码: %s（%d 只 -> 池内命中 %d 行）" % (
            ", ".join(sorted(wanted)), len(wanted), len(scope))

    matched = [r for r in scope if sx.evaluate_from_expression(r, expr)]

    sort_field = args.sort_by or (preset or {}).get("sort_by") or read_model.SCANNER_DEFAULT_SORT
    sort_col = _resolve_sort_column(sort_field)
    order = args.order or (preset or {}).get("sort_order") or "desc"
    desc = order == "desc"
    matched.sort(key=lambda r: read_model.sort_key(r.get(sort_col), desc))

    col_specs = _resolve_columns(args.columns, args.universe)
    shown = matched if args.limit == 0 else matched[:args.limit]

    conds_text = _describe_expression(expr) or "无"
    local_used = _uses_local_field(expr, col_specs)
    local_cov = _local_covered(rows)

    if args.json:
        payload = {
            "asOf": meta["asOf"],
            "source": meta["path"],
            "universe": meta["universe"],
            "level": meta["level"],
            "rowsTotal": meta.get("allRows", meta.get("scanned", meta["poolRows"])),
            "poolRows": meta["poolRows"],
            "rsUniverse": meta.get("rsUniverse"),
            "localCovered": local_cov,
            "scope": len(scope),
            "matched": len(matched),
            "returned": len(shown),
            "preset": args.preset,
            "conditions": conds_text,
            "sort": {"by": sort_col, "order": order},
            "columns": [key for key, _col in col_specs],
            "rows": [{key: r.get(col) for key, col in col_specs} for r in shown],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return

    print("股票筛选器事实表（统一行 = 外部快照 + 本地 ctx.facts / ctx.concept_of；只出事实，不判断）")
    print("数据日期: %s · 来源: %s" % (meta["asOf"], meta["path"]))
    if meta["universe"] == "market":
        print("范围: 全市场 RS 池（rs_rating 非空）· 全池 %d 行 → RS 池 %d 行（无 RS 不参与）"
              % (meta.get("allRows", 0), meta["poolRows"]))
    else:
        print("范围: Watchlist 核心观察池（rs/ 清单投影）· 清单成员 %d 只 → 有 RS 投影 %d 行"
              % (meta.get("scanned", 0), meta["poolRows"]))
    print("本地数据: level=%s · 本地字段覆盖 %d / %d 行（有本地事实才有值，缺值显示 —）"
          % (args.level, local_cov, len(rows)))
    if symbols_note:
        print(symbols_note)
    if preset:
        preset_cn = (labels.get("preset") or {}).get(args.preset)
        print("预设: %s%s" % (args.preset, "（%s）" % preset_cn if preset_cn else ""))
    print("条件: %s%s" % (conds_text, "（含本地字段）" if local_used else ""))
    print("排序: %s %s" % (sort_col, order))
    if args.limit and len(matched) > args.limit:
        print("命中: %d / %d · 显示前 %d" % (len(matched), len(scope), len(shown)))
    else:
        print("命中: %d / %d" % (len(matched), len(scope)))
    print("（空值显示 —，不填 0；字段口径见 --fields，取值分布见 --values FIELD）")
    print()
    _print_table(col_specs, shown)


def _build_parser():
    ap = argparse.ArgumentParser(
        description="股票筛选器事实查询（统一行 owner = read_model.scanner_row；只读附属工具）")
    ap.add_argument("--universe", choices=["market", "watchlist"], default=DEFAULT_UNIVERSE,
                    help="market=全市场 RS 池（有 rs_rating 的票，默认）；watchlist=清单投影（核心观察池）")
    ap.add_argument("--date", help="快照日期 YYYY-MM-DD，默认最新一期")
    ap.add_argument("--level", default=DEFAULT_LEVEL,
                    help="本地事实周期（传给 ctx.facts），默认 daily")
    ap.add_argument("--preset", help="预设 id（--presets 查看）")
    ap.add_argument("--where", action="append", default=[],
                    help="条件 FIELD>=N / FIELD<=N / FIELD=V / FIELD!=V，可重复（全部 AND；含 >= 请加引号）")
    ap.add_argument("--expr", help="canonical 表达式 JSON；以 @ 开头从文件读")
    ap.add_argument("--symbols", help="限定代码，逗号分隔（US.AAPL 或 AAPL 均可）")
    ap.add_argument("--sort", dest="sort_by", help="排序字段（camelCase 或 column）；默认预设 sort_by 或 rs_rating")
    ap.add_argument("--order", choices=["asc", "desc"], help="排序方向，默认 desc")
    ap.add_argument("--limit", type=int, default=DEFAULT_LIMIT,
                    help="最多显示几行（默认 %d；0=全部）" % DEFAULT_LIMIT)
    ap.add_argument("--columns", help="展示列，逗号分隔（camelCase / column / symbol,name,concept,rs）")
    ap.add_argument("--json", action="store_true", help="输出 JSON（元信息 + 命中行原始值）")
    ap.add_argument("--out", help="把完整结果写入文件，屏幕只回显一行路径")
    ap.add_argument("--fields", action="store_true", help="列出全部字段、来源与可筛选标记")
    ap.add_argument("--presets", action="store_true", help="列出全部预设")
    ap.add_argument("--dates", action="store_true", help="列出当前 universe 的可用快照日期")
    ap.add_argument("--values", metavar="FIELD", help="列出某字段在池中的取值分布（不可筛选列会报错）")
    return ap


def main(argv=None):
    args = _build_parser().parse_args(argv)
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            dispatch(args)
    except ValueError as exc:
        print("!! %s" % exc, file=sys.stderr)
        return 1
    text = buf.getvalue()
    if args.out:
        path = os.path.abspath(args.out)
        parent = os.path.dirname(path)
        if parent and not os.path.isdir(parent):
            os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        print("完整结果已写入 %s (%d 字节)" % (path, len(text)))
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
