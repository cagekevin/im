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
台账正文（假设 / 每日判定 / 已了结）由模型维护，见 `agents/技术分析师.md` 第四节。
"""
import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SKILL_SCRIPTS = REPO / ".codebuddy" / "skills" / "futu" / "futuapi" / "scripts" / "quote"
SET_SCRIPT = SKILL_SCRIPTS / "set_price_reminder.py"
GET_SCRIPT = SKILL_SCRIPTS / "get_price_reminder.py"
LEDGERS_DIR = REPO / "l3-analysis" / "trading_system" / "config" / "reminders"

NOTE_LIMIT = 40          # 富途服务端限制：note 40 个"单位"，中文占 2、ASCII 占 1（=纯中文 20 字）


def _bootstrap():
    """让任意 python 唤起本脚本都能跑：先处理平台差异，再选能 import futu 的解释器。

    Windows 下 SDK 往 %APPDATA%\\com.futunn.FutuOpenD\\Log 写日志，沙箱里不可写会 PermissionError，
    指到仓库内可写目录；macOS 没有这个变量，跳过。当前 python 已装 futu 就直接用（Mac/pyenv 常见），
    没装才切仓库 venv——Windows 是 Scripts/python.exe，macOS/Linux 是 bin/python。
    这些都跟用户要什么无关，不该让人记。
    """
    if sys.platform == "win32":
        appdata = REPO / ".tmp-appdata"
        (appdata / "com.futunn.FutuOpenD" / "Log").mkdir(parents=True, exist_ok=True)
        os.environ["APPDATA"] = str(appdata)

    if subprocess.run([sys.executable, "-c", "import futu"],
                      capture_output=True).returncode == 0:
        return

    subdir, exe = ("Scripts", "python.exe") if sys.platform == "win32" else ("bin", "python")
    venv = REPO / ".venv" / subdir / exe
    if not venv.exists():
        sys.exit("[ERROR] 当前 python 和 %s 都没装 futu，先装 futu-api 或建仓库 venv" % venv)
    if Path(sys.executable).resolve() != venv.resolve():
        os.execve(str(venv), [str(venv), str(Path(__file__).resolve()), *sys.argv[1:]],
                  os.environ)


def _run(script, args):
    """跑官方 skill 脚本，返回解析后的 JSON（脚本本身只输出一行 JSON）。"""
    proc = subprocess.run([sys.executable, str(script), *args, "--json"],
                          capture_output=True, text=True, env=os.environ)
    for line in reversed(proc.stdout.strip().splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                return json.loads(line)
            except json.JSONDecodeError:
                continue
    sys.exit("[ERROR] %s 无 JSON 输出\nstdout:\n%s\nstderr:\n%s"
             % (script.name, proc.stdout, proc.stderr))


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


def cmd_list(args):
    res = _run(GET_SCRIPT, [args.code])
    if res.get("ret") not in (0, "0") and "error" in res:
        sys.exit("[ERROR] %s" % res["error"])
    rows = res.get("data") or res.get("reminders") or []
    if not rows:
        print("%s 当前没有到价提醒" % args.code)
        return
    for r in rows:
        print("%-9s %-11s %10s  key=%s  note=%s"
              % (args.code, r.get("reminder_type"), r.get("value"),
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
    existing = _run(GET_SCRIPT, [args.code])
    for r in (existing.get("data") or existing.get("reminders") or []):
        same_dir = (r.get("reminder_type") or "").upper() == "PRICE_%s" % direction.upper()
        if same_dir and abs(float(r.get("value") or 0) - price) < 1e-6:
            sys.exit("%s 已有同价位同方向的闹钟（key=%s），不重复加。"
                     "要改理由用 --op MODIFY，见 skill 的 quote-commands.md"
                     % (args.code, r.get("key")))

    res = _run(SET_SCRIPT, [args.code, "--op", "ADD",
                            "--type", "PRICE_%s" % direction.upper(),
                            "--value", str(price), "--note", note])
    if "error" in res:
        sys.exit("[ERROR] 富途拒绝：%s" % res["error"])

    key = res.get("result")
    _append_ledger(args.code, direction, price, key, note, args.why, args.watch)
    print("已下闹钟：%s %s %s\n  富途 key: %s\n  note: %s\n  完整理由已写入 %s"
          % (args.code, "涨到" if direction == "up" else "跌到", price, key, note,
             _ledger_path(args.code).relative_to(REPO)))


def cmd_del(args):
    res = _run(SET_SCRIPT, [args.code, "--op", "DEL", "--reminder-id", str(args.id)])
    if "error" in res:
        sys.exit("[ERROR] 富途拒绝：%s" % res["error"])
    print("已删除 %s 的闹钟 key=%s\n记得同步删掉 %s 里对应那行触发器"
          % (args.code, args.id, _ledger_path(args.code).relative_to(REPO)))


def main():
    _bootstrap()
    import argparse
    p = argparse.ArgumentParser(description="富途闹钟（到价提醒）单命令入口")
    sub = p.add_subparsers(dest="cmd", required=True)

    pl = sub.add_parser("list", help="列出某只票现有的闹钟")
    pl.add_argument("code")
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

    pd = sub.add_parser("del", help="删一条闹钟")
    pd.add_argument("code")
    pd.add_argument("--id", type=int, required=True, help="富途 key，从 list 取")
    pd.set_defaults(func=cmd_del)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
