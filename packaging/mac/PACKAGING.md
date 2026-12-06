# Mac 打包说明（美股复盘系统）

> 本目录提供两种 macOS 入口（仿照 `workbuddy2api-panel/packaging/mac/`）：
> - **菜单栏工具 `Review.app`**（推荐日常用）—— 所有命令收进顶部菜单栏
> - **终端启动器 `launch-all.command`**（命令行 / 调试用）

## 产物是什么

`packaging/mac/menubar/build.sh` 编译 `main.swift` → `packaging/mac/Review.app`。

- 成品是**菜单栏常驻 + Dock 图标**（LSUIElement=false / regular）：顶部菜单栏显示图标，Dock 与 Cmd+Tab 也能看到。
- 服务在跑时图标彩色（`chart.candlestick`）；启动/重启中转圈；挂掉变灰显示 `⚠`。
- 单实例：`flock` 文件锁（`/tmp/im_review_menubar.lock`，内核原子互斥，崩溃自动释放）。
- 启动时若服务未运行会**自动拉起**；已在运行则只标记健康状态。

## 菜单结构

| 分组 | 菜单项 | 行为 |
|---|---|---|
| **服务** | 启动服务 | 用 pyenv Python 3.12 拉起 `server/app.py`（已在跑则打开面板） |
| | 停止服务 | 优雅停止（TERM → 宽限 → 进程树强杀），兜底清端口 |
| | 重启服务 | 换新代码后重载 |
| | 状态自检 | 调 `/api/health`，通知里报告日期 / 是否隔离账本 / PID |
| **打开** | 打开观察台 | 打开 `http://127.0.0.1:8765/` |
| | 打开账本 | 打开 `/?view=ledger` |
| | 快照索引 | 打开 `/snapshots/index.html`（PRD 的"第二条时间轴"） |
| **数据** | 生成今日快照 | 调 `POST /api/snapshot`，生成单文件 HTML 并在新标签打开 |
| | 同步行情（抓 K 线） | 调 `POST /api/fetch` |
| | 执行扫描（写账本） | 调 `POST /api/run` |
| **日志与目录** | 查看运行日志 | 打开 `state/server.log` |
| | 打开状态目录 | 打开 `l3-analysis/trading_system/state/` |
| | 在访达中显示项目 | 打开项目根 |
| **其它** | 退出 | 停服务 + 清残留 + 释放单实例锁 |

## 一键打包

```bash
cd packaging/mac/menubar
./build.sh
```

脚本会：
1. 若 `Review.app` 不存在 → 自动从骨架搭标准 `.app`（生成 Info.plist，含 LSUIElement / bundle id）。
2. `swiftc -O` 编译 `main.swift` → `Contents/MacOS/launcher`。
3. `codesign --force --deep --sign - --identifier com.im.review.menubar` 重签整包。
   ⚠️ **这步不能省**：swiftc 直编后的签名不含 Info.plist 绑定，不重签会导致系统通知授权静默失败（`hasError:1`）。
4. `xattr -cr` 清隔离标记（否则首次双击被 Gatekeeper 拦）。

打包完成后双击 `packaging/mac/Review.app`。

## 首次运行注意

- 双击后 macOS 会弹**通知授权**请求 —— 必须允许，否则菜单操作的后台结果看不到（对话框类不受影响）。
- **系统 Python 没有 fastapi** —— 菜单栏工具内置 `~/.pyenv/versions/3.12.13/bin/python3` 路径，Finder 双击也能找到。
- 工具内部自带 `PATH`（含 pyenv / `/opt/homebrew/bin` / `~/.local/bin` / 系统路径），不依赖 shell 配置。

## 文件与资源

```
packaging/mac/
├── PACKAGING.md            ← 本文件
├── launch-all.command      ← 终端守护脚本（非打包产物）
├── Review.app              ← 打包产物（.gitignore 可忽略，可复现重建）
└── menubar/
    ├── main.swift          ← 主源码（唯一需要手改的）
    └── build.sh            ← 打包脚本
```

