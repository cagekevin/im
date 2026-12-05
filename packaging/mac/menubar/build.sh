#!/bin/bash
# =====================================================================
# 美股复盘系统 — 菜单栏常驻工具：一键编译并打包进 .app
# ---------------------------------------------------------------------
# 用法（在 packaging/mac/menubar/ 下执行）：
#   ./build.sh
#
# 行为（仿照 workbuddy2api-panel/packaging/mac/menubar/build.sh）：
#   1. 若 packaging/mac/Review.app 不存在，自动用本目录 assets/ 搭标准骨架
#      （Contents/MacOS、Contents/Resources、Info.plist，含 LSUIElement / bundle id）
#   2. swiftc 编译 main.swift → Contents/MacOS/launcher
#   3. codesign 重签整个 .app（绑定 Info.plist + bundle id，否则通知授权静默失败）
#   4. xattr -cr 清除隔离标记（否则首次双击被 Gatekeeper 拦）
# =====================================================================
set -e

HERE="$(cd "$(dirname "$0")" && pwd)"
MAC_DIR="$(cd "$HERE/.." && pwd)"

APP_NAME="Review"
BUNDLE_ID="com.im.review.menubar"
APP_DIR="$MAC_DIR/$APP_NAME.app"
LAUNCHER="$APP_DIR/Contents/MacOS/launcher"
INFO_PLIST="$APP_DIR/Contents/Info.plist"
RES_DIR="$APP_DIR/Contents/Resources"

# ── 1. 确保 .app 骨架存在 ───────────────────────────────────────────
if [ ! -d "$APP_DIR" ]; then
  echo "📦 未发现 $APP_DIR，正在重建标准 .app 骨架..."
  /bin/mkdir -p "$APP_DIR/Contents/MacOS" "$RES_DIR"

  cat > "$INFO_PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="0">
<dict>
  <key>CFBundleName</key>
  <string>$APP_NAME</string>
  <key>CFBundleDisplayName</key>
  <string>$APP_NAME</string>
  <key>CFBundleExecutable</key>
  <string>launcher</string>
  <key>CFBundleIdentifier</key>
  <string>$BUNDLE_ID</string>
  <key>CFBundleVersion</key>
  <string>1.0</string>
  <key>CFBundleShortVersionString</key>
  <string>1.0</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>CFBundleInfoDictionaryVersion</key>
  <string>6.0</string>
  <key>LSMinimumSystemVersion</key>
  <string>11.0</string>
  <key>NSHighResolutionCapable</key>
  <true/>
  <key>NSPrincipalClass</key>
  <string>NSApplication</string>
  <key>LSUIElement</key>
  <true/>
</dict>
</plist>
PLIST
  echo "✅ 已重建 $APP_DIR 骨架 (Info.plist 含 LSUIElement / bundle id)"
else
  echo "✅ 已存在 $APP_DIR，沿用（想重置骨架可删除后重跑本脚本）"
  /bin/mkdir -p "$RES_DIR"
fi

# ── 2. 编译 ─────────────────────────────────────────────────────────
echo "🛠️  编译 main.swift → $LAUNCHER ..."
cd "$HERE"
swiftc -O main.swift -o "$LAUNCHER"

# ── 3. 重签名 ───────────────────────────────────────────────────────
echo "🔏 重签名 (codesign --deep --sign -，绑定 Info.plist/bundle id) ..."
codesign --force --deep --sign - --identifier "$BUNDLE_ID" "$APP_DIR"

# ── 4. 清隔离标记 ───────────────────────────────────────────────────
echo "🧹 清除隔离标记 (xattr -cr) ..."
/usr/bin/xattr -cr "$APP_DIR"

echo "✅ 打包完成：$APP_DIR"
echo "   双击启动（纯菜单栏工具，无 Dock/Cmd+Tab，顶部菜单栏出图标）"
echo "   修改 main.swift 后重跑本脚本即可热更新。"
