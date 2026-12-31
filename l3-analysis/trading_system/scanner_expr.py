"""股票筛选器：表达式条件模型与求值（照搬对方 stock-screener 的口径）。

来源（2026-12-19 搬运，逻辑等价、代码重写为本项目风格）：
- backend/app/domain/scanning/filter_expression_evaluator.py
- backend/app/domain/scanning/legacy_filter_expression.py
- frontend/src/features/scan/scanFilterFields.json（字段映射）

两种输入：
- 预设的扁平 filters（camelCase，如 {"rsRating":{"min":90},"stage":2,"vcpDetected":True}）
- 用户的表达式树（required + groups，any/all 组合）

字段用 camelCase 传入，按 config/scanner_fields.json 映射到 rs/ 投影 `full` 里的
snake_case 真实列名。缺失值策略照搬对方：Range 缺值=false、Categorical include
缺值=false、exclude 缺值=true、Boolean 必须匹配、Text 子串匹配（大小写不敏感）。

这是纯函数模块，不读盘、不判断业务，只做"给定一行数据和条件，是否命中"。
"""
import json
import math
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
_FIELDS_PATH = os.path.join(_HERE, "config", "scanner_fields.json")


def load_fields():
    """从 config/scanner_fields.json 读一份字段表。**不做进程缓存**；
    请求路径由 `RoundContext.scanner_config` 一次读取并传入 `fields_doc`。"""
    with open(_FIELDS_PATH, encoding="utf-8") as f:
        return json.load(f)["fields"]


def fields():
    """直接调用的字段表入口（读一次、无缓存）。请求路径应传 `fields_doc` 快照。"""
    return load_fields()


def resolve_field(name, fields_doc=None):
    """字段名（camelCase 或 snake 真列名）→ (camelCase 字段名, 字段记录)；未知返回 (None, None)。"""
    if not isinstance(name, str):
        return None, None
    all_fields = fields_doc if fields_doc is not None else load_fields()
    rec = all_fields.get(name)
    if rec is not None:
        return name, rec
    for camel, r in all_fields.items():
        if r.get("column") == name:
            return camel, r
    return None, None


def resolve_column(name, fields_doc=None):
    """字段名（camelCase 或 snake 真列名）→ full 里的真实列名。未知返回 None（不猜）。"""
    _camel, rec = resolve_field(name, fields_doc)
    return rec["column"] if rec else None


def column_of(camel, fields_doc=None):
    """camelCase 字段名 → full 里的真实列名。未知字段返回 None（不猜）。"""
    rec = (fields_doc if fields_doc is not None else load_fields()).get(camel)
    return rec["column"] if rec else None


def kind_of(camel, fields_doc=None):
    """字段类型 range/categorical/boolean/text。未知返回 None。"""
    rec = (fields_doc if fields_doc is not None else load_fields()).get(camel)
    return rec["kind"] if rec else None


def row_value(row, column):
    """从 full 行取值；字段特例对齐对方 filter_expression_evaluator._row_value。"""
    if column == "listing_aware_volume":
        if row.get("scan_mode") == "listing_only":
            return math.inf
        return row.get("volume")
    if column == "listing_search":
        return ("%s %s" % (row.get("symbol", ""), row.get("company_name") or row.get("name") or "")).strip()
    if column == "price":
        return row.get("price", row.get("current_price"))
    return row.get(column)


def _condition_value(row, cond):
    """条件取值：缠论等带周期的条件按条件自己的周期取 row['_levels'][周期] 的值，其余取行值。"""
    col = cond.get("column")
    level = cond.get("level")
    if level:
        by_level = row.get("_levels")
        values = by_level.get(level) if isinstance(by_level, dict) else None
        return values.get(col) if isinstance(values, dict) else None
    return row_value(row, col)


def _match_condition(row, cond):
    """求值一个条件（已映射为真列名）。缺失值策略照搬对方。"""
    kind = cond.get("kind")
    value = _condition_value(row, cond)
    if kind == "range":
        if value is None:
            return False
        lo, hi = cond.get("min"), cond.get("max")
        try:
            if lo is not None and value < lo:
                return False
            if hi is not None and value > hi:
                return False
        except TypeError:
            return False
        return True
    if kind == "categorical":
        vals = cond.get("values") or []
        mode = cond.get("mode", "include")
        if mode == "exclude":
            return value is None or value not in vals
        return value is not None and value in vals
    if kind == "boolean":
        want = cond.get("value")
        if isinstance(value, bool):
            return value is want
        if value in (0, 1):
            return bool(value) is want
        return False
    if kind == "text":
        pat = str(cond.get("pattern") or "").casefold()
        return value is not None and pat in str(value).casefold()
    return False


