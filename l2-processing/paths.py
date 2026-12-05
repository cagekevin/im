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
- 需求单 = L3 的意图 → l3-analysis/review-system/<日期>/
- 结果单 = 复盘线 L2 的答复 → l2-processing/output/review/YYYY-MM/
- Fact/Signal = 交易线 L2 的产物 → l2-processing/output/trading/YYYY-MM/
"""
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

# 长期文档（不随日期增长）。L3 层内分线：复盘 / 交易各一个文件夹。
L3_ROOT = os.path.join(ROOT, "l3-analysis")
L3_REVIEW = os.path.join(L3_ROOT, "review-system")   # 复盘线
L3_REVIEW_OUTPUT = os.path.join(L3_REVIEW, "output") # 复盘线按天产物
L3_REVIEW_CONFIG = os.path.join(L3_REVIEW, "config") # 复盘线意图/注册表
L3_TRADING = os.path.join(L3_ROOT, "trading-system") # 交易线


def rel(path):
    """项目内相对路径，统一正斜杠；跨盘（隔离目录）时返回绝对路径。

    为什么单独一个函数（2026-12-05）：
    `os.path.relpath` 在 Windows 上跨盘符直接抛 ValueError——
    测试把 EVENTS_PATH 指到 C: 临时目录、项目在 D: 时，快照生成就崩了。
    路径是给人看/给前端用的标识，不是文件句柄，所以：
      ① 跨盘时退回绝对路径（总比崩掉好，而且绝对路径本身也是有信息量的）
      ② 分隔符统一成 "/"（否则同一份代码在两个平台产出不同的 JSON）

    不许在别处再写裸 os.path.relpath(..., ROOT)。
    """
    try:
        out = os.path.relpath(path, ROOT)
    except ValueError:
        # Windows 跨盘：没有共同前缀，相对路径不存在。给绝对路径。
        out = os.path.abspath(path)
    return out.replace(os.sep, "/")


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
#
# 2026-12-05 按线拆开：output/trading/YYYY-MM（facts/signals）与
# output/review/YYYY-MM（R-*.jsonl / 结果单）。同一月份目录不混两条线的产物。
# line 只有两个值：trading / review；不认其它值，避免拼出第三条线。

L2_LINES = ("trading", "review")


def l2_output_dir(date, line):
    """某条线某月的产物目录。line 必须是 trading / review。"""
    if line not in L2_LINES:
        raise ValueError("L2 产物线只能是 %s，收到 %r" % ("/".join(L2_LINES), line))
    return _month_dir(os.path.join(ROOT, "l2-processing", "output", line), date)


def l2_data(date, request_id):
    """复盘线 L2 加工出的数据（8字段 jsonl）。"""
    return os.path.join(l2_output_dir(date, "review"), request_id + ".jsonl")


def l2_result(date, request_id):
    """复盘线 L2 给 L3 的结果单（满足/部分满足/失败 + 缺口）。"""
    return os.path.join(l2_output_dir(date, "review"), request_id + "-结果.md")


def l2_facts(date):
    """交易线某天跑出来的 Fact 快照（只追加，读时按主键取最后一份）。"""
    return os.path.join(l2_output_dir(date, "trading"), "facts-%s.jsonl" % date)


def l2_signals(date):
    """交易线某天跑出来的 Signal，和 Fact 同一次运行（同一个 runId）。"""
    return os.path.join(l2_output_dir(date, "trading"), "signals-%s.jsonl" % date)


# ---------- L3 产物（按天，因为 L3 是人看的） ----------
#
# L1/L2 按月分（机器读，人不看）；L3 按天分（意识是按天发生的，人天天看）。
# 一天一个文件夹，这一天 L3 产生的所有东西都在里面，看"上周"就是看几个文件夹。

def l3_day_dir(date):
    """复盘线 L3 某一天的全部东西：l3-analysis/review-system/output/2026-11-25/"""
    d = os.path.join(L3_REVIEW_OUTPUT, date)
    os.makedirs(d, exist_ok=True)
    return d


def l3_request(date, request_id):
    """L3 写给 L2 的需求单。"""
    return os.path.join(l3_day_dir(date), "需求单_%s.md" % request_id)


def l3_watchlists_readme():
    """观察清单注册表（复盘线 L3 的观察意图，配置）。"""
    return os.path.join(L3_REVIEW_CONFIG, "watchlists", "README.md")


def l3_concepts():
    """概念注册表（复盘线 L3 的意图，配置）。"""
    return os.path.join(L3_REVIEW_CONFIG, "concepts", "concepts.json")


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
    快照散在复盘线各天的文件夹里，遍历 review-system/output 下所有日期目录。"""
    base = L3_REVIEW_OUTPUT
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


