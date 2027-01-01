#!/usr/bin/env python3
"""盘中盯盘专用：刷新剧本标的 5m K 线，并逐根打印指定标的当日 5m。

只服务盘中盯盘：美东周一至周五 09:30–16:00 才调用 L1 抓数通道
`l1-base/futu-rest/kline.mjs --period 5m`（370 根一页拉满、含当天全部），
把 `agents/output/playbook/US_*.json` 对应标的的 5m K 线刷到本地，再逐根打印当日 5m
（O/H/L/C/V）。它只把当天 5m 摆出来，不判断、不下结论。

非交易时段（盘前盘后 / 收盘后 / 周末）直接退出、不拉数——收盘后的剧本验证
按 AGENTS.md 第五节读本地已落盘 K 线（l2_in.kline_doc），不跑本脚本。
其它周期（30m / 60m / 4h / daily）不归它管。

用法：
  python3 agents/scripts/watch_prices.py            # 刷全部剧本标的的 5m
  python3 agents/scripts/watch_prices.py NFLX       # 只刷 NFLX 并逐根打印今日 5m
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _boot_agents
PLAYBOOK_DIR = os.path.join(_boot_agents.OUTPUT_DIR, "playbook")
KLINE_MJS = os.path.join(ROOT, "l1-base", "futu-rest", "kline.mjs")
ET = ZoneInfo("America/New_York")


def _session_state(now):
    """常规交易时段返回 "open"，否则返回带时刻的说明。"""
    hm = now.strftime("%H%M")
    if now.weekday() < 5 and "0930" <= hm < "1600":
        return "open"
    return f"closed {now:%Y-%m-%d %H:%M} ET"


def _playbook_symbols():
    """agents/output/playbook/US_*.json 的标的（剧本目录即盯盘清单）。"""
    symbols = []
    for name in sorted(os.listdir(PLAYBOOK_DIR)):
        if name.startswith("US_") and name.endswith(".json"):
            symbols.append(name[:-5].replace("_", ".", 1))
    return symbols


def _normalize(symbol):
    code = symbol.strip().upper()
    return code if code.startswith("US.") else f"US.{code}"


def _print_today(symbol):
    """逐根打印该标的当日 5m（读本地已落盘 5m）。"""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import _boot_agents  # noqa: F401
    import l2_in

    doc = l2_in.kline_doc(symbol, "5m") or {}
    today = datetime.now(ET).strftime("%Y%m%d")
    rows = []
    for bar in doc.get("bars") or []:
        stamp = datetime.fromtimestamp(bar["time_key"] / 1000, ET)
        if stamp.strftime("%Y%m%d") == today:
            rows.append((stamp, bar))
    if not rows:
        print("今日暂无 5m K线。")
        return
    print(f"今日 5m 共 {len(rows)} 根（{rows[0][0]:%H:%M}–{rows[-1][0]:%H:%M} ET）：")
    for stamp, bar in rows:
        volume = bar.get("volume")
        vol_text = "—" if volume is None else f"{volume / 1e3:.0f}k"
        print(f"{stamp:%H:%M} O{bar['open']:.2f} H{bar['high']:.2f} "
              f"L{bar['low']:.2f} C{bar['close']:.2f} V{vol_text}")


def main():
    ap = argparse.ArgumentParser(description="盘中盯盘：刷新剧本标的 5m K 线并逐根打印当日 5m")
    ap.add_argument("symbol", nargs="?", default="", help="只刷这一只并逐根打印今日 5m，如 NFLX 或 US.NFLX")
    args = ap.parse_args()

    now = datetime.now(ET)
    state = _session_state(now)
    if state != "open":
        print(f"非交易时段（{state}），不拉取 K线；直接读本地 5m 文件。")
        return 0

    symbols = _playbook_symbols()
    if not symbols:
        print("agents/output/playbook 下没有 US_*.json 剧本标的，拒绝空跑。", file=sys.stderr)
        return 1
    only = None
    if args.symbol:
        only = _normalize(args.symbol)
        if only not in symbols:
            print(f"{only} 不在剧本标的里（agents/output/playbook/US_*.json）：{' '.join(symbols)}", file=sys.stderr)
            return 1
    targets = [only] if only else symbols

    with tempfile.TemporaryDirectory() as tmp:
        list_path = os.path.join(tmp, "playbook_watch_list.json")
        with open(list_path, "w", encoding="utf-8") as f:
            json.dump({"symbols": [{"code": code, "type": "stock"} for code in targets]}, f)
        proc = subprocess.run(
            ["node", KLINE_MJS, "--period", "5m", "--bars", "370", "--list", list_path],
            cwd=ROOT, capture_output=True, text=True,
        )
    if proc.returncode != 0:
        print(proc.stdout[-2000:])
        print(proc.stderr[-2000:], file=sys.stderr)
        return proc.returncode

    print("5m K线已刷新（一页拉满 370 根，含当天全部；其它周期读本地历史）。")
    print("【强制】禁止只看当前价/涨跌快照。必须打开并逐根读取 5m K线，讲清结构后才能下结论：")
    if only is None:
        print(f"  {os.path.join(ROOT, 'l1-base', 'data', 'kline', '5m', 'US.<SYM>.json')}"
              f"  （看单只：python3 agents/scripts/watch_prices.py <SYM>）")
    else:
        _print_today(only)
    print("必须按时间顺序看：高低点先后、哪根放量、关键位/平台破没破、回踩是否收回。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
