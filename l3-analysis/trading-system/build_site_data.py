"""把 L2 的 Fact 组装成页面数据。**只搬运，不算任何数。**

⚠️ 这是**一次性视觉稿**的数据源。Plan4 的 server/web 上线后，
`mockup/` 整个目录（含 data.json 和 index.html 的内联逻辑）会删除。
所以：不要在这里加功能，它只需要保证"不显示旧数据、不自己算数"。

为什么重写（2026-12-04 所有者收口）：
原来这条链路是 `build_site_data → process.py 的 R-*.jsonl → data.json`，
和机器人走的 `scan.py → Fact` 是两条路：各读一遍 K 线、各剔一遍未收盘 Bar、各算一遍梯子。
公式虽然同一份，截断口径却可以不同——所谓"缓存和现算的差异只可能是数据截止不同"就不再成立。

现在只剩一条：`scan` 算 Fact，这里只搬运。页面和机器人对同一根 K 线必然是同一个结论。

**这里禁止出现 **：close 与上沿的比较、额度百分比、位置判定、中值计算。
要什么就从 Fact / decide / executor 取。
"""
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
# build_site_data 是 L3：它把 L2 的 Fact 组装成给人看的页面数据。
_L2 = os.path.abspath(os.path.join(_HERE, "..", "..", "l2-processing"))
sys.path.insert(0, _HERE)
sys.path.insert(0, _L2)
sys.path.insert(0, os.path.join(_HERE, "ledger"))  # L3 账本：events / writer / concepts

import concepts
import constants
import decide
import executor
import paths_l3 as paths
import scan


def stock_row(fact, name):
    """Fact → 页面一行。一个算术符号都不许有。"""
    return {
        "symbol": fact.symbol.replace("US.", ""),
        "name": name,
        "close": fact.close,
        "blueUp": fact.blueUpper, "blueDn": fact.blueLower,
        "yellowUp": fact.yellowUpper, "yellowDn": fact.yellowLower,
        "blueMid": fact.blueMid, "yellowMid": fact.yellowMid,
        "position": fact.position,
        "blueOverYellow": 1 if fact.blueOverYellow else 0,
        "chg20": fact.chg20,
        "chg60": fact.chg60,
        "distHigh": fact.distHigh,
        "pct250": fact.pct250,
        "distBlueUpper": fact.distBlueUpper,
    }


def watch_row(watch, fact, decision):
    """观察池一行。状态来自 decide 的 action/reason，页面不许自己判。"""
    return {
        "symbol": watch["symbol"],
        "level": watch["level"],
        "cdDate": watch.get("cdDate"),
        "days": watch.get("days"),
        "lifecycleUsed": bool(watch.get("lifecycleUsed")),
        "action": decision.action if decision else "none",
        "reason": decision.reason if decision else None,
        "reasonText": decide.REASONS.get(decision.reason, "") if decision else "仅观察",
        "close": fact.close if fact else None,
        "blueUpper": fact.blueUpper if fact else None,
        "blueLower": fact.blueLower if fact else None,
        "distBlueUpper": fact.distBlueUpper if fact else None,
    }


def build_concepts(members, by_sym, cd_buy, cd_sell):
    """概念共振：概念 → 成员数 / 有数据数 / 抄底 CD 数 / 卖出 CD 数。

    只数，不判断"共振"。只有日线一档（其他周期数据没铺开）。
    """
    out = []
    for cname in sorted(members):
        syms = members[cname]
        out.append({
            "concept": cname,
            "sub": None,
            "level": "日线",
            "members": len(syms),
            "haveData": sum(1 for s in syms if s in by_sym),
            "buyHits": sum(1 for s in syms if s in cd_buy),
            "sellHits": sum(1 for s in syms if s in cd_sell),
        })
    return out


PAGE = os.path.join(paths.trading_dir(), "mockup", "index.html")
MARK = "window.__DATA__ = "
TAIL = "; /* 由 loadData() 异步填充 */"


