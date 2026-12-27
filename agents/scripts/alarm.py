#!/usr/bin/env python3
"""富途闹钟（= 到价提醒）单命令入口。

**为什么要这个脚本**：直接调 `.codebuddy/skills/futu/.../set_price_reminder.py`
有三个坑，每个都要人记：Windows 下 SDK 日志写 %APPDATA% 报 PermissionError、系统 python 没装 futu、
富途 note 只有 20 中文字装不下理由。这里一次封掉，macOS/Windows 都能跑，AI 只要会 `python agents/scripts/alarm.py`。

用法（仓库任意目录可跑，`python` 是哪个都行）：

    python agents/scripts/alarm.py list US.ATEN
    python agents/scripts/alarm.py add US.ATEN --down 34.05 \
        --why "日线蓝梯上沿 34.05，回踩确认支撑" \
        --watch "收盘能否收回 34 上方；量能是否萎缩；跌破 32.16 下沿则结构坏"
    python agents/scripts/alarm.py del US.ATEN --id 1797220736264102318

`--why` 和 `--watch` 必填：理由来自用户原话，观察项写清到时看什么。
两者都进 `l3-analysis/trading_system/config/reminders/{code}.md` 的触发器区；富途侧只放自动截短的 note。
台账正文（假设 / 每日判定 / 已了结）由模型维护，见 `agents/技术分析师.md` §6.2。

**note / --why / --watch 只写有意义的信息，禁止废话**：富途提醒卡片本身已显示标的、方向和价位，
note 里再重复一遍「涨到 X / 跌到 X」是纯废话；「守住 / 跌破 / 低吸 / 减压带 / 关注」这类
没有确定性内容的措辞同样禁止。要写就写这条价位在缠论里的结构身份（中枢 ZD/ZG/GG、买卖点
级别 3B/3S/2B、背驰 BI/XD/QS/PZ 及所属级别）＋到价后对照哪只票的哪条线、怎么验真/证伪。
判据：删掉后仍不影响到价该做什么的，就是废话，别写。改已有 note 用 `set_price_reminder.py --op MODIFY`。
"""
import json
import os
import sys
from datetime import date
from pathlib import Path

import futu_env

REPO = futu_env.REPO
SET_SCRIPT = futu_env.SKILL_SCRIPTS / "set_price_reminder.py"
GET_SCRIPT = futu_env.SKILL_SCRIPTS / "get_price_reminder.py"
LEDGERS_DIR = REPO / "l3-analysis" / "trading_system" / "config" / "reminders"
WATCHLIST = REPO / "l3-analysis" / "trading_system" / "config" / "watchlist.json"

NOTE_LIMIT = 40          # 富途服务端限制：note 40 个"单位"，中文占 2、ASCII 占 1（=纯中文 20 字）


def _units(text):
    """富途的 note 长度按"单位"算：中文 2、ASCII 1，上限 40 单位（=纯中文 20 字）。

    实测（2026-12-14）：20 中文过、21 中文拒；40 ASCII 过、41 拒；
    10 中文 + 20 ASCII（=40 单位）过、再加 1 个 ASCII 就拒。
    """
    return sum(2 if ord(ch) > 0x7F else 1 for ch in text)


def _short_note(text):
    """把理由压进富途的 40 单位。完整理由在台账里，note 只是 App 卡片上的一行标签。

    按单位算而不是按字数算：混进数字和英文能多装近一倍。
    """
    flat = " ".join(text.split())
    if _units(flat) <= NOTE_LIMIT:
        return flat
    out, used = [], 0
    for ch in flat:
        cost = 2 if ord(ch) > 0x7F else 1
        if used + cost > NOTE_LIMIT - 2:      # 省略号是全角，占 2 单位
            break
        out.append(ch)
        used += cost
    return "".join(out) + "…"


def _ledger_path(code):
    """一票一文件：查「这只票在等什么」只需读自己的那一页。"""
    return LEDGERS_DIR / ("%s.md" % code)


def _append_ledger(code, direction, price, key, note, why, watch):
    """只往触发器区追加——假设正文归模型写，脚本不碰，避免两处写同一份理由。"""
    path = _ledger_path(code)
    if not path.exists():
        LEDGERS_DIR.mkdir(parents=True, exist_ok=True)
        path.write_text(
            "# {code}\n\n"
            "## 活跃假设\n\n"
            "（模型维护：一条可证伪的假设，写立场 / 立论 / 验证 / 失效 / 观察窗）\n\n"
            "## 已了结\n\n"
            "（模型维护：假设结案后压成一行，不删）\n\n"
            "## 触发器（alarm.py 维护）\n".format(code=code),
            encoding="utf-8")
    arrow = "涨到" if direction == "up" else "跌到"
    block = """
- {arrow} {price} · key `{key}` · note「{note}」 · {today}
  - 为什么这个价位：{why}
  - 到价看什么：{watch}
""".format(arrow=arrow, price=price, key=key, note=note,
           today=date.today().isoformat(), why=why.strip(), watch=watch.strip())
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(block)


def _fetch(code):
    """单只票的闹钟行。全量查询 API 不支持（必须给 code），故按清单逐只拉。"""
    res = futu_env.run(GET_SCRIPT, [code])
    if res.get("ret") not in (0, "0") and "error" in res:
        sys.exit("[ERROR] %s: %s" % (code, res["error"]))
    return res.get("data") or res.get("reminders") or []


def _codes_to_scan(code):
    """指定票则只扫它；否则扫 watchlist 全部成员（富途闹钟围绕清单设）。"""
    if code:
        return [code]
    cfg = json.load(open(WATCHLIST, encoding="utf-8"))
    out = set()
    for node in cfg.values():
        if not isinstance(node, dict):
            continue
        for members in (node.get("subs") or {}).values():
            out.update(members)
    return sorted(out)


