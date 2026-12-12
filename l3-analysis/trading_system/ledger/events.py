"""事件流：只追加，状态由事件推导。这是唯一真相。

为什么单独一个模块（ADR-0004）：
  观察池、持仓、账本都从同一份事件推导出来。
  如果各自维护一份列表，必然漂移（改了观察池忘了改账本）。

推导规则（全部按 tradeId 配对，不再按 symbol+level）：
  观察池 = 有 watch_add 且之后无 watch_remove 的 (symbol, level)
  持仓   = 有 open 且无同 tradeId 的 close
  账本   = 每个 tradeId 的 open + close 配对
  当日放弃 = skipped 按 (date,symbol,level) 取 asOf 最大的一条
  生命周期 = 自该 watch_add 之后是否已出现过 open（含已平的）→ 还能不能再开
  异常   = 孤儿 close / 重复入池 / 无 tradeId 的 open（只记录，不自动修）

配对键为什么是 tradeId：
  同一天可以先平一笔、再因新的 CD 开一笔，这是两笔交易。
  用 (symbol, level) 配对会把它们搅成一笔。
"""
import json
import os
import sys

import _boot_trading  # noqa: E402,F401  sys.path 只在这里设一次

import paths_l3 as paths
import periods
import timeutil

# 路径 owner 是 paths_l3.py（L3），级别名字的 owner 是 periods.py（L2）
EVENTS_PATH = paths.events_path()

VALID_TYPES = ("watch_add", "watch_remove", "open", "close", "review", "skipped")

# 合法的事件级别 = **名字认得出**的周期，不是"磁盘上有数据的周期"。
# 两者分开：weekly 名字合法（可以写事件、可以请求），但现在没有数据——
# 那是 L1 的能力问题，不该让事件校验失败。
VALID_LEVELS = periods.order(periods.KNOWN)

# 每种类型的必填字段（除通用四件套外）
REQUIRED_EXTRA = {
    "watch_add": (),
    "watch_remove": ("reason",),
    "open": ("price",),
    # close 必须带 tradeId：没有配对键的平仓无法归到任何一笔，
    # 写进去只会在 derive 里被丢掉，账本少一笔且不报错（2026-12-04 审计第 6 条）
    "close": ("price", "tradeId"),
    "review": ("tradeId", "rule"),
    "skipped": ("reason",),
}


# ---------------------------------------------------------------------------
# 时间
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# 校验
# ---------------------------------------------------------------------------

def validate_event(event):
    """纯校验，不写盘。任何不合格直接抛错，不许静默放过。"""
    for k in ("date", "type", "symbol", "level"):
        if not event.get(k):
            raise ValueError("事件缺字段 %s: %r" % (k, event))
    if event["type"] not in VALID_TYPES:
        raise ValueError("未知事件类型: %s（合法：%s）"
                         % (event["type"], ", ".join(VALID_TYPES)))
    if event["level"] not in VALID_LEVELS:
        raise ValueError("未知级别: %s（合法：%s）"
                         % (event["level"], ", ".join(VALID_LEVELS)))
    for k in REQUIRED_EXTRA.get(event["type"], ()):
        if k not in event:
            raise ValueError("%s 事件缺字段 %s" % (event["type"], k))