def inline_into_page(data):
    """把数据内联进 index.html：file:// 下 fetch 会被 CORS 拦，双击要能看。

    定位用字符串查找，不用正则（编码准则第二条）。
    找不到标记就明说，不静默跳过——否则页面会一直显示上一次的数据。
    """
    if not os.path.exists(PAGE):
        print("[跳过] 页面不存在：%s" % PAGE)
        return
    with open(PAGE, encoding="utf-8") as f:
        html = f.read()
    i = html.find(MARK)
    j = html.find(TAIL, i)
    if i < 0 or j < 0:
        print("[警告] 页面里找不到内联标记，未写入（页面仍显示旧数据）")
        return
    payload = json.dumps(data, ensure_ascii=False)
    html = html[:i + len(MARK)] + payload + html[j:]
    with open(PAGE, "w", encoding="utf-8", newline="") as f:
        f.write(html)
    print("[内联] %s（%.0f KB）" % (PAGE, len(html) / 1024))


def main():
    # 判定也走同一条链路：页面上的"可开仓"来自 decide，不是前端自己比大小
    b = executor.build("daily")
    facts, signals, gaps = b["facts"], b["signals"], b["gaps"]
    params, version = b["params"], b["version"]

    if not facts:
        print("没有可组装的标的。缺口：%s" % (gaps or "该周期目录为空"))
        return 1

    as_of = b["as_of"]
    by_sym = {f.symbol: f for f in facts}
    dec_by_key = {(d.symbol, d.level): d for d in b["decisions"]}

    cd_buy = {s.symbol for s in signals if s.kind == "cd_buy"}
    cd_sell = {s.symbol for s in signals if s.kind == "cd_sell"}

    stocks = [stock_row(f, scan.symbol_name(f.symbol, f.level))
              for f in sorted(facts, key=lambda x: x.symbol)]

    # 大盘与破位：口径只有 executor 一份，页面不许自己数
    market = []
    for sym in constants.INDICES:
        f = by_sym.get(sym)
        if not f:
            continue
        market.append({
            "symbol": f.symbol.replace("US.", ""),
            "name": scan.symbol_name(sym, f.level),
            "close": f.close,
            "blueUp": f.blueUpper, "blueDn": f.blueLower,
            "breached": f.position == 0,
            "position": f.position,
            "blueOverYellow": 1 if f.blueOverYellow else 0,
        })

    breach = executor.breach_state(facts)
    quota_pct = round(decide.quota_ratio(breach["effective"], params) * 100, 4)

    data = {
        "date": as_of[:10],
        "asOf": as_of,
        "paramsVersion": version,
        "market": market,
        "breachCount": breach["actual"],
        "breachEffective": breach["effective"],
        "breachMissing": breach["missing"],
        "quotaPct": quota_pct,
        "concepts": build_concepts(concepts.members_by_concept(), by_sym,
                                   cd_buy, cd_sell),
        "watchlist": [
            watch_row(w, b["fact_index"].get((w["symbol"], w["level"])),
                      dec_by_key.get((w["symbol"], w["level"])))
            for w in b["state"]["watchlist"]
        ],
        "stocks": stocks,
        "gaps": [
            "只有日线；30分钟/2小时/4小时/周线的 CD 与梯子未接入",
            "观察池、持仓、账本来自事件流，本文件不含（事件仍是 0 条）",
            "概念共振只有日线一档",
        ],
    }
    if gaps:
        data["gaps"].append("%d 只标的没算出（%s）" % (len(gaps),
                                                    next(iter(gaps.values()))))

    out_path = paths.trading_mockup_data()
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8", newline="") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    print("[生成] %s" % out_path)
    inline_into_page(data)
    print("  数据截止 %s | 标的 %d | 破位 %d/4（有效 %d）| 额度 %.0f%% | 概念 %d"
          % (as_of, len(stocks), breach["actual"], breach["effective"],
             quota_pct, len(data["concepts"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