- 改菜单/逻辑：改 `main.swift` → 重跑 `./build.sh`（热更新）。
- 重置 .app：`rm -rf packaging/mac/Review.app` → 重跑 build.sh 会重建。

## 前置条件

- macOS 11+；已装 Xcode 命令行工具（`xcode-select --install`），提供 `swiftc` / `codesign`。
- Python 3.12.13（pyenv）+ 依赖（fastapi / uvicorn）：
  ```bash
  ~/.pyenv/versions/3.12.13/bin/python3 -m pip install -r l2-compute/requirements.txt
  ```

## 常见问题

| 现象 | 处理 |
|---|---|
| `swiftc: command not found` | 装 Xcode CLT：`xcode-select --install` |
| 双击被 Gatekeeper 拦 | `xattr -cr packaging/mac/Review.app`；重跑 build.sh 亦可 |
| 提示「找不到项目目录」 | `.app` 被拷到项目外。放回 `packaging/mac/`，或把项目放在 `~/Documents/Project/im` |
| 点菜单没反应 / 没通知 | 系统设置 → 通知 → 允许 Review；再看是否被「专注模式」抑制 |
| 图标灰色 + ⚠ | 服务挂了。点「重启服务」，或先看「查看运行日志」 |
| 启动失败说缺 fastapi | 用 pyenv Python 装依赖（见前置条件），别用系统 Python |
| 双击后无图标出现 | 可能已有实例在跑（单实例锁）；`pgrep -fl Review.app` 确认 |

## 退出行为与残留清理

点「退出」= **停服务 + 清理残留 + 关掉图标**，不留后台进程。清理走四重兜底：

1. 结束自己启动的进程树
2. 读 `state/server.pid` 结束记录的进程
3. 按服务脚本路径匹配（覆盖「已启动但尚未监听端口」的窗口期）
4. 按端口 `8765` 清理 + 循环确认直到端口和进程都消失

外部信号（`kill` / 注销 / 关机）同样走这套清理。

> 唯一无法覆盖的是 `kill -9`（SIGKILL 不可捕获）。但它**不会造成死锁** —— `flock` 由内核在进程死亡时自动释放，下次双击照常启动。

## 与参考系统的关键差异

| 项 | WorkBuddy2API | 本复盘系统 |
|---|---|---|
| 服务形态 | Go 编译的 `wb2api` 二进制 | pyenv Python 3.12 跑 `app.py` |
| 端口 | 7863 | 8765 |
| 编译 | Go + Swift | 只有 Swift（Python 不用编译） |
| 项目根标识 | `go.mod` | `AGENTS.md` + `l2-compute/` + `l3-analysis/` |
| 快照 | 无 | `POST /api/snapshot` 生成单文件 HTML |

## 定时（launchd）

`packaging/mac/launchd/install.sh` 把 `tick.py --trigger scheduler` 挂上 launchd，
每 60 秒叫醒一次。

```bash
packaging/mac/launchd/install.sh            # 安装并启动
packaging/mac/launchd/install.sh --status   # 看加载状态 / 开关 / 最近日志
packaging/mac/launchd/install.sh --uninstall
```

三点必须知道：

1. **每分钟敲一次，但不一定跑。** 跑不跑由 `tick` 自己判断：开关（页面右上角播放/暂停）
   + 档位窗口（10:03 / 10:33 / 11:03 / 11:33 / 16:03，+3 分钟延迟，宽 15 分钟）。
   不在窗口就直接退出，零请求。
2. **开关默认是暂停。** 装上之后要去页面右上角按播放，它才会真的抓数判定。
3. **plist 里写死了 `PATH`。** launchd 的环境极简，不写这条，`tick` 里 `node` 会找不到。

日志：`l3-analysis/trading_system/state/tick.log`（不在窗口的跳过不写，避免一天 1440 行噪音）。

## 另一入口 launch-all.command

纯终端脚本，不需要打包，双击即用：拉起服务 + 守护轮询（掉线自动重启），Ctrl+C 退出。
适合「全程看得见日志」的调试场景。
