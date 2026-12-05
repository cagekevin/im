"""L1 基础数据层公共模块：读配置、生成统一记录、契约校验、落盘。不做判断。

契约说明：
- FIELDS 是架构契约常量（8 字段固定），写死以保证统一——它不是"可配置项"。
- 易变的枚举字典（source/field 取值）留在 rules/统一数据格式.md，不内联。
"""
import json
import os

def _find_root():
    """从当前文件向上找根目录（含 AGENTS.md 或 三层架构.md 的那层）。"""
    d = os.path.dirname(os.path.abspath(__file__))
    while d != os.path.dirname(d):
        if os.path.exists(os.path.join(d, "AGENTS.md")) and os.path.isdir(os.path.join(d, "governance")):
            return d
        d = os.path.dirname(d)
    return os.path.dirname(os.path.abspath(__file__))

ROOT = _find_root()
CONFIG = os.path.join(ROOT, "rules", "config", "数据源符号配置.md")
# 路径从 L1 的总输出口取，不在这里拼目录名。
import l1_out  # noqa: E402
DATA_ROOT = l1_out.legacy_data_dir()
FIELDS = ["symbol", "name", "value", "unit", "ts", "source", "field", "raw"]


# ---------- 配置读取 ----------
def load_mapping():
    """读标的映射表，返回 {统一符号: {name, tencent, yahoo}}。不用正则。"""
    out = {}
    in_table = False
    with open(CONFIG, encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if s.startswith("## 标的映射"):
                in_table = True
                continue
            if s.startswith("## ") and "标的映射" not in s:
                in_table = False
                continue
            if in_table and s.startswith("|") and "---" not in s and "统一符号" not in s:
                cells = [c.strip() for c in s.strip("|").split("|")]
                if len(cells) >= 4 and cells[0].startswith(("US.", "HK.")):
                    out[cells[0]] = {"name": cells[1], "tencent": cells[2], "yahoo": cells[3]}
    return out


def load_tencent_fields():
    """读腾讯字段索引表，返回 {field名: (索引, unit)}。"""
    out = {}
    in_table = False
    with open(CONFIG, encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if s.startswith("## 腾讯实时行情字段索引"):
                in_table = True
                continue
            if s.startswith("## ") and "腾讯实时行情字段索引" not in s:
                in_table = False
                continue
            if in_table and s.startswith("|") and "---" not in s and "索引" not in s:
                cells = [c.strip() for c in s.strip("|").split("|")]
                if len(cells) >= 3 and cells[0].isdigit():
                    out[cells[1].split(" ")[0]] = (int(cells[0]), cells[2])
    return out


def load_fallback_chain(mode):
    """读某模式的降级链，返回适配器函数名列表。从配置文档的顺序解析，不硬编码。"""
    chains = {"quote": "实时行情", "realtime": "实时行情", "kline": "历史K线"}
    header = chains.get(mode, "实时行情")
    mapping = {"腾讯": "tencent", "Yahoo": "yahoo", "富途 OpenD": "futu_opend", "富途 REST": "futu_rest"}
    out = []
    in_section = False
    with open(CONFIG, encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if s.startswith("### " + header):
                in_section = True
                continue
            if s.startswith("### ") and in_section:
                break
            if in_section and s and s[0].isdigit() and "." in s[:3]:
                for name, key in mapping.items():
                    if name in s:
                        out.append(key)
                        break
    return out


def load_required_fields(mode):
    """读某模式的标准字段集，从配置解析，不硬编码。"""
    key = "quote / realtime" if mode in ("quote", "realtime") else "kline"
    out = []
    in_section = False
    with open(CONFIG, encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if s.startswith("### " + key):
                in_section = True
                continue
            if s.startswith("### ") and in_section:
                break
            if in_section and s.startswith("- "):
                out.append(s[2:].split("（")[0].strip())
    return out



# ---------- 记录生成 ----------
def _number(raw):
    """把源字符串转成数值（int 优先，否则 float）；失败返回原串。朴素的转换，不判断。"""
    try:
        f = float(raw)
        return int(f) if f.is_integer() else round(f, 2)
    except (ValueError, TypeError):
        return raw


def record(symbol, name, value, unit, ts, source, field, raw):
    """生成一条统一记录（8 字段固定）。value 统一为数值或 null。"""
    return {
        "symbol": symbol, "name": name, "value": _number(value) if value is not None else None,
        "unit": unit, "ts": ts, "source": source, "field": field, "raw": raw,
    }


def gap(symbol, name, source, field, reason):
    """缺口记录：value=null，raw 写原因。"""
    return record(symbol, name, None, "", "", source, field, "ERROR: " + str(reason))


def emit(rec):
    """按固定字段顺序输出一行 JSON。"""
    print(json.dumps({k: rec.get(k) for k in FIELDS}, ensure_ascii=False))


# ---------- 契约校验（L1 质量闸门，纯结构检查，不做信号判断）----------
def _is_date(s):
    """YYYY-MM-DD 格式检查，不用正则。非字符串输入直接判 False，不崩。"""
    if not isinstance(s, str):
        return False
    if len(s) != 10 or s[4] != "-" or s[7] != "-":
        return False
    return s[:4].isdigit() and s[5:7].isdigit() and s[8:].isdigit()


def validate_record(rec):
    """校验一条记录是否符合 8 字段契约。返回问题列表，空列表=通过。"""
    problems = []
    if list(rec.keys()) != FIELDS:
        problems.append("字段缺失或顺序不符: " + str(list(rec.keys())))
    if not str(rec.get("symbol", "")).startswith(("US.", "HK.")):
        problems.append("symbol 格式错: " + str(rec.get("symbol")))
    v = rec.get("value")
    if v is not None and not isinstance(v, (int, float)):
        problems.append("value 不是数值/null: " + repr(v))
    ts = rec.get("ts", "")
    if ts and not _is_date(ts):
        problems.append("ts 格式错: " + str(ts))
    if not rec.get("source"):
        problems.append("source 为空")
    if v is None and not str(rec.get("raw", "")).startswith("ERROR:"):
        problems.append("缺口记录 raw 未写 ERROR 原因")
    return problems


def validate_lines(lines, mode=None):
    """校验一批 JSON Lines。mode 非空时额外检查标准字段集齐全。返回 (记录数, 问题列表, 缺口数)。"""
    recs, problems, gaps = 0, [], 0
    field_sets = {}
    for i, line in enumerate(lines, 1):
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except Exception as e:
            problems.append("第%d行 JSON 解析失败: %s" % (i, e))
            continue
        recs += 1
        problems += ["第%d行: %s" % (i, p) for p in validate_record(rec)]
        if rec.get("value") is None:
            gaps += 1
        if mode:
            field_sets.setdefault(rec.get("symbol"), set()).add(rec.get("field"))
    if mode:
        required = set(load_required_fields(mode))
        for sym, got in field_sets.items():
            missing = required - got
            if missing:
                problems.append("字段集不全 %s 缺: %s" % (sym, ",".join(sorted(missing))))
    return recs, problems, gaps

# ---------- 落盘 ----------
def save_lines(lines, source, date=None):
    """把 JSON Lines 落盘到 data/基础数据/{source}_{date}.jsonl，返回路径。"""
    if date is None:
        dates = []
        for line in lines:
            try:
                ts = json.loads(line).get("ts", "")
                if ts:
                    dates.append(ts)
            except Exception:
                pass
        date = max(dates) if dates else "unknown"
    os.makedirs(DATA_ROOT, exist_ok=True)
    path = os.path.join(DATA_ROOT, "%s_%s.jsonl" % (source, date))
    with open(path, "w", encoding="utf-8") as f:
        for line in lines:
            f.write(line.rstrip("\n") + "\n")
    # 不靠"写完了"判断成功——回读确认行数对得上
    written = sum(1 for _ in open(path, encoding="utf-8"))
    expected = len([x for x in lines if x.strip()])
    if written != expected:
        raise RuntimeError("落盘行数不符: 写%d 应%d (%s)" % (written, expected, path))
    return path
