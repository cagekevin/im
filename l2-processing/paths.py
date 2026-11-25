"""全系统唯一路径入口。任何脚本需要落盘位置，只能从这里取。

为什么有这份文件：路径原来硬编码在 7 处（process/run_request/snapshot/...），
改一次目录要改 7 个文件，必然改漏。漏了不会报错，只会把文件写到旧位置，
下次找不到——这是「让错误路径比正确路径更容易走」的典型。

约定（改这里之前先读）：
- 分层靠目录，不靠文件名前缀。L1/L2/L3 三个目录名就是分层本身。
- 时间靠月份子目录（2026-11/）。同一层同一月的东西在一起，不跨层混。
- 文件名带身份（R-20261125-007 里有日期和序号），所以不需要中央索引。
- 长期文档（规则/框架/watchlist）不进月份目录，它们是活的、会一直改。

三个层的产物归属（容易放错的地方）：
- 需求单 = L3 的意图 → l3-analysis/requests/
- 结果单 = L2 的答复 → l2-processing/output/  （不是 requests/，那是 L3 的地盘）
- 数据   = L2 的产物 → l2-processing/output/
"""
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

# 长期文档（不随日期增长）
L3_DOCS = os.path.join(ROOT, "l3-analysis")
L1_BASE_DATA = os.path.join(ROOT, "l1-base", "data", "基础数据")


def month_of(date):
    """'2026-11-25' → '2026-11'。只接受 ISO 日期，不猜。"""
    if len(date) < 7 or date[4] != "-":
        raise ValueError("日期必须是 YYYY-MM-DD 格式，收到: %r" % date)
    return date[:7]


def _month_dir(base, date):
    d = os.path.join(base, month_of(date))
    os.makedirs(d, exist_ok=True)
    return d


# ---------- L2 产物 ----------

def l2_output_dir(date):
    return _month_dir(os.path.join(ROOT, "l2-processing", "output"), date)


def l2_data(date, request_id):
    """L2 加工出的数据（8字段 jsonl）。"""
    return os.path.join(l2_output_dir(date), request_id + ".jsonl")


def l2_result(date, request_id):
    """L2 给 L3 的结果单（满足/部分满足/失败 + 缺口）。"""
    return os.path.join(l2_output_dir(date), request_id + "-结果.md")


# ---------- L3 产物（按天，因为 L3 是人看的） ----------
#
# L1/L2 按月分（机器读，人不看）；L3 按天分（意识是按天发生的，人天天看）。
# 一天一个文件夹，这一天 L3 产生的所有东西都在里面，看"上周"就是看几个文件夹。

def l3_day_dir(date):
    """L3 某一天的全部东西：l3-analysis/2026-11-25/"""
    d = os.path.join(ROOT, "l3-analysis", date)
    os.makedirs(d, exist_ok=True)
    return d


def l3_request(date, request_id):
    """L3 写给 L2 的需求单。"""
    return os.path.join(l3_day_dir(date), "需求单_%s.md" % request_id)


def l3_watchlists_readme():
    """观察清单注册表（L3 的观察意图，长期文档）。"""
    return os.path.join(ROOT, "l3-analysis", "watchlists", "README.md")


def l3_snapshot(date):
    """按天一份快照。同一天重跑覆盖（当日以最后一次为准），历史日期不覆盖。"""
    return os.path.join(l3_day_dir(date), "快照_%s.json" % date)


def l3_raw_report(date, name):
    """原始报告：机器生成，只排版数字，不加判断。给人核对用。
    和 AI 分析报告配对，缺一不可（只有 AI 报告无法核对有没有编数字）。"""
    return os.path.join(l3_day_dir(date), "原始报告_%s_%s.md" % (date, name))


def l3_ai_report(date, name):
    """AI 分析报告：L3 写的判断、理由、结论。给人决策用。
    名字和原始报告一一对应：原始报告_X ↔ AI分析_X。"""
    return os.path.join(l3_day_dir(date), "AI分析_%s_%s.md" % (date, name))


def all_l3_snapshots():
    """所有快照的完整路径，按日期排序。
    快照散在各天的文件夹里，所以要遍历 l3-analysis 下所有日期目录。"""
    base = os.path.join(ROOT, "l3-analysis")
    out = []
    if not os.path.isdir(base):
        return out
    for entry in os.listdir(base):
        d = os.path.join(base, entry)
        if not os.path.isdir(d):
            continue
        for f in os.listdir(d):
            if f.startswith("快照_") and f.endswith(".json"):
                out.append(os.path.join(d, f))
    return sorted(out)


# ---------- L1 产出（滚动覆盖，不按月） ----------

def l1_kline_jsonl():
    """L1 唯一 K线产出。滚动覆盖同一个文件，不按日期增长。"""
    return os.path.join(L1_BASE_DATA, "futu_rest_kline.jsonl")


def l1_raw_kline(symbol):
    """单个标的的富 JSON（REST 原始落盘）。"""
    return os.path.join(ROOT, "data", "kline", "daily", symbol + ".json")


def watchlist_snapshot():
    return os.path.join(ROOT, "data", "watchlist", "symbols.json")


def symbol_types():
    return os.path.join(ROOT, "data", "watchlist", "symbol_types.json")