def load_events():
    """读全部事件，按日期升序。文件不存在返回空列表。

    **不缓存。** 一次 `build_levels()` 只需要读一遍——由调用方负责只读一次，
    而不是在这里存一份让"读了很多遍"这件事看不出来。
    """
    if not os.path.exists(EVENTS_PATH):
        return []
    out = []
    with open(EVENTS_PATH, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            if e.get("type") in VALID_TYPES and e.get("symbol") and e.get("level"):
                out.append(e)
    out.sort(key=lambda e: (e.get("date") or "", e.get("recordedAt") or ""))
    return out


# ---------------------------------------------------------------------------
# 推导
# ---------------------------------------------------------------------------

def _stamp(event):
    """事件的时间戳：优先生成时刻，再退日期。只用来比较先后。"""
    return event.get("recordedAt") or event.get("date") or ""


def _filled_at(ev):
    """实际执行时刻。

    老事件叫 observedAt，更老的可能只有 recordedAt——都是"系统写下它的时刻"。
    三个名字按新旧依次回退；都取不到就是 None，**不编一个当前时间**。
    """
    return ev.get("filledAt") or ev.get("observedAt") or ev.get("recordedAt")


def _buy_side(op):
    """一笔买入的"为什么买"。持仓和账本共用，不许两边各解释一遍。"""
    signal_at = op.get("signalAt") or op.get("asOf") or op.get("date")
    filled_at = _filled_at(op)
    lag = op.get("lagMin")
    if lag is None:
        # 老事件没落 lagMin：从两个真实时刻现算，不猜
        lag = timeutil.lag_min(signal_at, filled_at)
    return {
        # 原因码 + 人话。原因码给机器筛，人话给「账本上一眼看懂为什么买」
        "buyReason": op.get("reason"),
        "buyDetail": op.get("detail") or "",
        # 信号 → 成交 三个时间（PRD 4.4）。缺了这个就分不清"策略差"还是"数据慢"
        "signalAt": signal_at,
        "filledAt": filled_at,
        "lagMin": lag,
        # 哪一次运行写的：机器人的某轮 tick，还是人在页面上点的
        "runId": op.get("runId"),
        "source": op.get("source"),
        # 买入成本：金额 + 佣金（金额可能没有，老事件只有 price×qty）
        "amount": op.get("amount"),
        "buyFee": op.get("fee") or 0,
        # 为什么轮到它：排序第几、开完还剩多少额度
        "rank": op.get("rank"),
        "quotaRemain": op.get("quotaRemain"),
        "resonance": op.get("resonance"),
        "concept": op.get("concept"),
        "cdDate": op.get("cdDate"),
        "cdLevel": op.get("cdLevel"),
        "watchDays": timeutil.days_between(op.get("cdDate"), op.get("date")),
    }


def _pair(op, cl):
    """open + close → 一条账本记录。统计优先用 close 里冻结的值。"""
    entry = op.get("price") or 0
    exit_ = cl.get("price") or 0
    qty = cl.get("qty") or op.get("qty") or 0

    # 佣金：事件里记了多少就用多少（账本要还原"当时扣了多少"）。
    # 老事件没有 fee 字段 → 0，不按今天的费率补算历史。
    entry_fee = op.get("fee") or 0
    exit_fee = cl.get("fee") or 0
    fees = round(entry_fee + exit_fee, 2)

    gross = round((exit_ - entry) * qty, 2) if qty else None
    pnl = cl.get("pnl")
    if pnl is None and gross is not None:
        pnl = round(gross - fees, 2)
    net_pnl = round(pnl - fees, 2) if (pnl is not None and cl.get("fee") is None) else pnl

    row = {
        "tradeId": cl.get("tradeId") or op.get("tradeId"),
        "symbol": cl.get("symbol"),
        "level": cl.get("level"),
        "openDate": op.get("date"),
        "entry": entry,
        "closeDate": cl.get("date"),
        "exit": exit_,
        "qty": qty,
        "fee": fees,
        "gross": gross,
        "pnl": net_pnl,
        # 收益率 = 净收益 / 投入。投入应含买入佣金，否则费越低收益率被高估
        "ret": round(net_pnl / (entry * qty + entry_fee) * 100, 2)
               if (net_pnl is not None and entry and qty) else None,
        "grossRet": round((exit_ / entry - 1) * 100, 2) if entry else None,
        "days": timeutil.days_between(op.get("date"), cl.get("date")),
        # 观察天数 = 开仓日 − CD 日（PRD 3.3）。因钱不够拖的几天也算在里面。
        # cdDate 由 open 事件带下来；老事件没有就是 None，不猜。
        "cdDate": op.get("cdDate"),
        "cdLevel": op.get("cdLevel"),
        "watchDays": timeutil.days_between(op.get("cdDate"), op.get("date")),
        "maxGain": cl.get("maxGain"),
        "maxLoss": cl.get("maxLoss"),
        "reason": cl.get("reason", ""),
        "closeDetail": cl.get("detail") or "",
        "resonance": op.get("resonance"),
    }
    row.update(_buy_side(op))
    return row


def derive(events=None, as_of=None, watch_symbols=None):
    """从事件推导当前状态。纯函数：给同样的事件必得同样的结果。

    `watch_symbols` = 当前交易清单（L3 意图）。给了就按它过滤观察池：
    从清单删掉的票，即使事件流里还有 watch_add 且没有 watch_remove，
    也不再出现在观察池、扫描范围、异常清单和判定里。
    **只过滤观察池，不碰持仓/账本**——持仓票即使被移出清单也必须继续盯到平仓。
    """
    if events is None:
        events = load_events()
    if as_of is None and events:
        as_of = max(e.get("date", "") for e in events)

    # 观察池的键是 **(symbol, level)**，不是 symbol。**别改成 symbol。**
    #
    # 为什么必须按周期（交易规则，不是实现细节）：
    #   CD 是"某周期跌破后重新站上"的信号，它只在**那个周期**有效。
    #   60m 的 CD 只对应 60m 的穿出，daily 的 CD 只对应 daily 的穿出。
    #   周期不能混——60m 出 CD 不代表日线级别可以买，两者是不同时间尺度的判断。
    #
    # 池里一只票在几个周期各出过 CD，就有几条记录（实测 US.CRM 有 5 条）。
    # 这**不是重复**，是每个周期独立的入池事实，各自对应自己的开仓资格。
    #
    # 改成按 symbol 合并会发生什么（2026-12-09 真的发生过，已回退）：
    #   池里只留一条 → in_pool 只按 symbol 命中 → 60m 的 CD 让 daily 的穿出
    #   也判为"有资格开仓" → 开了一笔日线仓，但依据是 60 分钟的信号。
    #   这是把两个周期的判断混成一个，账本上事后无法分辨这笔该不该开。
    #
    # 页面上的"同一只票显示多张卡"不是靠合并数据解决的，是在读模型里
    # 按 symbol 分组合成一张卡（见 read_model._group_watchlist_entries）。
    # 数据层保留每周期一条，展示层负责合并——两层各管各的。
    watch = {}        # (sym, level) -> watch_add 事件
    positions = {}    # tradeId -> open 事件（未平）
    open_all = {}     # (sym, level) -> 全部 open 事件（含已平，用于生命周期判定）
    ledger = []
    skipped = {}      # (date, sym, level) -> 最新一条 skipped
    anomalies = []    # 推导时发现的不一致。只记录，不自动修

    for e in events:
        t = e["type"]
        key = (e["symbol"], e["level"])

        if t == "watch_add":
            # 同一个 (symbol,level) 还没移出就再次入池 = 上游重复写了
            if key in watch:
                anomalies.append({
                    "kind": "duplicate_watch", "symbol": e["symbol"],
                    "level": e["level"], "date": e.get("date"),
                    "detail": "重复 watch_add，前一条日期 %s" % watch[key].get("date"),
                })
            watch[key] = e
        elif t == "watch_remove":
            watch.pop(key, None)
        elif t == "open":
            tid = e.get("tradeId")
            open_all.setdefault(key, []).append(e)
            if tid:
                positions[tid] = e
            else:
                anomalies.append({
                    "kind": "open_without_tradeId", "symbol": e["symbol"],
                    "level": e["level"], "date": e.get("date"),
                    "detail": "open 没有 tradeId，无法配对平仓",
                })
        elif t == "close":
            tid = e.get("tradeId")
            op = positions.pop(tid, None) if tid else None
            if op:
                ledger.append(_pair(op, e))
            else:
                # 不再静默丢掉：账本少一笔必须有痕迹（审计第 6 条）
                anomalies.append({
                    "kind": "orphan_close", "symbol": e["symbol"],
                    "level": e["level"], "date": e.get("date"),
                    "detail": "close 找不到对应 open（tradeId=%r）" % tid,
                })
        elif t == "skipped":
            k = (e.get("date"), e.get("symbol"), e.get("level"))
            old = skipped.get(k)
            if old is None or (e.get("asOf") or "") >= (old.get("asOf") or ""):
                skipped[k] = e

    watchlist = []
    for (sym, level), ev in watch.items():
        watchlist.append({
            "symbol": sym,
            "level": level,
            # 这次入池的身份（事件自带字段，只是透出来，derive 不藏只给身份）。
            # 消费方是 read_model 的信号池隐藏：按 eventId 藏、新编号自动回来。
            # 为什么这样设计只写在 read_model.hidden_ids()，不在这里重复。
            "eventId": ev.get("eventId"),
            "cdDate": ev.get("cdDate") or ev.get("date"),
            "direction": ev.get("direction", "buy"),
            "source": ev.get("source", "cd"),
            "days": timeutil.days_between(ev.get("cdDate") or ev.get("date"), as_of),
            # 「一次入池最多开一次」(PRD 5.2.2)：看这次入池之后有没有开过仓，
            # 不是看"现在是否还持着"。只查 positions 会让平仓后又变成可开（审计第 4 条）
            "lifecycleUsed": any(
                _stamp(o) >= _stamp(ev) for o in open_all.get((sym, level), [])
            ),
        })
    # 观察池 = 事件真相 ∩ 当前清单。删了清单就从所有下游消失（判定/扫描/异常/显示）。
    # 注意 positions / ledger 不过滤——持仓票移出清单后还得继续盯到平仓。
    if watch_symbols is not None:
        keep = set(watch_symbols)
        watchlist = [w for w in watchlist if w["symbol"] in keep]
    # 排序：**CD 最近的排最前**（2026-12-09 用户定）。
    #
    # 降序按 cdDate，同一日期用 (level, symbol) 兜底让顺序确定——不能只按
    # cdDate 排，同一天多只票时顺序会随 dict 遍历变，页面每次刷新都在跳。
    #
    # 为什么最近的在前：信号池是"现在该看什么"。刚出 CD 的票是当天的机会，
    # 早入池的已经等了几天，排在后面才符合使用顺序。
    #
    # 注意 `_build_watchlist_row` 取 `max(entries, key=cdDate)` 决定卡片显示
    # 哪条——那是"同一只票多周期里选最新"，与这里的"票与票之间怎么排"是两件事，
    # 都取最新方向一致，但一个按 symbol 分组内、一个跨 symbol。
    watchlist.sort(key=lambda x: (x["cdDate"] or "", x["level"] or "",
                                  x["symbol"] or ""), reverse=True)

    pos_list = []
    for tid, v in positions.items():
        row = {
            "tradeId": tid,
            "symbol": v.get("symbol"),
            "level": v.get("level"),
            "openDate": v.get("date"),
            "entry": v.get("price"),
            "qty": v.get("qty"),
            # 买入佣金必须跟着持仓走：read_model 的 openFee 和 decide 的现金都从这里取。
            # 漏掉它，现金会虚高（每笔 1 元），账本页还显示"佣金 0"——数字对不上但不报错。
            "fee": v.get("fee") or 0,
        }
        # 持仓也要能回答"为什么买"：不然持仓表就是一排数字，
        # 三个月后没人知道这笔是怎么来的。
        row.update(_buy_side(v))
        pos_list.append(row)
    # 持仓 / 平仓都按时间倒序：最新的在最上面（2026-12-12 用户定）。
    # 排序只在这里一处做，前端拿到数组直接渲染——两处排序会分叉。
    pos_list.sort(key=lambda x: (x["openDate"] or "", x["tradeId"] or ""), reverse=True)
    ledger.sort(key=lambda x: (x["closeDate"] or "", x["openDate"] or "", x["tradeId"] or ""),
                reverse=True)

    return {
        "watchlist": watchlist,
        "positions": pos_list,
        "ledger": ledger,
        "skipped": list(skipped.values()),
        "anomalies": anomalies,
        "asOf": as_of,
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    """命令行入口：查看状态。

    写事件请用 writer.py（唯一写入口）。
    """
    if len(sys.argv) < 2 or sys.argv[1] == "show":
        print(json.dumps(derive(), ensure_ascii=False, indent=2))
        return
    print("写事件请用：python writer.py <type> <symbol> <level> [--price ...]")
    print(json.dumps(derive(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
