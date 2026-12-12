"""交易线 L3 的路径入口。**L2 不许 import 这个文件。**

为什么单独一份（2026-12-05）：
`l2-compute/paths.py` 里原来混着 L3 的路径（config/symbols.json、
state/events.jsonl、snapshots/*.html）。L2 的模块一旦调 `paths.events_path()`，
它就知道"账本放在哪"——那是 L3 的决定。路径是意图的延伸，意图归 L3。

分工：
  l2-compute/paths.py  →  L1 原始数据 + L2 产物（谁能算、算完放哪）
  paths_l3.py（本文件）    →  交易线的配置 / 状态 / 快照 / 页面

规矩：
- 本文件可以 import L2 的 paths（拿 ROOT），反过来不行。
- 页面、账本、快照、配置的位置只在这里定义，别处不许拼。
"""
import os

import paths  # L2 的 paths：只借 ROOT

ROOT = paths.ROOT

# 交易线根目录
L3_TRADING = os.path.join(ROOT, "l3-analysis", "trading_system")


# 路径显示口径的唯一实现是 paths.rel。这里转出，不复制实现。
from paths import rel  # noqa: E402,F401


# ---------- 交易系统（蓝黄梯子） ----------

def trading_dir():
    """交易系统根目录。页面、状态、快照都在它下面。"""
    return L3_TRADING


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


def tick_lock():
    """一轮的锁。**定时和手动共用一把。**

    为什么要覆盖整轮（含抓数）：抓数几分钟，分段会多出"抓到一半被别人插进来"的状态；
    而两轮同时"读-判-写"，writer 的锁只包单行写入，挡不住两笔 open。
    撞上就返回 busy——页面说一句"上一轮还在跑"，不排队。
    """
    return os.path.join(trading_state_dir(), "tick.lock")


# 能给人看的日志。**白名单，不是路径拼接**——接口收参数，拼路径就是目录穿越。
LOGS = {"tick": "tick.log", "server": "server.log"}


def log_path(name):
    """日志文件路径。只认 LOGS 里的名字，别的直接抛错。"""
    if name not in LOGS:
        raise ValueError("没有这个日志：%r（可选 %s）"
                         % (name, " / ".join(sorted(LOGS))))
    return os.path.join(trading_state_dir(), LOGS[name])


def scheduler_path():
    """定时开关（前端右上角那个播放/暂停）。

    跟着 TRADING_STATE_DIR 走：验收时把状态目录指到临时目录，
    切开关不会动到真系统的定时。
    """
    return os.path.join(trading_state_dir(), "scheduler.json")


# ---------- L3 的意图（配置） ----------
#
# **只有 L3 能读这里的文件。**
# "我要看哪些票""我要哪些周期"都是意图，不是数据。
# 原来 symbols.json 放在 data/watchlist/ —— 那是 L1 的地盘，
# 等于把"我要什么"混进了"我有什么"。

def config_dir():
    d = os.path.join(trading_dir(), "config")
    os.makedirs(d, exist_ok=True)
    return d


def intent_path():
    """L3 的意图：要哪些周期、默认展示哪个。"""
    return os.path.join(config_dir(), "intent.json")


def discord_config_path():
    """Discord 机器人凭据（token + channelId）。**含 token，不进 git。**"""
    return os.path.join(config_dir(), "discord.json")


def starred_path():
    """收藏清单（展示意图）：哪些票进收藏区。只影响显示，不进判定、不置顶。"""
    return os.path.join(config_dir(), "starred.json")


def hidden_path():
    """信号池隐藏（展示意图）：藏掉哪几次入池信号。只影响显示，不进判定。

    存的是 eventId 数组。为什么按 eventId 不按 symbol、为什么不写账本：
    理由只写在 `read_model.hidden_ids()`，这里不重复。
    """
    return os.path.join(config_dir(), "hidden.json")


def opend_path():
    """OpenD 盘中抓取配置：哪些周期轮询、merge 回看根数。只影响显示，不进判定。"""
    return os.path.join(config_dir(), "opend.json")


def company_profiles_path():
    """标的业务简介：静态业务知识（谁干什么、催化剂、风险），不是行情事实。"""
    return os.path.join(config_dir(), "company_profiles.json")


def watchlist_path():
    """交易清单：**我要交易哪些票，以及它们属于什么概念。**

    一份数据两个用途：
      ① 交易候选——decide 从这里取标的
      ② 概念分组——同概念最多持有 2 笔（限仓）

    两件事用同一份数据，因为"一只票属于哪个概念"本来就是分组信息。
    手写维护，不从别处同步。
    """
    return os.path.join(config_dir(), "watchlist.json")


# ---------- 告警（PLAN-13） ----------

def alerts_config_path():
    """告警规则（用户手写）。模板是 config/alerts.example.json，不入库的是本文件。"""
    return os.path.join(config_dir(), "alerts.json")


def advice_path():
    """交易纪律提示（纯文本，用户常年维护）。每次推送前先读它、先发它。"""
    return os.path.join(config_dir(), "advice.txt")


def alerts_state_path():
    """告警状态：总开关 + 已推过的信号（seen）。

    跟着 TRADING_STATE_DIR 走——测试指向临时目录，不会往真状态里写假信号。
    """
    return os.path.join(trading_state_dir(), "alerts.json")


