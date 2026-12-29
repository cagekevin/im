#!/usr/bin/env python3
"""富途日历查询入口：按日期段抓高重要性经济事件与候选标的财报日。

**为什么单独一个脚本**：分析时每次都要敲 skill 脚本的完整路径 + APPDATA 权限处理 +
venv 解释器切换，跟 alarm.py 是同一类坑。这里复用 futu_env 一处环境处理，
命令固定成 `python agents/scripts/market_calendar.py macro|earnings --begin ... [--end ...]`。

**只抓数、不判断、不落盘**：模块六是按需查的事件快照，不是历史事实表。
空结果输出 `[]`，接口失败进 `errors`——都不写「无重要事件」这种结论。

用法（仓库任意目录可跑）：

    python agents/scripts/market_calendar.py macro --begin 2026-12-15 --end 2026-12-19
    python agents/scripts/market_calendar.py earnings --begin 2026-12-15 --end 2026-12-19 \
        --symbols US.NVDA,US.AAPL

四巫日、除息日不在本入口：现成脚本返回的是到期日/派息列表，不是「是不是四巫日」的判定，
要判就得自己写规则——超出抓数边界，不在这里兜底。
"""
import argparse
import sys
from pathlib import Path

import futu_env

ECON_SCRIPT = futu_env.SKILL_SCRIPTS / "get_economic_calendar.py"
EARN_SCRIPT = futu_env.SKILL_SCRIPTS / "get_earnings_calendar.py"


def _dates(args):
    """--begin 必填；--end 不给就等于 --begin。只做格式校验，不按星期推断交易日。"""
    try:
        from datetime import date
        begin = date.fromisoformat(args.begin).isoformat()
        end = date.fromisoformat(args.end).isoformat() if args.end else begin
    except ValueError:
        sys.exit("[ERROR] 日期必须是 YYYY-MM-DD")
    if end < begin:
        sys.exit("[ERROR] --end 不能早于 --begin")
    return begin, end


def _fetch(script, params, key):
    """调一个 skill 脚本；error 字段进 errors，不冒充空结果。"""
    res = futu_env.run(script, params)
    if "error" in res:
        return [], [{"source": key, "error": res["error"]}]
    return res.get("data") or [], []


def cmd_macro(args):
    begin, end = _dates(args)
    data, errors = _fetch(
        ECON_SCRIPT,
        ["--begin-date", begin, "--end-date", end,
         "--markets", "US", "--importance", "HIGH", "--all-pages"],
        "economic")
    print(_dump({"economic": data, "earnings": None, "errors": errors}))


def cmd_earnings(args):
    begin, end = _dates(args)
    data, errors = _fetch(
        EARN_SCRIPT,
        ["--market", "US", "--begin-date", begin, "--end-date", end],
        "earnings")
    symbols = [s.strip() for s in args.symbols.split(",") if s.strip()] if args.symbols else []
    # 精确匹配 security，不做前缀包含：给 "US.A" 不自动命中 "US.AAPL"。
    kept = [r for r in data if not symbols or r.get("security") in symbols]
    print(_dump({"economic": None, "earnings": kept, "errors": errors}))


def _dump(obj):
    import json
    return json.dumps(obj, ensure_ascii=False, default=str)


def main():
    futu_env.bootstrap(Path(__file__).resolve())
    p = argparse.ArgumentParser(description="富途日历查询（只抓数，不判断）")
    sub = p.add_subparsers(dest="cmd", required=True)

    pm = sub.add_parser("macro", help="美国高重要性经济事件（CPI/非农/FOMC 等）")
    pm.add_argument("--begin", required=True, help="开始日期 YYYY-MM-DD")
    pm.add_argument("--end", default=None, help="结束日期，默认等于 --begin")
    pm.set_defaults(func=cmd_macro)

    pe = sub.add_parser("earnings", help="美股财报日，可按标的过滤")
    pe.add_argument("--begin", required=True, help="开始日期 YYYY-MM-DD")
    pe.add_argument("--end", default=None, help="结束日期，默认等于 --begin")
    pe.add_argument("--symbols", default=None,
                    help="逗号分隔的完整代码，如 US.NVDA,US.AAPL；不给则返回全部")
    pe.set_defaults(func=cmd_earnings)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