# ---------- L1 产出 ----------
#
# 唯一产物是 l1-base/data/kline/{level}/US.XXX.json（REST 直接落盘）。
# 2026-12-05 归位：数据原在仓库根 data/kline，看不出归属、还把清单外旧文件
# 混进 L2 扫描范围（4 条测试从仓库根跑会红）。现在数据在 L1 目录下。
# 旧的 8 字段 jsonl（futu_rest_kline.jsonl）已退役：只有 adapter.py 会写，
# 没有任何读者——L2 现在统一走 scan.load_bars。

def l1_data_root():
    """L1 原始数据根目录。唯一入口，禁止别处手写。"""
    return os.path.join(ROOT, "l1-base", "data")


def l1_kline(symbol, level):
    """单个标的、指定周期的原始 K 线富 JSON（REST 原始落盘）。

    level: daily / 30m / 2h / 4h / weekly（目录不存在就返回路径，由调用方判断）
    多周期只此一个入口，不许再有写死 daily 的变体。
    """
    return os.path.join(l1_data_root(), "kline", level, symbol + ".json")


def l1_kline_dir(level):
    """某个周期的全部 K 线目录，供 scan 遍历。"""
    return os.path.join(l1_data_root(), "kline", level)


def l1_levels():
    """**L1 实际提供了哪些周期。** 扫目录，不读配置、不看代码常量。

    这是"L1 回答我有什么"的唯一出口。任何地方想知道"有哪些周期"，
    都调这个，不许再写 `LEVELS = (...)`——那是替 L1 撒谎。

    返回 {level: {"symbols": n}}，按周期从长到短排序。
    空目录不计入（0 只等于没有）。
    """
    import periods  # 延迟导入：periods 是叶子，不会反向依赖这里

    base = os.path.join(l1_data_root(), "kline")
    out = {}
    if not os.path.isdir(base):
        return out
    for name in os.listdir(base):
        d = os.path.join(base, name)
        if not os.path.isdir(d):
            continue
        n = sum(1 for f in os.listdir(d)
                if f.endswith(".json") and not f.startswith("_"))
        if n:
            out[name] = {"symbols": n}
    return {k: out[k] for k in periods.order(out)}





# ---------- 交易系统（蓝黄梯子） ----------

def trading_dir():
    """交易系统根目录。页面、状态、快照都在它下面。"""
    return L3_TRADING


def trading_mockup_data():
    """页面数据（mockup 阶段的产物，Plan4 会由 server 的读模型取代）。"""
    return os.path.join(trading_dir(), "mockup", "data.json")


def snapshots_dir():
    """每日快照页目录，一天一份，永不覆盖历史。"""
    d = os.path.join(trading_dir(), "snapshots")
    os.makedirs(d, exist_ok=True)
    return d


def snapshot_page(date):
    """某天的快照页。"""
    return os.path.join(snapshots_dir(), "%s.html" % date)


def snapshot_index():
    return os.path.join(snapshots_dir(), "index.html")


def trading_state_dir():
    """交易系统状态目录（events.jsonl + 锁文件）。

    可用环境变量 TRADING_STATE_DIR 覆盖 —— 验收/测试写事件必须指向临时目录，
    否则为验收造的假交易会留在真账本里（P4-d 验收 5/6 靠这个隔离）。
    """
    override = os.environ.get("TRADING_STATE_DIR")
    d = override or os.path.join(trading_dir(), "state")
    os.makedirs(d, exist_ok=True)
    return d


def events_path():
    """事件流唯一路径。events.py 和 writer.py 都必须从这里取，不许自己拼。"""
    return os.path.join(trading_state_dir(), "events.jsonl")


def messages_path():
    """通知消息表。和 events.jsonl 同一个状态目录，
    这样 TRADING_STATE_DIR 一改，账本和消息一起隔离。"""
    return os.path.join(trading_state_dir(), "messages.jsonl")


# ---------- L3 的意图（配置） ----------
#
# **只有 L3（decide.py）能读这里的文件。**
# "我要看哪些票""我要哪些周期"都是意图，不是数据。
# 原来 symbols.json 放在 data/watchlist/ —— 那是 L1 的地盘，
# 等于把"我要什么"混进了"我有什么"。

def l3_config_dir():
    d = os.path.join(trading_dir(), "config")
    os.makedirs(d, exist_ok=True)
    return d


def intent_path():
    """L3 的意图：要哪些周期、默认展示哪个。"""
    return os.path.join(l3_config_dir(), "intent.json")


def watchlist_snapshot():
    """标的清单（L3 的意图：我要看这些）。已从 data/watchlist/ 移到这里。"""
    return os.path.join(l3_config_dir(), "symbols.json")


def symbol_types():
    """标的类型注册表。是元数据（ETF / 股票 / 期货），跟着清单一起留在 L3 侧。"""
    return os.path.join(l3_config_dir(), "symbol_types.json")
