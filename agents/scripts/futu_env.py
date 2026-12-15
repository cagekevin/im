#!/usr/bin/env python3
"""富途 skill 脚本的唯一环境与调用入口。

alarm.py 和 calendar.py 都从这里进：Windows 下 SDK 日志目录权限、当前 python 没装 futu
时切仓库 venv、skill 脚本一行 JSON 的解析——三件事只此一份，改一处两边都生效。

`bootstrap(entry)` 的 entry 必须是**调用方脚本自己的绝对路径**：os.execve 要重跑的是
alarm.py / calendar.py，不是本文件。传错会无限重跑本文件。
"""
import json
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SKILL_SCRIPTS = REPO / ".codebuddy" / "skills" / "futu" / "futuapi" / "scripts" / "quote"


def bootstrap(entry):
    """让任意 python 唤起调用方脚本都能跑：先处理平台差异，再选能 import futu 的解释器。

    Windows 下 SDK 往 %APPDATA%\\com.futunn.FutuOpenD\\Log 写日志，沙箱里不可写会
    PermissionError，指到仓库内可写目录；macOS 没有这个变量，跳过。当前 python 已装 futu
    就直接用（Mac/pyenv 常见），没装才切仓库 venv。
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
        os.execve(str(venv), [str(venv), str(entry), *sys.argv[1:]], os.environ)


def run(script, args):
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