def _all_rows(code):
    """[(code, row)]：逐只拉。富途是唯一真源，这里只投影、不落状态。"""
    rows = []
    for c in _codes_to_scan(code):
        for r in _fetch(c):
            rows.append((c, r))
    return rows


def cmd_list(args):
    rows = _all_rows(args.code)
    if not rows:
        print("当前没有到价提醒")
        return
    if args.out:
        # 只读投影：富途是源，快照是某一刻的投影，不作为输入、不入库
        snap = [{"code": c, "key": r.get("key"),
                 "type": r.get("reminder_type"), "value": r.get("value"),
                 "note": r.get("note")} for c, r in rows]
        path = os.path.abspath(args.out)
        parent = os.path.dirname(path)
        if parent and not os.path.isdir(parent):
            os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(snap, f, ensure_ascii=False, indent=2)
        print("富途闹钟快照已写入 %s (%d 条)" % (path, len(snap)))
        return
    for c, r in rows:
        print("%-9s %-11s %10s  key=%s  note=%s"
              % (c, r.get("reminder_type"), r.get("value"),
                 r.get("key"), r.get("note") or "-"))


def cmd_add(args):
    if args.up is None and args.down is None:
        sys.exit("[ERROR] 必须给 --up（涨到）或 --down（跌到）其中之一")
    if args.up is not None and args.down is not None:
        sys.exit("[ERROR] --up 和 --down 只能给一个：一条闹钟只有一个价位方向")

    direction = "up" if args.up is not None else "down"
    price = args.up if args.up is not None else args.down
    note = args.note or _short_note(args.why)

    # 先查重：同价位同方向重复加会被富途拒，或者变成两条一起推
    existing = futu_env.run(GET_SCRIPT, [args.code])
    for r in (existing.get("data") or existing.get("reminders") or []):
        same_dir = (r.get("reminder_type") or "").upper() == "PRICE_%s" % direction.upper()
        if same_dir and abs(float(r.get("value") or 0) - price) < 1e-6:
            sys.exit("%s 已有同价位同方向的闹钟（key=%s），不重复加。"
                     "要改理由用 --op MODIFY，见 skill 的 quote-commands.md"
                     % (args.code, r.get("key")))

    res = futu_env.run(SET_SCRIPT, [args.code, "--op", "ADD",
                            "--type", "PRICE_%s" % direction.upper(),
                            "--value", str(price), "--note", note])
    if "error" in res:
        sys.exit("[ERROR] 富途拒绝：%s" % res["error"])

    key = res.get("result")
    _append_ledger(args.code, direction, price, key, note, args.why, args.watch)
    print("已下闹钟：%s %s %s\n  富途 key: %s\n  note: %s\n  完整理由已写入 %s"
          % (args.code, "涨到" if direction == "up" else "跌到", price, key, note,
             _ledger_path(args.code).relative_to(REPO)))


def _del_one(code, key):
    res = futu_env.run(SET_SCRIPT, [code, "--op", "DEL", "--reminder-id", str(key)])
    if "error" in res:
        sys.exit("[ERROR] 富途拒绝 %s key=%s: %s" % (code, key, res["error"]))
    print("已删除 %s 的闹钟 key=%s" % (code, key))


def cmd_del(args):
    if args.keys:
        # 批量：key→code 映射必须来自当次富途全量，不读本地快照（快照可能过期）
        index = {}
        for c, r in _all_rows(None):
            if r.get("key") is not None:
                index[str(r["key"])] = c
        missing = [k for k in args.keys if k not in index]
        if missing:
            sys.exit("[ERROR] 这些 key 在富途当前快照里找不到：%s" % ", ".join(missing))
        for k in args.keys:
            _del_one(index[k], k)
        print("批量删除完成 %d 条；记得同步删掉台账里对应触发器" % len(args.keys))
        return
    if not args.code:
        sys.exit("[ERROR] --id 单条删必须给 code；批量删用 --keys")
    _del_one(args.code, args.id)
    print("记得同步删掉 %s 里对应那行触发器" % _ledger_path(args.code).relative_to(REPO))


def main():
    futu_env.bootstrap(Path(__file__).resolve())
    import argparse
    p = argparse.ArgumentParser(description="富途闹钟（到价提醒）单命令入口")
    sub = p.add_subparsers(dest="cmd", required=True)

    pl = sub.add_parser("list", help="列出闹钟：给 code 只看一只，不给扫全清单；--out 落快照")
    pl.add_argument("code", nargs="?", default=None)
    pl.add_argument("--out", help="把全量快照写入 JSON（富途只读投影，非输入）")
    pl.set_defaults(func=cmd_list)

    pa = sub.add_parser("add", help="加一条闹钟（必须带理由）")
    pa.add_argument("code")
    g = pa.add_mutually_exclusive_group(required=True)
    g.add_argument("--up", type=float, help="涨到多少提醒")
    g.add_argument("--down", type=float, help="跌到多少提醒")
    pa.add_argument("--why", required=True, help="为什么是这个价位（用户原话）")
    pa.add_argument("--watch", required=True, help="触发时该观察什么")
    pa.add_argument("--note", default=None,
                    help="富途 App 上显示的短标签，≤20 字；不给则自动从 --why 截短")
    pa.set_defaults(func=cmd_add)

    pd = sub.add_parser("del", help="删闹钟：--id 单条（配 code）或 --keys 批量")
    pd.add_argument("code", nargs="?", default=None)
    g2 = pd.add_mutually_exclusive_group(required=True)
    g2.add_argument("--id", type=int, help="单条富途 key（需配 code）")
    g2.add_argument("--keys", help="批量 key，逗号分隔；key→code 从富途当次全量解析")
    pd.set_defaults(func=cmd_del)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
