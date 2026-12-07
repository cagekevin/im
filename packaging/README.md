# packaging/ — 各平台打包 / 启动 / 常驻工具

> 目的：把「各平台启动器、exe/App 打包器、菜单栏/托盘常驻工具」归拢到一个地方，
> 避免项目根被一堆 `.ps1`/`.command`/`.swift`/`.cs` 弄乱。
>
> 本目录只放「构建 / 启动 / 常驻进程」类脚本与源码，不放项目内容。

## 结构

```
packaging/
├── README.md              ← 本文件
├── mac/                   ← macOS
│   ├── PACKAGING.md
│   ├── launch-all.command ← 终端守护启动器
│   ├── launchd/
│   │   └── install.sh     ← 定时任务（launchd，每 60 秒）
│   └── menubar/
│       ├── main.swift     ← 菜单栏工具主源码（Swift）
│       └── build.sh       ← 一键编译 → Review.app
└── windows/               ← Windows
    ├── PACKAGING.md
    ├── TROUBLESHOOTING.md
    ├── launch-all.ps1     ← 终端守护启动器
    ├── build.ps1          ← 一键编译 → 复盘终端.exe
    ├── src/
    │   └── ReviewTray.cs  ← 托盘工具主源码（C# / WinForms）
    └── schedule/
        └── install.ps1    ← 定时任务（计划任务，每 60 秒）
```

> 打包步骤：见 `mac/PACKAGING.md`、`windows/PACKAGING.md`。
> Windows 出问题先看 `windows/TROUBLESHOOTING.md`。

## 两端的对应关系

| 能力 | macOS | Windows |
|---|---|---|
| 常驻工具 | `mac/menubar/main.swift` → `Review.app` | `windows/src/ReviewTray.cs` → `复盘终端.exe` |
| 形态 | 顶部菜单栏 `NSStatusItem` | 右下角通知区 `NotifyIcon` |
| 编译 | `swiftc`（需 Xcode CLT） | `csc.exe`（系统自带，零安装） |
| 单实例 | `flock` 文件锁 | 命名 Mutex |
| 崩溃回收 | ❌ 无 | ✅ Job Object（内核兜底） |
| 终端启动器 | `launch-all.command` | `launch-all.ps1` |
| 定时 | `launchd/install.sh` | `schedule/install.ps1` |
| 端口 | 8765 | 8765 |

## 各端用法

### macOS — 菜单栏工具（常用）

```bash
cd packaging/mac/menubar && ./build.sh
```

产出 `packaging/mac/Review.app`，双击启动。细节见 `mac/PACKAGING.md`。

### macOS — 终端启动器

```bash
packaging/mac/launch-all.command
```

### Windows — 托盘工具（常用）

```powershell
cd packaging\windows
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

产出 `packaging\windows\复盘终端.exe`，双击启动。细节见 `windows/PACKAGING.md`。

### Windows — 终端启动器

```powershell
powershell -ExecutionPolicy Bypass -File .\packaging\windows\launch-all.ps1
```

## ⚠️ 路径约定

脚本收拢到本目录后，**自身所在目录 ≠ 项目根**。因此每个脚本内部都做了「项目根定位」：

- mac：`main.swift` 从 `.app` 自身位置向上找含 `AGENTS.md` + `l2-compute` + `l3-analysis` 的目录。
- Windows：`ReviewTray.cs` 从 exe 自身位置向上找同样三个标记。
- shell/PowerShell 脚本：`packaging/windows` 与 `packaging/mac` 均上两级即项目根。

**请勿把这些脚本当项目根放回根目录，也勿改动路径推算层级。**

## 产物不进 git

`Review.app/` 和 `复盘终端.exe` 都是可复现重建的产物，已在 `.gitignore` 里。
源码（`main.swift` / `ReviewTray.cs` / `build.*` / `install.*`）正常版本管理。