def normalize_condition(camel_field, kind_hint, raw, fields_doc=None):
    """把一个扁平/表达式条件转成规范条件 {kind, column, ...}。

    camel_field: 对方字段名（camelCase）
    kind_hint:   'range'/'boolean'/'categorical'/'text'，None 时按字段表推断
    raw:         range={"min":..,"max":..} / bool=True/False / categorical=[..] / text=str
    """
    col = column_of(camel_field, fields_doc)
    if col is None:
        return None                      # 未知字段：不猜，忽略
    kind = kind_hint or kind_of(camel_field, fields_doc)
    if kind == "range":
        if not isinstance(raw, dict):
            if camel_field == "minVolume":
                # 对方 legacy_filters_to_expression：minVolume 标量是下限（volume >= N）
                return {"kind": "range", "column": col, "min": raw, "max": None}
            # stage 这种标量也当 range（等于）
            return {"kind": "range", "column": col, "min": raw, "max": raw}
        return {"kind": "range", "column": col,
                "min": raw.get("min"), "max": raw.get("max")}
    if kind == "boolean":
        if not isinstance(raw, bool):
            return None
        return {"kind": "boolean", "column": col, "value": raw}
    if kind == "categorical":
        vals = raw if isinstance(raw, list) else [raw]
        mode = "include"
        if isinstance(raw, dict):
            vals = raw.get("values") or []
            mode = raw.get("mode", "include")
        return {"kind": "categorical", "column": col,
                "values": [str(v) for v in vals], "mode": mode}
    if kind == "text":
        return {"kind": "text", "column": col, "pattern": str(raw)}
    return None


def legacy_to_conditions(filters, fields_doc=None):
    """扁平 filters（预设的 filters，或用户自定义扁平条件）→ 条件列表。

    按字段类型表推断每个 key 的条件类型：
    - range: 值是 {"min","max"} dict 或标量（stage 为等于；minVolume 为下限，对齐对方 legacy 口径）
    - boolean: 值是 True/False
    - categorical: 值是 list 或 {"values":[...],"mode":..}
    - 特例 minVolume 已在字段表映射到 volume；price→current_price
    """
    out = []
    for key, raw in (filters or {}).items():
        if raw is None:
            continue
        kind = kind_of(key, fields_doc)
        cond = normalize_condition(key, kind, raw, fields_doc)
        if cond is not None:
            out.append(cond)
    return out


def evaluate_expression(row, required, groups=None, group_join="any"):
    """求值表达式：required 全满足，且 groups 按 any/all 组合。

    required: 条件列表（扁平 filters 转来的）
    groups:   [{"match":"any"|"all","conditions":[...]}, ...]（用户分组）
    group_join: "any"|"all"，组之间的组合方式
    """
    if not all(_match_condition(row, c) for c in (required or [])):
        return False
    gs = [g for g in (groups or []) if g.get("enabled", True)]
    if not gs:
        return True
    results = []
    for g in gs:
        cs = g.get("conditions") or []
        match = g.get("match", "all")
        results.append(all(_match_condition(row, c) for c in cs)
                       if match == "all"
                       else any(_match_condition(row, c) for c in cs))
    return all(results) if group_join == "all" else any(results)


def evaluate_flat(row, filters, fields_doc=None):
    """便捷入口：扁平 filters 直接求值（预设用）。"""
    return evaluate_expression(row, legacy_to_conditions(filters, fields_doc))


# --- canonical expression（对方 shape：required group + group_join + groups） ---
# 前端只传 canonical expression；这里负责转成内部 {kind,column,...} 条件。
# 字段表只有一份（scanner_fields.json），不因两种 shape 复制第二份。

