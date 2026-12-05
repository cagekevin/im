#!/usr/bin/env bash
# =====================================================================
# 美股复盘系统 — 一键启动器 (macOS)  [launch-all]
# ---------------------------------------------------------------------
# 依次执行：启动服务（缺依赖直接报错） + 打开观察台，并进入守护模式
#（掉线自动重启）。Ctrl+C 退出守护（服务保留在后台，可在菜单栏工具里停）。
#
# 运行方式（macOS）：直接双击或 ./launch-all.command
# 日常推荐菜单栏工具 packaging/mac/Review.app；本脚本适合「看得见日志」的调试。
# =====================================================================
set -euo pipefail

# 脚本在 packaging/mac/；项目根 = 上两级
ScriptDir="$(cd "$(dirname "$0")" && pwd)"
ProjectRoot="$(cd "$ScriptDir/../.." && pwd)"
cd "$ProjectRoot"

PORT=8765
PANEL_URL="http://127.0.0.1:$PORT/"
PYTHON_BIN="$HOME/.pyenv/versions/3.12.13/bin/python3"
SERVER_SCRIPT="l3-analysis/trading_system/server/app.py"
PID_FILE="l3-analysis/trading_system/state/server.pid"

log()  { printf '\033[36m%s\033[0m\n' "$1"; }
ok()   { printf '\033[32m%s\033[0m\n' "$1"; }
warn() { printf '\033[33m%s\033[0m\n' "$1"; }
err()  { printf '\033[31m%s\033[0m\n' "$1"; }

port_alive() { lsof -tiTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; }

ensure_python() {
  if [ ! -x "$PYTHON_BIN" ]; then
    err "❌ 缺少 $PYTHON_BIN"
    return 1
  fi
  if ! "$PYTHON_BIN" -c "import fastapi, uvicorn" >/dev/null 2>&1; then
    err "❌ Python 缺少依赖（fastapi/uvicorn）。在项目根跑："
    err "   $PYTHON_BIN -m pip install -r l2-compute/requirements.txt"
    return 1
  fi
}

start_service() {
  if port_alive; then
    log "🌐 服务已在运行，跳过启动"
    return 0
  fi
  ensure_python || return 1
  log "🚀 启动复盘服务 ..."
  mkdir -p "$(dirname "$PID_FILE")"
  nohup "$PYTHON_BIN" "$SERVER_SCRIPT" >> "$(dirname "$PID_FILE")/server.log" 2>&1 &
  echo $! > "$PID_FILE"
  for i in $(seq 1 30); do
    port_alive && { ok "✅ 服务已就绪 $PANEL_URL"; return 0; }
    sleep 1
  done
  err "❌ 端口 $PORT 30 秒内未就绪，看日志：$(dirname "$PID_FILE")/server.log"
  return 1
}

open_panel() { log "🌐 打开观察台 $PANEL_URL"; open "$PANEL_URL" 2>/dev/null || true; }

start_watchdog() {
  start_service || warn "⚠️ 首次启动失败，守护模式将继续尝试..."
  sleep 1
  open_panel
  log "🛡️ 进入守护模式 (5秒轮询，掉线自动重启) ... [Ctrl+C 退出]"
  while true; do
    if ! port_alive; then
      warn "⚠️ $(date +%H:%M:%S) 服务掉线，正在重启 ..."
      start_service || true
    fi
    sleep 5
  done
}

cleanup() { log "👋 退出守护（服务仍在后台运行；可在菜单栏工具里停止）"; exit 0; }
trap cleanup INT TERM

# 清理旧的同名守护进程（避免越开越多、互相抢端口）
cleanup_stale_daemons() {
  local self=$$ pids
  pids=$(pgrep -f "launch-all.command" 2>/dev/null | grep -v "^$self$" || true)
  if [ -n "$pids" ]; then
    warn "🧹 清理旧的启动器守护进程 ..."
    echo "$pids" | xargs -r kill 2>/dev/null || true
    sleep 1
  fi
}

cleanup_stale_daemons
log "📊 美股复盘系统 启动器（终端守护形态）"
start_watchdog
