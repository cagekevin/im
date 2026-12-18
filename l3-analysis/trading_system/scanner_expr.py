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
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
_FIELDS_PATH = os.path.join(_HERE, "config", "scanner_fields.json")


def _fields():
    with open(_FIELDS_PATH, encoding="utf-8") as f:
        return json.load(f)["fields"]


def column_of(camel):
    """camelCase 字段名 → full 里的真实列名。未知字段返回 None（不猜）。"""
    rec = _fields().get(camel)
    return rec["column"] if rec else None


def kind_of(camel):
    """字段类型 range/categorical/boolean/text。未知返回 None。"""
    rec = _fields().get(camel)
    return rec["kind"] if rec else None


def _value(row, column):
    """从 full 行取值；price 特例取 current_price。"""
    if column == "price":
        return row.get("current_price")
    return row.get(column)


def _match_condition(row, cond):
    """求值一个条件（已映射为真列名）。缺失值策略照搬对方。"""
    kind = cond.get("kind")
    col = cond.get("column")
    value = _value(row, col)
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


def normalize_condition(camel_field, kind_hint, raw):
    """把一个扁平/表达式条件转成规范条件 {kind, column, ...}。

    camel_field: 对方字段名（camelCase）
    kind_hint:   'range'/'boolean'/'categorical'/'text'，None 时按字段表推断
    raw:         range={"min":..,"max":..} / bool=True/False / categorical=[..] / text=str
    """
    col = column_of(camel_field)
    if col is None:
        return None                      # 未知字段：不猜，忽略
    kind = kind_hint or kind_of(camel_field)
    if kind == "range":
        if not isinstance(raw, dict):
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


def legacy_to_conditions(filters):
    """扁平 filters（预设的 filters，或用户自定义扁平条件）→ 条件列表。

    按字段类型表推断每个 key 的条件类型：
    - range: 值是 {"min","max"} dict 或标量（stage）
    - boolean: 值是 True/False
    - categorical: 值是 list 或 {"values":[...],"mode":..}
    - 特例 minVolume（金额）已在字段表映射到 adv_usd；price→current_price
    """
    out = []
    for key, raw in (filters or {}).items():
        if raw is None:
            continue
        kind = kind_of(key)
        cond = normalize_condition(key, kind, raw)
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


def evaluate_flat(row, filters):
    """便捷入口：扁平 filters 直接求值（预设用）。"""
    return evaluate_expression(row, legacy_to_conditions(filters))