def condition_from_frontend(raw, fields_doc=None):
    """前端 canonical condition（field=snake 真列名）→ 内部 {kind,column,...}。

    未知字段返回 None（不猜、忽略），缺值策略与 normalize_condition 一致。
    带周期字段（字段表 leveled=true，仅缠论）保留条件自己的 level；其余字段忽略 level。
    """
    if not isinstance(raw, dict):
        return None
    kind = raw.get("kind")
    field = raw.get("field")
    if not isinstance(field, str):
        return None
    # camelCase 与 snake 真列名都走 resolve_field；未知字段返回 None（不猜、不静默放行）。
    camel, rec = resolve_field(field, fields_doc)
    if rec is None:
        return None
    col = rec["column"]
    out = None
    if kind == "range":
        out = {"kind": "range", "column": col,
               "min": raw.get("min"), "max": raw.get("max")}
    elif kind == "categorical":
        vals = raw.get("values") or []
        out = {"kind": "categorical", "column": col,
               "values": [str(v) for v in vals],
               "mode": raw.get("mode", "include")}
    elif kind == "boolean":
        want = raw.get("value")
        if isinstance(want, bool):
            out = {"kind": "boolean", "column": col, "value": want}
    elif kind == "text":
        out = {"kind": "text", "column": col, "pattern": str(raw.get("pattern") or "")}
    if out is not None and rec.get("leveled") and isinstance(raw.get("level"), str) and raw["level"]:
        out["level"] = raw["level"]
    return out


def expression_required_conditions(expression, fields_doc=None):
    """从 canonical expression 取 required 条件（已归一为内部 shape）。"""
    if not isinstance(expression, dict):
        return []
    req = expression.get("required")
    conds = (req or {}).get("conditions") if isinstance(req, dict) else None
    out = []
    for raw in (conds or []):
        c = condition_from_frontend(raw, fields_doc)
        if c is not None:
            out.append(c)
    return out


def expression_groups(expression, fields_doc=None):
    """从 canonical expression 取 groups（已归一为内部 shape）。"""
    if not isinstance(expression, dict):
        return []
    out = []
    for g in (expression.get("groups") or []):
        if not isinstance(g, dict):
            continue
        conds = []
        for raw in (g.get("conditions") or []):
            c = condition_from_frontend(raw, fields_doc)
            if c is not None:
                conds.append(c)
        out.append({"match": g.get("match", "all"),
                    "enabled": g.get("enabled", True),
                    "conditions": conds})
    return out



def evaluate_with_coverage(row, expression, fields_doc=None):
    """返回 (命中, 可判定)。缺字段时保留未知，组合条件按逻辑短路。"""
    def combine(values, mode):
        if mode == "any":
            return True if True in values else None if None in values else False
        return False if False in values else None if None in values else True

    def check(cond):
        return None if _condition_value(row, cond) is None else _match_condition(row, cond)

    required = [check(c) for c in expression_required_conditions(expression, fields_doc)]
    groups = [combine([check(c) for c in g["conditions"]], g["match"])
              for g in expression_groups(expression, fields_doc) if g["enabled"]]
    value = combine(required, "all")
    if groups:
        value = combine([value, combine(groups, (expression or {}).get("group_join", "any"))], "all")
    return value is True, value is not None

def evaluate_from_expression(row, expression, fields_doc=None):
    """对一行数据求值 canonical expression（required + groups + group_join）。"""
    required = expression_required_conditions(expression, fields_doc)
    groups = expression_groups(expression, fields_doc)
    join = (expression or {}).get("group_join", "any") if isinstance(expression, dict) else "any"
    return evaluate_expression(row, required, groups, join)


def _condition_to_frontend(cond):
    """内部 {kind,column,...} 条件 → 前端 canonical condition（field=真列名）。"""
    out = {"kind": cond["kind"], "field": cond["column"]}
    for key in ("min", "max", "values", "mode", "value", "pattern", "level"):
        if key in cond:
            out[key] = cond[key]
    return out


def filters_to_expression(filters, fields_doc=None):
    """预设扁平 filters（camelCase）→ canonical expression（对方 shape，field=真列名）。

    用 legacy_to_conditions 走字段表映射得到内部条件，再翻成前端 shape。
    required.enabled 恒 True；groups 空、group_join=any（预设只用 required）。
    """
    conds = [_condition_to_frontend(c) for c in legacy_to_conditions(filters, fields_doc)]
    return {
        "expression_version": 1,
        "required": {"id": "required", "name": "Always require", "match": "all",
                     "enabled": True, "conditions": conds},
        "group_join": "any",
        "groups": [],
    }


def empty_expression():
    """不筛选的空表达式。"""
    return {"expression_version": 1,
            "required": {"id": "required", "name": "Always require", "match": "all",
                         "enabled": True, "conditions": []},
            "group_join": "any", "groups": []}
