#!/bin/bash
# 把 tick 挂上 launchd：每分钟叫醒一次，跑不跑由 tick 自己判断。
#
# 用法：
#   ./install.sh            # 安装并启动
#   ./install.sh --status   # 看状态和最近日志
#   ./install.sh --uninstall
#
# 为什么是每 60 秒敲一次，而不是"在 10:03 排一个任务"：
# launchd 睡眠期间不累积计时，排死点的任务错过了就永远不补；
# 每分钟敲一次 + tick 自己看档位窗口，才扛得住"机器没开 / 睡过头"。
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../../.." && pwd)"
LABEL="com.im.review.tick"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
STATE="$ROOT/l3-analysis/trading_system/state"

# pyenv 的 3.12 有 fastapi；系统 python 不一定有。
PY="$HOME/.pyenv/versions/3.12.13/bin/python3"
[ -x "$PY" ] || PY="$(command -v python3)"

usage() { sed -n '2,12p' "$0"; }

uninstall() {
  launchctl bootout "gui/$UID/$LABEL" 2>/dev/null || true
  rm -f "$PLIST"
  echo "已卸载 $LABEL"
  exit 0
}

status() {
  echo "--- launchctl ---"
  launchctl list | grep "$LABEL" || echo "（没有加载）"
  echo
  echo "--- tick 开关 ---"
  "$PY" -c "import sys; sys.path.insert(0, '$ROOT/l3-analysis/trading_system'); \
import scheduler; print(scheduler.status())"
  echo
  echo "--- 最近日志 ---"
  tail -n 20 "$STATE/tick.log" 2>/dev/null || echo "（还没有日志）"
  exit 0
}

case "${1:-}" in
  --uninstall) uninstall ;;
  --status)    status ;;
  "")          ;;
  *)           usage; exit 2 ;;
esac

mkdir -p "$HOME/Library/LaunchAgents" "$STATE"

cat > "$PLIST" <<PLIST_EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>$PY</string>
    <string>$ROOT/l3-analysis/trading_system/tick.py</string>
    <string>--trigger</string>
    <string>scheduler</string>
  </array>
  <key>WorkingDirectory</key><string>$ROOT</string>
  <key>StartInterval</key><integer>60</integer>
  <key>RunAtLoad</key><true/>
  <key>ProcessType</key><string>Background</string>

  <!-- launchd 的 PATH 极简：不加这条，tick 里 subprocess 调 node 会 command not found。 -->
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key>
    <string>$HOME/.pyenv/versions/3.12.13/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string>
  </dict>

  <key>StandardOutPath</key><string>$STATE/tick.log</string>
  <key>StandardErrorPath</key><string>$STATE/tick.log</string>
</dict>
</plist>
PLIST_EOF

# 先卸再装：重复执行不会留下两个任务。
launchctl bootout "gui/$UID/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$UID" "$PLIST"

echo "已安装 $LABEL"
echo "  plist:  $PLIST"
echo "  python: $PY"
echo "  日志:   $STATE/tick.log"
echo
echo "注意：定时开关默认是**暂停**。到页面上右上角按播放才会真的跑。"
